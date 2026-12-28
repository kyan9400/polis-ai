-- Эталонная схема для пустой БД. Владельцем объектов не должен быть пользователь приложения.
BEGIN;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE SCHEMA polis;
SET LOCAL search_path=polis,public;
CREATE TYPE role_code AS ENUM ('operator','specialist','expert','lead','auditor','admin','engineer');
CREATE TYPE stage AS ENUM ('new','processing','review','clarify','expert','ready');
CREATE TABLE departments(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), name text UNIQUE NOT NULL);
CREATE TABLE users(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), subject text UNIQUE NOT NULL, enabled boolean NOT NULL DEFAULT true);
CREATE TABLE memberships(
 department_id uuid REFERENCES departments, user_id uuid REFERENCES users, role role_code NOT NULL,
 active boolean NOT NULL DEFAULT true, PRIMARY KEY(department_id,user_id));
CREATE TABLE claims(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), number bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
 department_id uuid NOT NULL REFERENCES departments, assigned_to uuid NOT NULL,
 expert_id uuid, state stage NOT NULL DEFAULT 'new', revision bigint NOT NULL DEFAULT 1 CHECK(revision>0),
 due_at timestamptz NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 FOREIGN KEY(department_id,assigned_to) REFERENCES memberships,
 FOREIGN KEY(department_id,expert_id) REFERENCES memberships,
 CHECK(state<>'expert' OR expert_id IS NOT NULL));
CREATE INDEX queue ON claims(department_id,state,assigned_to,due_at,id);
CREATE TABLE documents(
 claim_id uuid REFERENCES claims, id uuid DEFAULT gen_random_uuid(), kind text NOT NULL,
 PRIMARY KEY(claim_id,id));
CREATE TABLE versions(
 claim_id uuid, document_id uuid, seq int CHECK(seq>0), object_key uuid UNIQUE NOT NULL,
 object_version text NOT NULL, sha256 text NOT NULL CHECK(sha256 ~ '^[0-9a-f]{64}$'),
 bytes int NOT NULL CHECK(bytes BETWEEN 1 AND 20000000), pages int NOT NULL CHECK(pages BETWEEN 1 AND 30),
 mime text NOT NULL CHECK(mime IN ('application/pdf','image/jpeg','image/png')),
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(claim_id,document_id,seq),
 UNIQUE(claim_id,sha256), FOREIGN KEY(claim_id,document_id) REFERENCES documents);
-- Текущая версия всегда имеет максимальный номер. Запись только под блокировкой дела.
CREATE TABLE fields(
 claim_id uuid, id uuid DEFAULT gen_random_uuid(), document_id uuid NOT NULL, seq int NOT NULL,
 page int NOT NULL CHECK(page>0), name text NOT NULL, raw_value text,
 fragment text NOT NULL, confidence numeric(5,4) CHECK(confidence BETWEEN 0 AND 1),
 PRIMARY KEY(claim_id,id), FOREIGN KEY(claim_id,document_id,seq) REFERENCES versions);
CREATE TABLE corrections(
 claim_id uuid, field_id uuid, revision bigint CHECK(revision>0), value text NOT NULL,
 reason text NOT NULL CHECK(btrim(reason)<>''), actor uuid NOT NULL REFERENCES users,
 created_at timestamptz NOT NULL DEFAULT now(), PRIMARY KEY(claim_id,field_id,revision),
 FOREIGN KEY(claim_id,field_id) REFERENCES fields);
CREATE TABLE rulesets(id uuid PRIMARY KEY DEFAULT gen_random_uuid(), label text NOT NULL UNIQUE,
 spec jsonb NOT NULL CHECK(jsonb_typeof(spec)='object'));
CREATE TABLE checks(
 claim_id uuid REFERENCES claims, revision bigint CHECK(revision>0), ruleset_id uuid NOT NULL REFERENCES rulesets,
 complete boolean NOT NULL DEFAULT false, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(claim_id,revision));
CREATE TABLE findings(
 claim_id uuid, revision bigint, code text, field_id uuid, blocking boolean NOT NULL DEFAULT true,
 PRIMARY KEY(claim_id,revision,code), FOREIGN KEY(claim_id,revision) REFERENCES checks,
 FOREIGN KEY(claim_id,field_id) REFERENCES fields);
CREATE TABLE drafts(
 claim_id uuid, revision bigint, body text NOT NULL, author uuid NOT NULL REFERENCES users,
 PRIMARY KEY(claim_id,revision), FOREIGN KEY(claim_id,revision) REFERENCES checks);
CREATE TABLE jobs(
 claim_id uuid REFERENCES claims, revision bigint, task text, attempts int NOT NULL DEFAULT 0 CHECK(attempts BETWEEN 0 AND 3),
 status text NOT NULL CHECK(status IN ('pending','running','done','failed','obsolete')),
 next_at timestamptz NOT NULL DEFAULT now(), lease_until timestamptz,
 PRIMARY KEY(claim_id,revision,task));
