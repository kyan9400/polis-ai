"""Сессии, аудит и область доступа учебного приложения."""

from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("""
SET LOCAL search_path=polis,public;
CREATE ROLE polis_web LOGIN NOSUPERUSER NOBYPASSRLS;
ALTER TABLE users ADD COLUMN password_hash text;
ALTER TABLE claims ADD COLUMN sample jsonb;
CREATE UNIQUE INDEX sample_number ON claims ((sample->>'id')) WHERE sample IS NOT NULL;
CREATE TABLE sessions(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), actor uuid NOT NULL, department_id uuid NOT NULL,
 expires_at timestamptz NOT NULL, revoked boolean NOT NULL DEFAULT false,
 FOREIGN KEY(department_id,actor) REFERENCES memberships);
CREATE INDEX session_owner ON sessions(actor,department_id) WHERE NOT revoked;
CREATE TABLE security_events(
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 created_at timestamptz NOT NULL DEFAULT now(), actor uuid REFERENCES users,
 department_id uuid REFERENCES departments, action text NOT NULL, target uuid, trace uuid NOT NULL DEFAULT gen_random_uuid());
CREATE INDEX recent_security ON security_events(department_id,id DESC);
ALTER TABLE security_events ENABLE ROW LEVEL SECURITY;
CREATE POLICY append_event ON security_events FOR INSERT WITH CHECK(true);
CREATE POLICY audit_events ON security_events FOR SELECT USING(
 department_id=nullif(current_setting('polis.department',true),'')::uuid AND EXISTS(
 SELECT FROM memberships m WHERE m.user_id=viewer() AND m.department_id=security_events.department_id
 AND active AND role IN ('auditor','admin')));
CREATE POLICY department_scope ON claims AS RESTRICTIVE FOR ALL TO polis_web
 USING(department_id=nullif(current_setting('polis.department',true),'')::uuid);
CREATE FUNCTION has_role(dep uuid,r role_code) RETURNS boolean LANGUAGE sql STABLE AS $$
 SELECT EXISTS(SELECT FROM polis.memberships WHERE department_id=dep AND user_id=polis.viewer() AND active AND role=r)
$$;
CREATE POLICY create_sample ON claims FOR INSERT TO polis_web WITH CHECK(has_role(department_id,'operator') AND sample IS NOT NULL);
CREATE POLICY edit_sample ON claims FOR UPDATE TO polis_web USING(
 has_role(department_id,'specialist') AND assigned_to=viewer() AND sample IS NOT NULL);
ALTER TABLE memberships ENABLE ROW LEVEL SECURITY;
CREATE POLICY read_members ON memberships FOR SELECT USING(true);
CREATE FUNCTION admin_scope() RETURNS SETOF uuid LANGUAGE sql STABLE SECURITY DEFINER
SET search_path=pg_catalog,polis AS $$
 SELECT m.department_id FROM memberships m JOIN users u ON u.id=m.user_id
 WHERE u.id=viewer() AND u.enabled AND m.active AND m.role='admin'
$$;
REVOKE ALL ON FUNCTION admin_scope() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION admin_scope() TO polis_web;
CREATE POLICY manage_members ON memberships FOR UPDATE TO polis_web USING(
 department_id=nullif(current_setting('polis.department',true),'')::uuid AND user_id<>viewer()
 AND EXISTS(SELECT FROM polis.admin_scope() a WHERE a=department_id));
GRANT USAGE ON SCHEMA polis TO polis_web;
GRANT SELECT ON users,memberships,departments,claims,sessions,security_events TO polis_web;
GRANT INSERT ON sessions,security_events TO polis_web;
GRANT UPDATE(revoked) ON sessions TO polis_web;
GRANT UPDATE(active,role) ON memberships TO polis_web;
GRANT INSERT(department_id,assigned_to,due_at,sample),UPDATE(sample,revision) ON claims TO polis_web;
""")


def downgrade() -> None:
    raise RuntimeError("Удаление журнала и сессий запрещено. Восстановите копию.")
