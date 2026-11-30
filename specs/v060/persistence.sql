-- DRAFT, synthetic P02/P03 vertical slice; not a production migration.
PRAGMA foreign_keys=ON;
BEGIN IMMEDIATE;
CREATE TABLE project (
  id TEXT PRIMARY KEY NOT NULL,
  revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0),
  state TEXT NOT NULL CHECK(state IN ('DISCOVERY','DESIGN','APPROVED','DEVELOPMENT','RELEASED'))
) STRICT;
CREATE TABLE requirement_version (
  project_id TEXT NOT NULL REFERENCES project(id),
  id TEXT NOT NULL, version INTEGER NOT NULL CHECK(version>0),
  content_hash TEXT NOT NULL CHECK(length(content_hash)=64 AND content_hash NOT GLOB '*[^0-9a-f]*'),
  PRIMARY KEY(project_id,id,version)
) STRICT;
CREATE TABLE requirement_approval (
  project_id TEXT NOT NULL, id TEXT NOT NULL, version INTEGER NOT NULL,
  decision_ref TEXT NOT NULL, policy_hash TEXT NOT NULL CHECK(length(policy_hash)=64 AND policy_hash NOT GLOB '*[^0-9a-f]*'),
  PRIMARY KEY(project_id,id,version),
  FOREIGN KEY(project_id,id,version) REFERENCES requirement_version(project_id,id,version)
) STRICT;
CREATE TABLE run (
  project_id TEXT NOT NULL REFERENCES project(id), id TEXT NOT NULL,
  contract_hash TEXT NOT NULL CHECK(length(contract_hash)=64 AND contract_hash NOT GLOB '*[^0-9a-f]*'),
  revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0),
  state TEXT NOT NULL CHECK(state IN ('INITIALIZING','RUNNING','PAUSED','RECOVERING','COMPLETED','STOPPED')),
  stop_intent INTEGER NOT NULL DEFAULT 0 CHECK(stop_intent IN (0,1)),
  PRIMARY KEY(project_id,id), CHECK(state!='COMPLETED' OR stop_intent=0)
) STRICT;
CREATE TABLE task (
  project_id TEXT NOT NULL, id TEXT NOT NULL, requirement_id TEXT NOT NULL, requirement_version INTEGER NOT NULL,
  revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0),
  state TEXT NOT NULL CHECK(state IN ('BACKLOG','READY','IMPLEMENTING','TESTING','VERIFYING','REVIEWING','ACCEPTED','BLOCKED','QUARANTINED','CANCELLED')),
  PRIMARY KEY(project_id,id),
  FOREIGN KEY(project_id,requirement_id,requirement_version) REFERENCES requirement_version(project_id,id,version)
) STRICT;
CREATE TABLE task_dependency (
  project_id TEXT NOT NULL, task_id TEXT NOT NULL, depends_on TEXT NOT NULL,
  PRIMARY KEY(project_id,task_id,depends_on), CHECK(task_id!=depends_on),
  FOREIGN KEY(project_id,task_id) REFERENCES task(project_id,id),
  FOREIGN KEY(project_id,depends_on) REFERENCES task(project_id,id)
) STRICT;
CREATE TABLE attempt (
  project_id TEXT NOT NULL, id TEXT NOT NULL, run_id TEXT NOT NULL, task_id TEXT NOT NULL,
  ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 3), fence INTEGER NOT NULL CHECK(fence>0),
  PRIMARY KEY(project_id,id), UNIQUE(project_id,run_id,task_id,ordinal), UNIQUE(project_id,task_id,fence),
  FOREIGN KEY(project_id,run_id) REFERENCES run(project_id,id),
  FOREIGN KEY(project_id,task_id) REFERENCES task(project_id,id)
) STRICT;
CREATE TABLE stream_head (
  project_id TEXT NOT NULL REFERENCES project(id), stream_id TEXT NOT NULL, epoch TEXT NOT NULL,
  last_seq INTEGER NOT NULL DEFAULT 0 CHECK(last_seq>=0), PRIMARY KEY(project_id,stream_id,epoch)
) STRICT;
CREATE TABLE event_journal (
  project_id TEXT NOT NULL, stream_id TEXT NOT NULL, epoch TEXT NOT NULL, seq INTEGER NOT NULL CHECK(seq>0),
  event_id TEXT NOT NULL UNIQUE, topic TEXT NOT NULL, payload_json TEXT NOT NULL CHECK(json_valid(payload_json)),
  PRIMARY KEY(project_id,stream_id,epoch,seq),
  FOREIGN KEY(project_id,stream_id,epoch) REFERENCES stream_head(project_id,stream_id,epoch)
) STRICT;
CREATE TABLE command_receipt (
  project_id TEXT NOT NULL REFERENCES project(id), principal_id TEXT NOT NULL, scope_key TEXT NOT NULL, idem_key TEXT NOT NULL,
  digest TEXT NOT NULL CHECK(length(digest)=64 AND digest NOT GLOB '*[^0-9a-f]*'), result_json TEXT NOT NULL CHECK(json_valid(result_json)),
  PRIMARY KEY(project_id,principal_id,scope_key,idem_key)
) STRICT;
CREATE TABLE subscriber_offset (
  project_id TEXT NOT NULL, subscriber_id TEXT NOT NULL, stream_id TEXT NOT NULL, epoch TEXT NOT NULL,
  last_ack INTEGER NOT NULL CHECK(last_ack>=0), PRIMARY KEY(project_id,subscriber_id,stream_id,epoch),
  FOREIGN KEY(project_id,stream_id,epoch) REFERENCES stream_head(project_id,stream_id,epoch)
) STRICT;
PRAGMA user_version=1;
COMMIT;
