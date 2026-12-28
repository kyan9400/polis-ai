"""Сводки отдела и технические показатели без содержимого дел."""

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("""
SET LOCAL search_path=polis,public;
ALTER TABLE jobs ADD COLUMN finished_at timestamptz;
CREATE FUNCTION stamp_result() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog AS $$
BEGIN
 IF NEW.status IN ('done','failed') AND OLD.status IS DISTINCT FROM NEW.status THEN
   NEW.finished_at=clock_timestamp();
 ELSIF NEW.status IN ('pending','running') THEN NEW.finished_at=NULL;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER stamp_result BEFORE UPDATE OF status ON jobs FOR EACH ROW EXECUTE FUNCTION stamp_result();
CREATE INDEX jobs_finished ON jobs(finished_at) WHERE finished_at IS NOT NULL;
CREATE INDEX corrections_time ON corrections(created_at);
CREATE TABLE answer_stats(
 id uuid PRIMARY KEY, claim_id uuid NOT NULL REFERENCES claims, actor uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), cited boolean NOT NULL,
 elapsed_ms integer NOT NULL CHECK(elapsed_ms>=0), helpful boolean
);
CREATE INDEX answer_period ON answer_stats(created_at,claim_id);
ALTER TABLE answer_stats ENABLE ROW LEVEL SECURITY;
CREATE POLICY own_answer ON answer_stats FOR ALL TO polis_web USING(
 actor=viewer() AND EXISTS(SELECT FROM claims WHERE id=answer_stats.claim_id));
GRANT INSERT(id,claim_id,actor,cited,elapsed_ms),SELECT(id,helpful),UPDATE(helpful)
 ON answer_stats TO polis_web;

CREATE FUNCTION quality_data(dep uuid, since_at timestamptz) RETURNS jsonb
LANGUAGE sql STABLE SET search_path=pg_catalog,polis AS $$
 WITH reviewed AS (
 SELECT DISTINCT ON (r.claim_id,r.field_id) f.raw_value=r.value AS exact
 FROM corrections r JOIN claims c ON c.id=r.claim_id
 JOIN fields f ON (f.claim_id,f.id)=(r.claim_id,r.field_id)
 JOIN jobs j ON (j.claim_id,j.document_id,j.seq)=(f.claim_id,f.document_id,f.seq)
 WHERE (dep IS NULL OR c.department_id=dep) AND r.created_at>=since_at
 AND j.methods[f.page]='ocr'
 ORDER BY r.claim_id,r.field_id,r.revision DESC
 ), docs AS (
 SELECT j.status,extract(epoch FROM j.finished_at-v.created_at) AS seconds
 FROM jobs j JOIN claims c ON c.id=j.claim_id JOIN versions v
 ON (v.claim_id,v.document_id,v.seq)=(j.claim_id,j.document_id,j.seq)
 WHERE (dep IS NULL OR c.department_id=dep) AND j.finished_at>=since_at
 AND j.status IN ('done','failed')
 ), responses AS (
 SELECT cited,helpful,elapsed_ms FROM answer_stats a JOIN claims c ON a.claim_id=c.id
 WHERE (dep IS NULL OR c.department_id=dep) AND a.created_at>=since_at
 )
 SELECT (SELECT jsonb_build_object('reviewed',count(*),'exact',count(*) FILTER(WHERE exact)) FROM reviewed)
 || (SELECT jsonb_build_object('done',count(*) FILTER(WHERE status='done'),
 'failed',count(*) FILTER(WHERE status='failed'),
 'ocr_p50',percentile_cont(0.5) WITHIN GROUP(ORDER BY seconds) FILTER(WHERE status='done'),
 'ocr_p95',percentile_cont(0.95) WITHIN GROUP(ORDER BY seconds) FILTER(WHERE status='done')) FROM docs)
 || (SELECT jsonb_build_object('answers',count(*),'cited',count(*) FILTER(WHERE cited),
 'rated',count(helpful),'positive',count(*) FILTER(WHERE helpful),
 'answer_p95',percentile_cont(0.95) WITHIN GROUP(ORDER BY elapsed_ms)/1000) FROM responses)
$$;
REVOKE ALL ON FUNCTION quality_data(uuid,timestamptz) FROM PUBLIC;
CREATE FUNCTION department_quality(days integer) RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER
SET search_path=pg_catalog,polis AS $$
 SELECT quality_data(d,now()-days*interval '24 hours') FROM admin_scope() d
 WHERE d=nullif(current_setting('polis.department',true),'')::uuid AND days IN (1,7,30)
$$;
REVOKE ALL ON FUNCTION department_quality(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION department_quality(integer) TO polis_web;
CREATE FUNCTION monitoring_day() RETURNS jsonb LANGUAGE sql STABLE SECURITY DEFINER
SET search_path=pg_catalog,polis AS $$ SELECT quality_data(NULL,now()-interval '24 hours') $$;
REVOKE ALL ON FUNCTION monitoring_day() FROM PUBLIC;
""")


def downgrade() -> None:
    raise RuntimeError("Восстановите отдельный стенд из резервной копии.")
