"""Страницы документа для поиска по текущим версиям."""

from alembic import op

revision = "0006"
down_revision = "0005"


def upgrade() -> None:
    op.get_bind().exec_driver_sql("""
SET LOCAL search_path=polis,public;
ALTER TABLE chunks ALTER COLUMN embedding DROP NOT NULL;
CREATE INDEX chunks_pending ON chunks(claim_id,document_id,seq) WHERE embedding IS NULL;
GRANT SELECT ON chunks TO polis_web;
GRANT SELECT,INSERT,UPDATE(embedding) ON chunks TO polis_ocr;
CREATE POLICY index_read ON chunks FOR SELECT TO polis_ocr USING(true);
CREATE POLICY index_write ON chunks FOR INSERT TO polis_ocr WITH CHECK(
 embedding IS NULL AND EXISTS(SELECT FROM jobs j WHERE j.claim_id=chunks.claim_id
 AND j.document_id=chunks.document_id AND j.seq=chunks.seq AND j.status='running'));
CREATE POLICY index_vectors ON chunks FOR UPDATE TO polis_ocr USING(embedding IS NULL)
 WITH CHECK(embedding IS NOT NULL);
-- Старые файлы не читались целиком. Переносим только сохранённые цитаты, без повторного OCR.
INSERT INTO chunks(claim_id,document_id,seq,page,part,body)
 SELECT claim_id,document_id,seq,page,row_number() OVER(
  PARTITION BY claim_id,document_id,seq,page ORDER BY fragment)-1,fragment
 FROM (SELECT DISTINCT claim_id,document_id,seq,page,fragment FROM fields WHERE btrim(fragment)<>'') p
 ON CONFLICT DO NOTHING;
""")


def downgrade() -> None:
    raise RuntimeError("Восстановите отдельный стенд из резервной копии.")