CREATE INDEX pending ON jobs(next_at) WHERE status='pending';
CREATE TABLE audit_log(
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, claim_id uuid NOT NULL REFERENCES claims,
 revision bigint NOT NULL, actor uuid REFERENCES users, action text NOT NULL, trace_id uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now());
CREATE INDEX history ON audit_log(claim_id,id);
CREATE TABLE requests(
 actor uuid REFERENCES users, operation text, key uuid, fingerprint bytea NOT NULL,
 claim_id uuid NOT NULL REFERENCES claims, revision bigint NOT NULL, created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(actor,operation,key));
CREATE TABLE outbox(
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), claim_id uuid NOT NULL REFERENCES claims, revision bigint NOT NULL,
 topic text NOT NULL CHECK(topic IN ('claim.created','document.accepted','check.completed','claim.transitioned','field.corrected','claim.assigned','job.retried')),
 trace_id uuid NOT NULL, created_at timestamptz NOT NULL DEFAULT now(), sent_at timestamptz,
 UNIQUE(claim_id,revision,topic));
CREATE INDEX dispatch ON outbox(created_at,id) WHERE sent_at IS NULL;
CREATE TABLE inbox(consumer text,event_id uuid,received_at timestamptz NOT NULL DEFAULT now(),PRIMARY KEY(consumer,event_id));
-- Поиск по делу. Векторное пространство фиксировано для всего индекса.
CREATE TABLE chunks(
 claim_id uuid, document_id uuid, seq int, page int CHECK(page>0), part int CHECK(part>=0),
 body text NOT NULL, embedding vector(384) NOT NULL,
 tokens tsvector GENERATED ALWAYS AS (to_tsvector('russian',body)) STORED,
 PRIMARY KEY(claim_id,document_id,seq,page,part),
 FOREIGN KEY(claim_id,document_id,seq) REFERENCES versions);
CREATE INDEX words ON chunks USING gin(tokens);
CREATE FUNCTION viewer() RETURNS uuid LANGUAGE sql STABLE AS $$
 SELECT nullif(current_setting('polis.actor',true),'')::uuid
$$;
-- Служебная функция возвращает только право чтения, не реквизиты пользователя.
CREATE FUNCTION readable(dep uuid, specialist uuid, expert uuid, st stage) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,polis AS $$
 SELECT EXISTS(SELECT 1 FROM memberships m JOIN users u ON u.id=m.user_id
 WHERE u.id=viewer() AND u.enabled AND m.active AND m.department_id=dep
 AND (m.role IN ('lead','operator') OR (m.role='specialist' AND specialist=u.id)
 OR (m.role='expert' AND expert=u.id AND st='expert')))
$$;
ALTER TABLE claims ENABLE ROW LEVEL SECURITY;
CREATE POLICY visible ON claims FOR SELECT USING (readable(department_id,assigned_to,expert_id,state));
DO $$ DECLARE t text; BEGIN
 FOREACH t IN ARRAY ARRAY['documents','versions','fields','corrections','checks','findings','drafts','jobs','chunks'] LOOP
 EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY',t);
 EXECUTE format('CREATE POLICY visible ON %I FOR SELECT USING (EXISTS (SELECT 1 FROM polis.claims c WHERE c.id=claim_id))',t);
 END LOOP;
END $$;
-- Последний барьер против ошибочной передачи. Полный автомат переходов реализуется в сервисе.
CREATE FUNCTION guard_claim() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,polis AS $$
BEGIN
 IF TG_OP='INSERT' THEN
  IF NEW.state<>'new' OR NEW.revision<>1 THEN RAISE EXCEPTION 'Недопустимое начало дела'; END IF;
  RETURN NEW;
 END IF;
 IF NEW.id<>OLD.id OR NEW.department_id<>OLD.department_id OR NEW.revision<>OLD.revision+1 THEN
  RAISE EXCEPTION 'Неверная ревизия или смена владельца';
 END IF;
 IF NEW.state='ready' AND (OLD.state<>'review' OR NEW.assigned_to<>OLD.assigned_to
  OR NOT EXISTS(SELECT 1 FROM memberships m JOIN users u ON u.id=m.user_id WHERE m.user_id=viewer()
   AND u.enabled AND m.active AND m.role='specialist' AND m.department_id=OLD.department_id AND u.id=OLD.assigned_to)
  OR NOT EXISTS(SELECT 1 FROM checks WHERE claim_id=OLD.id AND revision=OLD.revision AND complete)
  OR EXISTS(SELECT 1 FROM findings WHERE claim_id=OLD.id AND revision=OLD.revision AND blocking)
  OR EXISTS(SELECT 1 FROM jobs WHERE claim_id=OLD.id AND status NOT IN ('done','obsolete'))
  OR NOT EXISTS(SELECT 1 FROM versions WHERE claim_id=OLD.id))
 THEN RAISE EXCEPTION 'Передача заблокирована'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER claim_guard BEFORE INSERT OR UPDATE ON claims FOR EACH ROW EXECUTE FUNCTION guard_claim();
REVOKE ALL ON SCHEMA polis FROM PUBLIC;
COMMIT;
