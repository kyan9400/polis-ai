"""Задания распознавания только для принятых версий."""

from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("""
SET LOCAL search_path=polis,public;
CREATE ROLE polis_ocr LOGIN NOSUPERUSER NOBYPASSRLS;
GRANT USAGE ON SCHEMA polis TO polis_ocr;
ALTER TABLE jobs
 ADD COLUMN document_id uuid,
 ADD COLUMN seq int,
 ADD COLUMN token uuid,
 ADD COLUMN detected text,
 ADD COLUMN methods text[],
 ADD COLUMN problem text,
 ADD FOREIGN KEY(claim_id,document_id,seq) REFERENCES versions,
 ADD UNIQUE(claim_id,document_id,seq);
CREATE INDEX recognized_fields ON fields(claim_id,document_id,seq);
GRANT SELECT(id) ON claims TO polis_ocr;
GRANT SELECT ON jobs,fields TO polis_web;
GRANT SELECT ON jobs,versions TO polis_ocr;
GRANT UPDATE(attempts,status,lease_until,token,next_at,detected,methods,problem) ON jobs TO polis_ocr;
GRANT INSERT ON fields,audit_log TO polis_ocr;
CREATE POLICY ocr_jobs ON jobs FOR ALL TO polis_ocr USING(document_id IS NOT NULL);
CREATE POLICY ocr_input ON versions FOR SELECT TO polis_ocr USING(true);
CREATE POLICY ocr_output ON fields FOR INSERT TO polis_ocr WITH CHECK(
 EXISTS(SELECT FROM jobs j WHERE j.claim_id=fields.claim_id AND j.document_id=fields.document_id
 AND j.seq=fields.seq AND j.status='running'));
CREATE POLICY ocr_audit ON audit_log FOR INSERT TO polis_ocr WITH CHECK(actor IS NULL);
CREATE FUNCTION enqueue_ocr() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path=pg_catalog,polis AS $$
BEGIN
 UPDATE jobs SET status='obsolete',token=NULL,lease_until=NULL
 WHERE claim_id=NEW.claim_id AND document_id=NEW.document_id AND seq<NEW.seq
 AND status IN ('pending','running','failed');
 INSERT INTO jobs(claim_id,revision,task,document_id,seq,status)
 SELECT id,revision+1,'ocr:'||NEW.document_id||':'||NEW.seq,NEW.document_id,NEW.seq,'pending'
 FROM claims WHERE id=NEW.claim_id;
 RETURN NEW;
END $$;
CREATE TRIGGER schedule_version AFTER INSERT ON versions FOR EACH ROW EXECUTE FUNCTION enqueue_ocr();
INSERT INTO jobs(claim_id,revision,task,document_id,seq,status)
 SELECT DISTINCT ON(v.claim_id,v.document_id) v.claim_id,c.revision,'ocr:'||v.document_id||':'||v.seq,v.document_id,v.seq,'pending'
 FROM versions v JOIN claims c ON c.id=v.claim_id ORDER BY v.claim_id,v.document_id,v.seq DESC;
""")


def downgrade() -> None:
    raise RuntimeError(
        "Восстановите отдельный стенд из копии, чтобы сохранить историю распознавания."
    )
