"""Доставка событий и персональные уведомления."""

from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("""
SET LOCAL search_path=polis,public;
CREATE ROLE polis_relay LOGIN NOSUPERUSER NOBYPASSRLS;
GRANT USAGE ON SCHEMA polis TO polis_relay;
ALTER TABLE outbox ADD COLUMN position bigint GENERATED ALWAYS AS IDENTITY;
CREATE UNIQUE INDEX events_position ON outbox(position);
CREATE INDEX events_order ON outbox(claim_id,revision,position) WHERE sent_at IS NULL;
GRANT SELECT,UPDATE(sent_at) ON outbox TO polis_relay;
CREATE POLICY dispatch_events ON outbox FOR ALL TO polis_relay USING(true);
GRANT SELECT ON outbox TO polis_web;
CREATE POLICY events_for_case ON outbox FOR SELECT TO polis_web USING(
 EXISTS(SELECT FROM claims c WHERE c.id=outbox.claim_id));

CREATE TABLE notices(
 event_id uuid PRIMARY KEY REFERENCES outbox, claim_id uuid NOT NULL REFERENCES claims,
 recipient uuid NOT NULL REFERENCES users, created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 read_at timestamptz);
CREATE INDEX personal_feed ON notices(recipient,created_at DESC,event_id DESC);
ALTER TABLE notices ENABLE ROW LEVEL SECURITY;
GRANT SELECT,UPDATE(read_at) ON notices TO polis_web;
CREATE POLICY personal ON notices TO polis_web USING(
 recipient=viewer() AND EXISTS(SELECT FROM claims c WHERE c.id=notices.claim_id AND c.assigned_to=viewer()));

CREATE TABLE deliveries(
 event_id uuid PRIMARY KEY REFERENCES outbox, department_id uuid NOT NULL REFERENCES departments,
 destination text NOT NULL, state text NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','sent','dead')),
 attempts int NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 5),
 next_at timestamptz NOT NULL DEFAULT now(), last_code integer, sent_at timestamptz);
CREATE INDEX due_delivery ON deliveries(next_at,event_id) WHERE state='pending';
ALTER TABLE deliveries ENABLE ROW LEVEL SECURITY;
GRANT SELECT,UPDATE(state,attempts,next_at,last_code,sent_at) ON deliveries TO polis_relay;
CREATE POLICY deliver ON deliveries FOR ALL TO polis_relay USING(true);
GRANT SELECT(event_id,department_id,state,attempts,next_at,last_code,sent_at),
 UPDATE(state,attempts,next_at,last_code) ON deliveries TO polis_web;
CREATE POLICY delivery_admin ON deliveries TO polis_web USING(
 department_id=nullif(current_setting('polis.department',true),'')::uuid
 AND department_id IN (SELECT admin_scope()));

CREATE TABLE rejected_events(
 part int, offset_id bigint, reason text NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(part,offset_id));
GRANT INSERT ON rejected_events TO polis_relay;
CREATE FUNCTION accept_event(eid uuid,dep uuid,dest text) RETURNS boolean
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,polis AS $$
BEGIN
 INSERT INTO inbox(consumer,event_id) VALUES('workflow-v1',eid) ON CONFLICT DO NOTHING;
 IF NOT FOUND THEN RETURN false; END IF;
 INSERT INTO notices(event_id,claim_id,recipient)
 SELECT e.id,c.id,c.assigned_to FROM outbox e JOIN claims c ON c.id=e.claim_id
 WHERE e.id=eid AND e.topic IN ('claim.created','claim.assigned','document.accepted','check.completed','field.corrected','claim.transitioned','job.retried');
 INSERT INTO deliveries(event_id,department_id,destination)
 SELECT e.id,c.department_id,dest FROM outbox e JOIN claims c ON c.id=e.claim_id
 WHERE e.id=eid AND c.department_id=dep AND dest IS NOT NULL;
 RETURN true;
END $$;
REVOKE ALL ON FUNCTION accept_event(uuid,uuid,text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION accept_event(uuid,uuid,text) TO polis_relay;
""")


def downgrade() -> None:
    raise RuntimeError("Восстановите стенд из резервной копии.")
