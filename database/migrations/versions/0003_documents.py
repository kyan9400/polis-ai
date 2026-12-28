"""Документы, неизменяемые версии, карантин и выдача прав по делу."""

from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("""
SET LOCAL search_path=polis,public;
CREATE UNIQUE INDEX one_kind_per_claim ON documents(claim_id,kind);
ALTER TABLE versions ADD COLUMN uploaded_by uuid REFERENCES users;
CREATE TABLE quarantine(
 claim_id uuid REFERENCES claims, sha256 text NOT NULL, kind text NOT NULL,
 object_key uuid UNIQUE NOT NULL, object_version text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(claim_id,sha256));
ALTER TABLE quarantine ENABLE ROW LEVEL SECURITY;
CREATE POLICY manage_queue ON quarantine FOR ALL TO polis_web USING(
 EXISTS(SELECT FROM claims c WHERE c.id=claim_id AND has_role(c.department_id,'operator')));
GRANT SELECT,INSERT,DELETE ON quarantine TO polis_web;
CREATE POLICY handle_claim ON claims FOR UPDATE TO polis_web USING(
 sample IS NOT NULL AND (has_role(department_id,'operator') OR has_role(department_id,'lead')));
GRANT UPDATE(assigned_to) ON claims TO polis_web;
CREATE POLICY add_document ON documents FOR INSERT TO polis_web WITH CHECK(
 EXISTS(SELECT FROM claims c WHERE c.id=claim_id AND has_role(c.department_id,'operator')));
CREATE POLICY add_version ON versions FOR INSERT TO polis_web WITH CHECK(
 uploaded_by=viewer() AND EXISTS(SELECT FROM claims c WHERE c.id=claim_id AND has_role(c.department_id,'operator')));
GRANT SELECT,INSERT ON documents,versions TO polis_web;
ALTER TABLE audit_log ENABLE ROW LEVEL SECURITY;
CREATE POLICY append_history ON audit_log FOR INSERT TO polis_web WITH CHECK(
 actor=viewer() AND EXISTS(SELECT FROM claims c WHERE c.id=claim_id));
GRANT INSERT ON audit_log TO polis_web;
ALTER TABLE outbox ENABLE ROW LEVEL SECURITY;
CREATE POLICY emit ON outbox FOR INSERT TO polis_web WITH CHECK(
 EXISTS(SELECT FROM claims c WHERE c.id=claim_id));
GRANT INSERT ON outbox TO polis_web;
ALTER TABLE requests ENABLE ROW LEVEL SECURITY;
CREATE POLICY receipts ON requests FOR ALL TO polis_web USING(actor=viewer()
 AND EXISTS(SELECT FROM claims c WHERE c.id=claim_id));
GRANT SELECT,INSERT ON requests TO polis_web;
""")


def downgrade() -> None:
    raise RuntimeError("Откат удалил бы историю документов. Восстановите отдельный стенд из копии.")
