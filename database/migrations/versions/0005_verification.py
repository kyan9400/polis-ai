"""Проверка каждой ревизии и неизменяемые результаты сверки."""

from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("""
SET LOCAL search_path=polis,public;
ALTER TABLE jobs ADD COLUMN prediction jsonb;
GRANT UPDATE(prediction) ON jobs TO polis_ocr;
ALTER TABLE findings ADD COLUMN evidence jsonb;
INSERT INTO rulesets(label,spec) VALUES('ДТП · 1.0',
 '{"threshold":0.90,"required":{"application":["event_date","policy_number","plate"],"policy":["policy_number","valid_from","valid_to","plate"],"damage":[]}}');
GRANT SELECT ON rulesets,checks,findings,corrections TO polis_web;
GRANT INSERT ON corrections TO polis_web;
CREATE POLICY specialist_review ON corrections FOR INSERT TO polis_web WITH CHECK(
 actor=viewer() AND EXISTS(SELECT FROM claims c WHERE c.id=claim_id AND c.assigned_to=viewer()
 AND has_role(c.department_id,'specialist') AND c.revision=corrections.revision));
CREATE TABLE review_queue(claim_id uuid PRIMARY KEY REFERENCES claims,revision bigint NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now());
CREATE FUNCTION schedule_review() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,polis AS $$
BEGIN
 IF NEW.sample->>'managed'='true' THEN
  INSERT INTO review_queue VALUES(NEW.id,NEW.revision,now())
  ON CONFLICT(claim_id) DO UPDATE SET revision=excluded.revision,created_at=now();
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER review_revision AFTER INSERT OR UPDATE OF revision ON claims
 FOR EACH ROW EXECUTE FUNCTION schedule_review();
INSERT INTO review_queue SELECT id,revision,now() FROM claims WHERE sample->>'managed'='true';

CREATE FUNCTION next_review() RETURNS TABLE(cid uuid,rev bigint,spec jsonb,docs jsonb)
 LANGUAGE sql SECURITY DEFINER SET search_path=pg_catalog,polis AS $$
 WITH target AS (
 SELECT q.* FROM review_queue q WHERE NOT EXISTS(
  SELECT FROM jobs j WHERE j.claim_id=q.claim_id AND j.document_id IS NOT NULL AND j.status IN ('pending','running'))
 ORDER BY q.created_at FOR UPDATE OF q SKIP LOCKED LIMIT 1)
 SELECT q.claim_id,q.revision,r.spec,coalesce((
 SELECT jsonb_agg(jsonb_build_object('kind',d.kind,'status',j.status,'detected',j.detected,
  'prediction',j.prediction,'fields',coalesce((
   SELECT jsonb_agg(jsonb_build_object('id',f.id,'name',f.name,'value',coalesce(x.value,f.raw_value),
    'reviewed',x.value IS NOT NULL,'confidence',f.confidence) ORDER BY f.page,f.id)
   FROM fields f LEFT JOIN LATERAL (
     SELECT c.value FROM corrections c WHERE c.claim_id=f.claim_id AND c.field_id=f.id
     AND c.revision<=q.revision ORDER BY c.revision DESC LIMIT 1
   ) x ON true WHERE (f.claim_id,f.document_id,f.seq)=(v.claim_id,v.document_id,v.seq)
  ),'[]'::jsonb)) ORDER BY d.kind)
 FROM documents d JOIN LATERAL (
   SELECT seq,claim_id,document_id FROM versions WHERE claim_id=d.claim_id AND document_id=d.id ORDER BY seq DESC LIMIT 1
 ) v ON true LEFT JOIN jobs j ON (j.claim_id,j.document_id,j.seq)=(v.claim_id,v.document_id,v.seq)
 WHERE d.claim_id=q.claim_id
 ),'[]'::jsonb) FROM target q JOIN rulesets r ON r.label='ДТП · 1.0'
$$;
CREATE FUNCTION save_review(cid uuid,rev bigint,issues jsonb) RETURNS void
 LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,polis AS $$
DECLARE trace uuid := gen_random_uuid();
BEGIN
 DELETE FROM review_queue WHERE claim_id=cid AND revision=rev;
 IF NOT FOUND THEN RETURN; END IF;
 INSERT INTO checks(claim_id,revision,ruleset_id,complete)
 SELECT cid,rev,id,NOT EXISTS(SELECT FROM jsonb_array_elements(issues) x WHERE x->>'category'='failed')
 FROM rulesets WHERE label='ДТП · 1.0';
 INSERT INTO findings(claim_id,revision,code,field_id,evidence)
 SELECT cid,rev,x->>'code',(x->'ids'->>0)::uuid,x FROM jsonb_array_elements(issues) x;
 INSERT INTO audit_log(claim_id,revision,action,trace_id) VALUES(cid,rev,'Сверка документов завершена',trace);
 INSERT INTO outbox(claim_id,revision,topic,trace_id) VALUES(cid,rev,'check.completed',trace);
END $$;
REVOKE ALL ON FUNCTION next_review(),save_review(uuid,bigint,jsonb) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION next_review(),save_review(uuid,bigint,jsonb) TO polis_ocr;
""")


def downgrade() -> None:
    raise RuntimeError("Восстановите отдельный стенд из копии для сохранения истории проверок.")
