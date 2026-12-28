CREATE TABLE IF NOT EXISTS projects(id text PRIMARY KEY,tenant text NOT NULL, title text NOT NULL);
CREATE TABLE IF NOT EXISTS members(
 id text PRIMARY KEY,project text REFERENCES projects,role text NOT NULL, pwd text NOT NULL,
 enabled boolean NOT NULL DEFAULT true, UNIQUE(project,role,id)
);
CREATE TABLE IF NOT EXISTS sessions(
 digest text PRIMARY KEY,actor text REFERENCES members,deadline timestamptz NOT NULL
);
CREATE TABLE IF NOT EXISTS assets(
 id text PRIMARY KEY,project text REFERENCES projects,name text NOT NULL,kind text NOT NULL,
 profile jsonb NOT NULL,secret_ref text,created timestamptz DEFAULT now(),UNIQUE(project,name)
);
CREATE TABLE IF NOT EXISTS dialogues(
 id text PRIMARY KEY,project text REFERENCES projects,actor text REFERENCES members,
 messages jsonb NOT NULL,ready boolean DEFAULT false,created timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS versions(
 id text PRIMARY KEY,project text REFERENCES projects,actor text REFERENCES members,
 artifact jsonb NOT NULL,sha text NOT NULL,created timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS preparations(
 id text PRIMARY KEY,project text REFERENCES projects,version text REFERENCES versions,
 maker text REFERENCES members,facts jsonb NOT NULL,fingerprint text NOT NULL,
 state text NOT NULL DEFAULT 'pending',created timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS decisions(
 prep text REFERENCES preparations,slot text NOT NULL,actor text REFERENCES members,approved boolean NOT NULL,
 reason text NOT NULL,fingerprint text NOT NULL,created timestamptz DEFAULT now(),
 PRIMARY KEY(prep,slot),UNIQUE(prep,actor)
);
CREATE TABLE IF NOT EXISTS capability_use(jti text PRIMARY KEY,created timestamptz DEFAULT now());
CREATE TABLE IF NOT EXISTS runs(
 id text PRIMARY KEY,project text REFERENCES projects,prep text UNIQUE REFERENCES preparations,
 actor text REFERENCES members,job text UNIQUE NOT NULL,state text NOT NULL,metrics jsonb DEFAULT '{}',
 diagnosis text DEFAULT '',request_id text NOT NULL,created timestamptz DEFAULT now(),
 started timestamptz,ended timestamptz,UNIQUE(project,request_id)
);
CREATE TABLE IF NOT EXISTS metrics(
 run text REFERENCES runs, created timestamptz DEFAULT clock_timestamp(), snapshot jsonb NOT NULL
);
CREATE TABLE IF NOT EXISTS outbox(
 id text PRIMARY KEY,run text REFERENCES runs,action text NOT NULL, signature text NOT NULL,
 delivered timestamptz,consumed timestamptz, created timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS events(
 seq bigserial PRIMARY KEY,project text NOT NULL,actor text NOT NULL,kind text NOT NULL,
 details jsonb NOT NULL,stamp text NOT NULL,prev text NOT NULL,digest text NOT NULL,signature text NOT NULL
);
CREATE TABLE IF NOT EXISTS benchmarks(
 id text PRIMARY KEY,project text NOT NULL, report jsonb NOT NULL,created timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS policy(
 project text PRIMARY KEY,rev integer NOT NULL, cap integer NOT NULL
);
CREATE OR REPLACE FUNCTION frozen() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'immutable artifact'; END $$;
DO $$
DECLARE t text;
BEGIN
FOREACH t IN ARRAY ARRAY['events','versions','decisions','capability_use'] LOOP
 EXECUTE format('CREATE OR REPLACE TRIGGER immutable BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION frozen()',t);
END LOOP;
END $$;


CREATE TABLE IF NOT EXISTS schedules(
 id text PRIMARY KEY, project text NOT NULL, maker text NOT NULL, version text REFERENCES versions,
 slots jsonb NOT NULL, interval_minutes int NOT NULL CHECK(interval_minutes>=5),
 next_at timestamptz NOT NULL, enabled boolean DEFAULT true, last_prep text REFERENCES preparations
);
CREATE TABLE IF NOT EXISTS restores(
 prep text PRIMARY KEY REFERENCES preparations,run text REFERENCES runs,actor text NOT NULL,
 state text DEFAULT 'waiting',created timestamptz DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS live_restore ON restores(run) WHERE state IN ('waiting','approved');
CREATE TABLE IF NOT EXISTS rotations(project text PRIMARY KEY, rev int NOT NULL);
INSERT INTO rotations VALUES('demo',1) ON CONFLICT DO NOTHING;
CREATE OR REPLACE FUNCTION guard_facts() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF (NEW.id,NEW.project,NEW.version,NEW.maker,NEW.facts,NEW.fingerprint,NEW.created) IS DISTINCT FROM
    (OLD.id,OLD.project,OLD.version,OLD.maker,OLD.facts,OLD.fingerprint,OLD.created)
 THEN RAISE EXCEPTION 'immutable preparation'; END IF;
 RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER prep_guard BEFORE UPDATE ON preparations FOR EACH ROW EXECUTE FUNCTION guard_facts();
