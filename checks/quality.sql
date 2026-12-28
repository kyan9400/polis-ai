-- Контроль расчётов внутри откатываемой транзакции.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path=polis,public;
INSERT INTO departments(name) VALUES ('Контроль качества') RETURNING id AS dep \gset
INSERT INTO users(subject) VALUES ('Контрольная запись') RETURNING id AS usr \gset
INSERT INTO memberships VALUES (:'dep',:'usr','admin',true);
INSERT INTO claims(department_id,assigned_to,due_at) VALUES (:'dep',:'usr',now()+interval '1 day') RETURNING id AS cid \gset
INSERT INTO documents(claim_id,kind) VALUES (:'cid','полис') RETURNING id AS doc \gset
INSERT INTO versions(claim_id,document_id,seq,object_key,object_version,sha256,bytes,pages,mime,created_at)
VALUES(:'cid',:'doc',1,gen_random_uuid(),'1',repeat('1',64),100,2,'application/pdf',now()-interval '10 seconds');
UPDATE jobs SET status='done',methods=ARRAY['ocr','text'] WHERE claim_id=:'cid';
INSERT INTO fields(claim_id,document_id,seq,page,name,raw_value,fragment)
SELECT :'cid',:'doc',1,pg,'поле'||n,'123','123' FROM (VALUES(1,1),(1,2),(2,3)) t(pg,n);
INSERT INTO corrections(claim_id,field_id,revision,value,reason,actor)
SELECT claim_id,id,1,'123','проверено',:'usr' FROM fields WHERE claim_id=:'cid';
INSERT INTO corrections(claim_id,field_id,revision,value,reason,actor)
SELECT claim_id,id,2,'456','исправлено',:'usr' FROM fields WHERE claim_id=:'cid' AND name='поле1';
SET LOCAL polis.actor=:'usr';
SET LOCAL polis.department=:'dep';
SET LOCAL ROLE polis_web;
DO $$ DECLARE d jsonb:=department_quality(1); BEGIN
 ASSERT d @> '{"reviewed":2,"exact":1,"done":1,"failed":0,"answers":0,"answer_p95":null}';
 ASSERT (d->>'ocr_p95')::float>=10;
 ASSERT NOT has_function_privilege('polis_web','polis.monitoring_day()','execute');
 ASSERT NOT has_function_privilege('polis_web','polis.quality_data(uuid,timestamptz)','execute');
 ASSERT NOT EXISTS(SELECT FROM fields);
END $$;
SET LOCAL polis.department='';
DO $$ BEGIN ASSERT department_quality(1) IS NULL; END $$;
ROLLBACK;
