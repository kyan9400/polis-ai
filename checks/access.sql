-- Проверка прав веб-роли без фильтра отдела в прикладном запросе.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path=polis,public;
SELECT m.department_id AS dep,u.id AS usr FROM memberships m JOIN users u ON u.id=m.user_id WHERE subject='operator' \gset
SET LOCAL ROLE polis_web;
SET LOCAL polis.actor=:'usr';
DO $$ BEGIN ASSERT NOT EXISTS(SELECT FROM claims); END $$;
SET LOCAL polis.department=:'dep';
DO $$
BEGIN
 ASSERT EXISTS(SELECT FROM claims WHERE sample->>'id'='ДТП-017');
 ASSERT NOT EXISTS(SELECT FROM claims WHERE sample->>'id'='ДТП-101');
 ASSERT NOT EXISTS(SELECT FROM security_events);
 ASSERT NOT has_table_privilege('polis.security_events','UPDATE');
 ASSERT NOT has_table_privilege('polis.security_events','DELETE');
 ASSERT NOT has_table_privilege('polis.security_events','TRUNCATE');
 ASSERT NOT has_table_privilege('polis.versions','UPDATE');
 ASSERT NOT has_table_privilege('polis.documents','DELETE');
 ASSERT NOT EXISTS(SELECT FROM pg_roles WHERE rolname=current_user AND (rolsuper OR rolbypassrls));
END $$;
RESET ROLE;
SELECT u.id AS specialist FROM users u WHERE subject='specialist' \gset
SET LOCAL ROLE polis_web;
INSERT INTO claims(department_id,assigned_to,due_at,sample)
VALUES (:'dep', :'specialist', now(), '{"id":"ДТП-тест"}') RETURNING id AS sample \gset
INSERT INTO documents(claim_id,kind) VALUES (:'sample','application') RETURNING id AS document \gset
INSERT INTO versions(claim_id,document_id,seq,object_key,object_version,sha256,bytes,pages,mime,uploaded_by)
SELECT :'sample',:'document',n,gen_random_uuid(),'demo',repeat(n::text,64),30,1,'image/png',viewer()
FROM generate_series(1,2) n;
DO $$ DECLARE current_claim uuid; BEGIN
 SELECT id INTO current_claim FROM claims WHERE sample->>'id'='ДТП-тест';
 ASSERT (SELECT count(*) FROM versions WHERE claim_id=current_claim)=2;
 ASSERT EXISTS(SELECT FROM jobs WHERE claim_id=current_claim AND seq=1 AND status='obsolete');
 ASSERT EXISTS(SELECT FROM jobs WHERE claim_id=current_claim AND seq=2 AND status='pending');
 ASSERT NOT has_table_privilege('polis.jobs','UPDATE');
 ASSERT NOT has_table_privilege('polis.fields','INSERT');
 BEGIN
   INSERT INTO versions(claim_id,document_id,seq,object_key,object_version,sha256,bytes,pages,mime,uploaded_by)
   SELECT claim_id,document_id,3,gen_random_uuid(),'demo',sha256,bytes,pages,mime,viewer()
   FROM versions WHERE claim_id=current_claim AND seq=1;
   RAISE EXCEPTION 'Дубликат вопреки ограничению';
 EXCEPTION WHEN unique_violation THEN NULL;
 END;
END $$;
SET LOCAL polis.actor=:'specialist';
DO $$ BEGIN
 ASSERT EXISTS(SELECT FROM versions JOIN claims ON claim_id=claims.id WHERE sample->>'id'='ДТП-тест');
END $$;
SET LOCAL polis.actor=:'usr';
UPDATE claims SET assigned_to=(SELECT id FROM users WHERE subject='second'),revision=revision+1 WHERE id=:'sample';
SET LOCAL polis.actor=:'specialist';
DO $$ BEGIN
 ASSERT NOT EXISTS(SELECT FROM jobs WHERE task LIKE 'ocr:%' AND claim_id NOT IN (SELECT id FROM claims));
 ASSERT NOT EXISTS(SELECT FROM versions JOIN claims ON claim_id=claims.id WHERE sample->>'id'='ДТП-тест');
END $$;
DO $$ BEGIN
 ASSERT EXISTS(SELECT FROM claims WHERE sample->>'id'='ДТП-017');
 ASSERT NOT EXISTS(SELECT FROM claims WHERE assigned_to<>viewer());
 UPDATE claims SET sample=sample,revision=revision+1 WHERE sample->>'id'='ДТП-017';
 ASSERT FOUND;
END $$;
ROLLBACK;
