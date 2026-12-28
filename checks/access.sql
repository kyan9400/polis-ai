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
 ASSERT NOT has_table_privilege('polis.documents','SELECT');
 ASSERT NOT EXISTS(SELECT FROM pg_roles WHERE rolname=current_user AND (rolsuper OR rolbypassrls));
END $$;
RESET ROLE;
SELECT u.id AS specialist FROM users u WHERE subject='specialist' \gset
SET LOCAL ROLE polis_web;
INSERT INTO claims(department_id,assigned_to,due_at,sample)
VALUES (:'dep', :'specialist', now(), '{"id":"ДТП-тест"}') RETURNING id;
SET LOCAL polis.actor=:'specialist';
DO $$ BEGIN
 ASSERT EXISTS(SELECT FROM claims WHERE sample->>'id'='ДТП-017');
 ASSERT NOT EXISTS(SELECT FROM claims WHERE assigned_to<>viewer());
 UPDATE claims SET sample=sample,revision=revision+1 WHERE sample->>'id'='ДТП-017';
 ASSERT FOUND;
END $$;
ROLLBACK;
