-- Запуск через psql от владельца с правом создания тестовой роли, только в изолированной БД.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path=polis,public;
CREATE ROLE polis_probe NOLOGIN;
GRANT USAGE ON SCHEMA polis TO polis_probe;
GRANT SELECT ON claims,versions,chunks TO polis_probe;
INSERT INTO departments(name) VALUES ('Первый') RETURNING id AS dep \gset
INSERT INTO departments(name) VALUES ('Второй') RETURNING id AS other \gset
INSERT INTO users(subject) VALUES ('Сотрудник') RETURNING id AS usr \gset
INSERT INTO users(subject) VALUES ('Чужой') RETURNING id AS stranger \gset
INSERT INTO memberships VALUES (:'dep',:'usr','specialist',true),(:'other',:'stranger','lead',true);
INSERT INTO claims(department_id,assigned_to,due_at) VALUES (:'dep',:'usr',now()+interval '1 day') RETURNING id AS cid \gset
INSERT INTO documents(claim_id,kind) VALUES (:'cid','полис') RETURNING id AS doc \gset
INSERT INTO versions(claim_id,document_id,seq,object_key,object_version,sha256,bytes,pages,mime)
SELECT :'cid',:'doc',i,gen_random_uuid(),i::text,repeat(i::text,64),100,1,'application/pdf' FROM generate_series(1,2) i;
INSERT INTO chunks SELECT :'cid',:'doc',i,1,0,'Полис '||i,array_fill(1::real,ARRAY[384])::vector FROM generate_series(1,2) i;
INSERT INTO rulesets(label,spec) VALUES ('Учебные правила','{}') RETURNING id AS rid \gset
UPDATE claims SET revision=2,state='review' WHERE id=:'cid';
INSERT INTO checks(claim_id,revision,ruleset_id,complete) VALUES (:'cid',2,:'rid',true);
INSERT INTO findings(claim_id,revision,code) VALUES (:'cid',2,'нет приложения');
SET LOCAL polis.actor=:'usr';
SET LOCAL polis.test_claim=:'cid';
DO $$ DECLARE test_id uuid := current_setting('polis.test_claim')::uuid; BEGIN
 BEGIN
  UPDATE claims SET revision=3,state='ready' WHERE id=test_id;
  RAISE EXCEPTION 'Не заблокировано' USING ERRCODE='23514';
 EXCEPTION WHEN raise_exception THEN ASSERT SQLERRM='Передача заблокирована'; END;
 BEGIN
  INSERT INTO versions SELECT claim_id,document_id,3,gen_random_uuid(),'3',sha256,bytes,pages,mime,now() FROM versions WHERE claim_id=test_id LIMIT 1;
  RAISE EXCEPTION 'Дубликат принят';
 EXCEPTION WHEN unique_violation THEN ASSERT SQLERRM IS NOT NULL; END;
 UPDATE claims SET revision=3 WHERE id=test_id AND revision=1;
 ASSERT NOT FOUND;
END $$;
UPDATE claims SET revision=3 WHERE id=:'cid';
INSERT INTO checks(claim_id,revision,ruleset_id,complete) VALUES (:'cid',3,:'rid',true);
UPDATE jobs SET status='done' WHERE claim_id=:'cid' AND status='pending';
UPDATE claims SET revision=4,state='ready' WHERE id=:'cid';
DO $$ BEGIN ASSERT (SELECT count(*) FROM claims WHERE state='ready' AND id=current_setting('polis.test_claim')::uuid)=1; END $$;
\ir ../database/search.sql
SET LOCAL ROLE polis_probe;
DO $$ BEGIN ASSERT (SELECT count(*) FROM chunks)=2; END $$;
EXECUTE polis_search(:'cid','Полис',array_fill(1::real,ARRAY[384])::vector,5);
SET LOCAL polis.actor=:'stranger';
DO $$ BEGIN ASSERT NOT EXISTS(SELECT FROM claims); ASSERT NOT EXISTS(SELECT FROM chunks); END $$;
RESET ROLE;
UPDATE memberships SET active=false WHERE user_id=:'usr';
SET LOCAL polis.actor=:'usr';
SET LOCAL ROLE polis_probe;
DO $$ BEGIN ASSERT NOT EXISTS(SELECT FROM versions); END $$;
ROLLBACK;
