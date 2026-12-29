"""Durable trusted state store: SQLite behind StorePort (blueprint §7; MT-CP §4; WP-P03-04).

- WAL journal, synchronous=FULL, foreign keys on; every write is one `BEGIN IMMEDIATE` transaction, so state,
  durable events and the receipt commit together or not at all (also across a process crash).
- Single writer: one connection per store, serialized by a lock, and a single *owner process* per database,
  enforced by an exclusive OS lock on `<db>.lock` held for the store's lifetime (blueprint §4.1 single-instance).
- Append-only history in the database itself: triggers refuse UPDATE/DELETE on events, receipts and approvals,
  and any change of a run's contract hash.
- Schema is derived from specs/v060/persistence.sql (project, run, stream_head, event_journal, command_receipt),
  extended only with what the StorePort needs: full event envelope columns for replay, receipt metadata, approved
  frozen contracts, approvals and a meta table. A newer on-disk schema version is refused (no silent downgrade).
"""
import json
import msvcrt
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from mtac.domain.chain import GENESIS, ChainRow, link
from mtac.domain.common import canonical_hash, check_id
from mtac.domain.audit import AuditEntry, AuditRow, Surface, audit_hash
from mtac.domain.architecture import (Adr, Design, adr_canonical, adr_from_canonical, design_canonical,
                                      design_from_canonical)
from mtac.domain.baseline import BaselineReopen, RequirementBaseline, entry_canonical, entry_from_canonical
from mtac.domain.business import BusinessAnalysis, brd_canonical, brd_from_canonical
from mtac.domain.contract import RunContract, contract_from_canonical
from mtac.domain.intent import IntentModel, model_canonical, model_from_canonical
from mtac.domain.interview import (Answer, Question, answer_canonical, answer_from_canonical, question_canonical,
                                   question_from_canonical)
from mtac.domain.manifest import Manifest
from mtac.domain.plan import Plan, plan_canonical, plan_from_canonical
from mtac.domain.project import ProjectState
from mtac.domain.acceptance import AcceptanceDesign, acceptance_canonical, acceptance_from_canonical
from mtac.domain.product import ProductDefinition, prd_canonical, prd_from_canonical
from mtac.domain.requirement import Approval, Requirement, RequirementState
from mtac.domain.run import RunRecord, RunState
from mtac.ports.messages import ContractError, Event, ResultStatus, thaw_json
from mtac.ports.store import ApprovalRecord, Receipt, ReceiptKey, check_baseline_refs

SCHEMA_VERSION = 17
_HEX = "CHECK(length({0})=64 AND {0} NOT GLOB '*[^0-9a-f]*')"
SCHEMA = """
CREATE TABLE store_meta (key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL) STRICT;
CREATE TABLE project (
  id TEXT PRIMARY KEY NOT NULL,
  revision INTEGER NOT NULL DEFAULT 0 CHECK(revision>=0),
  state TEXT NOT NULL CHECK(state IN ('DISCOVERY','DESIGN','APPROVED','DEVELOPMENT','RELEASED'))
) STRICT;
CREATE TABLE approved_contract (
  contract_hash TEXT PRIMARY KEY NOT NULL {hex_contract},
  project_id TEXT NOT NULL REFERENCES project(id)
) STRICT;
CREATE TABLE run (
  project_id TEXT NOT NULL REFERENCES project(id), id TEXT NOT NULL,
  contract_hash TEXT NOT NULL {hex_contract},
  revision INTEGER NOT NULL CHECK(revision>=1),
  state TEXT NOT NULL CHECK(state IN ('INITIALIZING','RUNNING','PAUSED','RECOVERING','COMPLETED','STOPPED')),
  created_at TEXT NOT NULL,
  PRIMARY KEY(project_id,id)
) STRICT;
CREATE TABLE stream_head (
  project_id TEXT NOT NULL REFERENCES project(id), stream_id TEXT NOT NULL, epoch TEXT NOT NULL,
  last_seq INTEGER NOT NULL DEFAULT 0 CHECK(last_seq>=0), PRIMARY KEY(project_id,stream_id,epoch)
) STRICT;
CREATE TABLE event_journal (
  project_id TEXT NOT NULL, stream_id TEXT NOT NULL, epoch TEXT NOT NULL, seq INTEGER NOT NULL CHECK(seq>0),
  event_id TEXT NOT NULL UNIQUE, topic TEXT NOT NULL, payload_json TEXT NOT NULL CHECK(json_valid(payload_json)),
  schema_version INTEGER NOT NULL, source TEXT NOT NULL, correlation_id TEXT NOT NULL, causation_id TEXT,
  occurred_at TEXT NOT NULL, run_id TEXT, task_id TEXT, attempt_id TEXT,
  PRIMARY KEY(project_id,stream_id,epoch,seq),
  FOREIGN KEY(project_id,stream_id,epoch) REFERENCES stream_head(project_id,stream_id,epoch)
) STRICT;
CREATE TABLE command_receipt (
  project_id TEXT NOT NULL REFERENCES project(id), principal_id TEXT NOT NULL, scope_key TEXT NOT NULL,
  idem_key TEXT NOT NULL, digest TEXT NOT NULL {hex_digest},
  result_json TEXT NOT NULL CHECK(json_valid(result_json)),
  receipt_id TEXT NOT NULL UNIQUE, status TEXT NOT NULL CHECK(status IN ('ACCEPTED','SUCCEEDED')),
  created_at TEXT NOT NULL,
  PRIMARY KEY(project_id,principal_id,scope_key,idem_key)
) STRICT;
CREATE TABLE run_approval (
  approval_id TEXT PRIMARY KEY NOT NULL, project_id TEXT NOT NULL, run_id TEXT NOT NULL,
  contract_hash TEXT NOT NULL {hex_contract}, candidate_sha TEXT NOT NULL CHECK(length(candidate_sha)=40),
  policy_hash TEXT NOT NULL {hex_policy}, expires_at TEXT NOT NULL, approver TEXT NOT NULL,
  granted_at TEXT NOT NULL,
  FOREIGN KEY(project_id,run_id) REFERENCES run(project_id,id)
) STRICT;
CREATE TRIGGER event_journal_append_only_u BEFORE UPDATE ON event_journal
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER event_journal_append_only_d BEFORE DELETE ON event_journal
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER command_receipt_write_once_u BEFORE UPDATE ON command_receipt
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER command_receipt_write_once_d BEFORE DELETE ON command_receipt
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER run_approval_append_only_u BEFORE UPDATE ON run_approval
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER run_approval_append_only_d BEFORE DELETE ON run_approval
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER run_contract_immutable BEFORE UPDATE OF contract_hash, project_id, id ON run
  BEGIN SELECT RAISE(ABORT,'run_identity_immutable'); END;
""".format(hex_contract=_HEX.format('contract_hash'), hex_digest=_HEX.format('digest'),
           hex_policy=_HEX.format('policy_hash'))
# v2 (WP-P03-05): the approved frozen contract body, and the active approved manifests (SEC-07)
SCHEMA_V2 = """
ALTER TABLE approved_contract ADD COLUMN contract_json TEXT CHECK(contract_json IS NULL OR json_valid(contract_json));
CREATE TABLE approved_manifest (
  project_id TEXT NOT NULL REFERENCES project(id),
  kind TEXT NOT NULL CHECK(kind IN ('POLICY','ACCEPTANCE','SSOT')),
  manifest_hash TEXT NOT NULL {hex_manifest},
  entries_json TEXT NOT NULL CHECK(json_valid(entries_json)),
  PRIMARY KEY(project_id,kind)
) STRICT;
""".format(hex_manifest=_HEX.format('manifest_hash'))
# v3 (WP-P04-02): research provenance (blueprint §5, §7 research_questions/sources/findings, knowledge_records/
# versions). Every row carries its project; content blobs are keyed by (project, SHA-256) so no blob is shared
# across projects. Questions, sources, blobs and findings are write-once; knowledge is an append-only list of
# versions (one row per revision, the latest row is the current state). FTS5 with the trigram tokenizer (works for
# Thai, which has no spaces) indexes source text, finding claims and knowledge statements; it is a derived index,
# the tables above are the record.
SCHEMA_V3 = """
CREATE TABLE research_question (
  project_id TEXT NOT NULL REFERENCES project(id), id TEXT NOT NULL,
  gap TEXT NOT NULL, question TEXT NOT NULL, budget_json TEXT NOT NULL CHECK(json_valid(budget_json)),
  requirement_ids_json TEXT NOT NULL CHECK(json_valid(requirement_ids_json)), created_at TEXT NOT NULL,
  PRIMARY KEY(project_id,id)
) STRICT;
CREATE TABLE research_blob (
  project_id TEXT NOT NULL REFERENCES project(id), sha256 TEXT NOT NULL {hex_blob},
  length INTEGER NOT NULL CHECK(length>0), data BLOB NOT NULL CHECK(length(data)=length),
  PRIMARY KEY(project_id,sha256)
) STRICT;
CREATE TABLE research_source (
  project_id TEXT NOT NULL, id TEXT NOT NULL, question_id TEXT NOT NULL,
  origin TEXT NOT NULL CHECK(origin IN ('FETCHED','IMPORTED','AI_PROPOSED')),
  locator TEXT NOT NULL, final_locator TEXT NOT NULL, retrieved_at TEXT NOT NULL,
  content_sha256 TEXT NOT NULL, content_length INTEGER NOT NULL,
  source_class TEXT NOT NULL CHECK(source_class IN ('A','B','C','D','E','F')),
  license TEXT NOT NULL, version TEXT, declared_ref TEXT,
  CHECK(origin<>'AI_PROPOSED' OR source_class='F'),
  PRIMARY KEY(project_id,id),
  FOREIGN KEY(project_id,question_id) REFERENCES research_question(project_id,id),
  FOREIGN KEY(project_id,content_sha256) REFERENCES research_blob(project_id,sha256)
) STRICT;
CREATE TABLE research_finding (
  project_id TEXT NOT NULL, id TEXT NOT NULL, question_id TEXT NOT NULL,
  claim TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('FACT','INFERENCE')),
  spans_json TEXT NOT NULL CHECK(json_valid(spans_json)), based_on_json TEXT NOT NULL CHECK(json_valid(based_on_json)),
  limits TEXT, applicability TEXT, support_class TEXT CHECK(support_class IS NULL OR support_class IN
    ('A','B','C','D','E','F')),
  PRIMARY KEY(project_id,id),
  FOREIGN KEY(project_id,question_id) REFERENCES research_question(project_id,id)
) STRICT;
CREATE TABLE knowledge_version (
  project_id TEXT NOT NULL REFERENCES project(id), record_id TEXT NOT NULL,
  revision INTEGER NOT NULL CHECK(revision>=0), version INTEGER NOT NULL CHECK(version>=1),
  scope TEXT NOT NULL CHECK(scope IN ('ORGANIZATION','OWNER_PREFERENCES','PROJECT_SSOT','EXECUTION','RESEARCH',
                                       'LESSONS')),
  state TEXT NOT NULL CHECK(state IN ('DISCOVERED','REVIEWED','VERIFIED','APPROVED','DEPRECATED')),
  statement TEXT NOT NULL, finding_ids_json TEXT NOT NULL CHECK(json_valid(finding_ids_json)),
  applies_to_json TEXT NOT NULL CHECK(json_valid(applies_to_json)), valid_until TEXT NOT NULL,
  review_ref TEXT, evidence_ref TEXT, approval_json TEXT CHECK(approval_json IS NULL OR json_valid(approval_json)),
  content_hash TEXT NOT NULL {hex_content}, actor_id TEXT NOT NULL, recorded_at TEXT NOT NULL,
  CHECK(state<>'APPROVED' OR approval_json IS NOT NULL),
  CHECK(state NOT IN ('VERIFIED','APPROVED') OR evidence_ref IS NOT NULL),
  PRIMARY KEY(project_id,record_id,revision)
) STRICT;
CREATE VIRTUAL TABLE research_fts USING fts5(body, project_id UNINDEXED, kind UNINDEXED, ref_id UNINDEXED,
  revision UNINDEXED, tokenize='trigram');
CREATE TRIGGER research_question_write_once_u BEFORE UPDATE ON research_question
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_question_write_once_d BEFORE DELETE ON research_question
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_blob_write_once_u BEFORE UPDATE ON research_blob
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_blob_write_once_d BEFORE DELETE ON research_blob
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_source_write_once_u BEFORE UPDATE ON research_source
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_source_write_once_d BEFORE DELETE ON research_source
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_finding_write_once_u BEFORE UPDATE ON research_finding
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_finding_write_once_d BEFORE DELETE ON research_finding
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER knowledge_version_append_only_u BEFORE UPDATE ON knowledge_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER knowledge_version_append_only_d BEFORE DELETE ON knowledge_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
""".format(hex_blob=_HEX.format('sha256'), hex_content=_HEX.format('content_hash'))
# v4 (WP-P04-03): injection and exfiltration records (SEC-05; RSH-02; ADV-06, ADV-07). Heuristic flags are stored
# with their source, by byte span and the hash of the flagged bytes. Denied outbound text or research actions are
# stored by the SHA-256 of the denied text, never the text. Both are write-once.
SCHEMA_V4 = """
CREATE TABLE research_flag (
  project_id TEXT NOT NULL, source_id TEXT NOT NULL, seq INTEGER NOT NULL CHECK(seq>=1),
  kind TEXT NOT NULL CHECK(kind IN ('INSTRUCTION_OVERRIDE','ROLE_MARKER','EXFILTRATION_REQUEST','TOOL_REQUEST',
                                    'HIDDEN_TEXT')),
  start INTEGER NOT NULL CHECK(start>=0), end_ INTEGER NOT NULL CHECK(end_>start), sha256 TEXT NOT NULL {hex_flag},
  detector TEXT NOT NULL,
  PRIMARY KEY(project_id,source_id,seq),
  FOREIGN KEY(project_id,source_id) REFERENCES research_source(project_id,id)
) STRICT;
CREATE TABLE research_denial (
  project_id TEXT NOT NULL REFERENCES project(id), id TEXT NOT NULL, question_id TEXT NOT NULL,
  channel TEXT NOT NULL CHECK(channel IN ('QUERY','URL','PROVIDER_REQUEST','RESEARCH_ACTION')),
  reason TEXT NOT NULL, subject TEXT NOT NULL, text_sha256 TEXT NOT NULL {hex_denied}, at TEXT NOT NULL,
  PRIMARY KEY(project_id,id),
  FOREIGN KEY(project_id,question_id) REFERENCES research_question(project_id,id)
) STRICT;
CREATE TRIGGER research_flag_write_once_u BEFORE UPDATE ON research_flag
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_flag_write_once_d BEFORE DELETE ON research_flag
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_denial_write_once_u BEFORE UPDATE ON research_denial
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_denial_write_once_d BEFORE DELETE ON research_denial
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
""".format(hex_flag=_HEX.format('sha256'), hex_denied=_HEX.format('text_sha256'))
# v5 (WP-P04-05): scoped memory (blueprint §5 six scopes; §8 retention and deletion; MEM-01, SEC-14). A record is
# immutable except for its hold; deleting it removes the row and its index entry and leaves a write-once tombstone
# (hash, scope, reason, actor), never the text. ORGANIZATION is the only scope without a project. Database CHECKs
# back the domain rules: consent for preferences, approval for organization and project SSOT, a run for EXECUTION
# and nothing else, agents only in EXECUTION. Secure delete is on for the connection and for the FTS index.
SCHEMA_V5 = """
CREATE TABLE memory_record (
  id TEXT PRIMARY KEY, project_id TEXT REFERENCES project(id),
  scope TEXT NOT NULL CHECK(scope IN ('ORGANIZATION','OWNER_PREFERENCES','PROJECT_SSOT','EXECUTION','RESEARCH',
                                      'LESSONS')),
  text TEXT NOT NULL, data_class TEXT NOT NULL CHECK(data_class IN ('PUBLIC','INTERNAL','CONFIDENTIAL','RESTRICTED')),
  author_kind TEXT NOT NULL CHECK(author_kind IN ('OWNER','AGENT','SYSTEM')), author_id TEXT NOT NULL,
  created_at TEXT NOT NULL, expires_at TEXT, run_id TEXT, consent_ref TEXT, approval_ref TEXT, source_ref TEXT,
  content_hash TEXT NOT NULL {hex_memory}, hold_ref TEXT,
  CHECK((scope='ORGANIZATION')=(project_id IS NULL)),
  CHECK((scope='EXECUTION')=(run_id IS NOT NULL)),
  CHECK(scope<>'OWNER_PREFERENCES' OR consent_ref IS NOT NULL),
  CHECK(scope NOT IN ('ORGANIZATION','PROJECT_SSOT') OR approval_ref IS NOT NULL),
  CHECK(author_kind<>'AGENT' OR (scope='EXECUTION' AND data_class IN ('PUBLIC','INTERNAL')))
) STRICT;
CREATE INDEX memory_record_project ON memory_record(project_id, scope);
CREATE TABLE memory_deletion (
  record_id TEXT PRIMARY KEY, project_id TEXT, scope TEXT NOT NULL, content_hash TEXT NOT NULL {hex_deleted},
  reason TEXT NOT NULL CHECK(reason IN ('OWNER_REQUEST','RETENTION_EXPIRED')), actor_id TEXT NOT NULL,
  deleted_at TEXT NOT NULL
) STRICT;
CREATE VIRTUAL TABLE memory_fts USING fts5(body, record_id UNINDEXED, tokenize='trigram');
INSERT INTO memory_fts(memory_fts, rank) VALUES('secure-delete', 1);
CREATE TRIGGER memory_record_immutable BEFORE UPDATE ON memory_record
  WHEN NEW.id IS NOT OLD.id OR NEW.project_id IS NOT OLD.project_id OR NEW.scope IS NOT OLD.scope OR
       NEW.text IS NOT OLD.text OR NEW.data_class IS NOT OLD.data_class OR NEW.author_kind IS NOT OLD.author_kind OR
       NEW.author_id IS NOT OLD.author_id OR NEW.created_at IS NOT OLD.created_at OR
       NEW.expires_at IS NOT OLD.expires_at OR NEW.run_id IS NOT OLD.run_id OR NEW.consent_ref IS NOT OLD.consent_ref OR
       NEW.approval_ref IS NOT OLD.approval_ref OR NEW.source_ref IS NOT OLD.source_ref OR
       NEW.content_hash IS NOT OLD.content_hash
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER memory_deletion_write_once_u BEFORE UPDATE ON memory_deletion
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER memory_deletion_write_once_d BEFORE DELETE ON memory_deletion
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
""".format(hex_memory=_HEX.format('content_hash'), hex_deleted=_HEX.format('content_hash'))
# v6 (WP-P04-04): fetch provenance of a fetched source (requested and final URL, redirect chain, status, header
# subset, transport mode), stored with the source in one transaction and write-once. A row must belong to a FETCHED
# source of the same project, and its URLs, hash and length must equal the source's.
SCHEMA_V6 = """
CREATE TABLE research_fetch (
  project_id TEXT NOT NULL, source_id TEXT NOT NULL, mode TEXT NOT NULL CHECK(mode IN ('REPLAY','LIVE')),
  requested_url TEXT NOT NULL, final_url TEXT NOT NULL, redirects TEXT NOT NULL, status INTEGER NOT NULL
  CHECK(status=200), headers TEXT NOT NULL, content_sha256 TEXT NOT NULL {hex_fetch},
  content_length INTEGER NOT NULL CHECK(content_length>0), retrieved_at TEXT NOT NULL,
  PRIMARY KEY(project_id,source_id),
  FOREIGN KEY(project_id,source_id) REFERENCES research_source(project_id,id)
) STRICT;
CREATE TRIGGER research_fetch_matches_source BEFORE INSERT ON research_fetch
  WHEN NOT EXISTS (SELECT 1 FROM research_source s WHERE s.project_id=NEW.project_id AND s.id=NEW.source_id
                   AND s.origin='FETCHED' AND s.locator=NEW.requested_url AND s.final_locator=NEW.final_url
                   AND s.content_sha256=NEW.content_sha256 AND s.content_length=NEW.content_length)
  BEGIN SELECT RAISE(ABORT,'provenance_mismatch'); END;
CREATE TRIGGER research_fetch_write_once_u BEFORE UPDATE ON research_fetch
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_fetch_write_once_d BEFORE DELETE ON research_fetch
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
""".format(hex_fetch=_HEX.format('content_sha256'))
# v7 (WP-P04-06): lesson candidates, their state events and promotions (INT-11, MEM-02, SEC-15). All write-once.
# A promotion needs a candidate with the same content hash that was never quarantined, rejected or promoted, and
# its evidence matches its actor (owner approval by the owner only). A LESSONS memory record can be inserted only
# for a promotion of the same project whose candidate has exactly its text, data class and `lesson:<id>` source
# reference, and whose actor wrote it.
SCHEMA_V7 = """
CREATE TABLE lesson_candidate (
  project_id TEXT NOT NULL REFERENCES project(id), id TEXT NOT NULL, text TEXT NOT NULL,
  data_class TEXT NOT NULL CHECK(data_class IN ('PUBLIC','INTERNAL','CONFIDENTIAL')),
  origin_kind TEXT NOT NULL CHECK(origin_kind IN ('OWNER','AGENT','SYSTEM')), origin_id TEXT NOT NULL,
  origin_ref TEXT NOT NULL, proposed_at TEXT NOT NULL, content_hash TEXT NOT NULL {hex_candidate},
  CHECK(origin_kind<>'AGENT' OR data_class IN ('PUBLIC','INTERNAL')),
  PRIMARY KEY(project_id,id)
) STRICT;
CREATE TABLE lesson_event (
  project_id TEXT NOT NULL, candidate_id TEXT NOT NULL, seq INTEGER NOT NULL CHECK(seq>=1),
  state TEXT NOT NULL CHECK(state IN ('PROPOSED','PROMOTED','QUARANTINED','REJECTED')),
  actor_kind TEXT NOT NULL CHECK(actor_kind IN ('OWNER','AGENT','SYSTEM')), actor_id TEXT NOT NULL,
  at TEXT NOT NULL, reason TEXT, evidence_kind TEXT, evidence_ref TEXT,
  CHECK(state NOT IN ('PROMOTED','REJECTED') OR actor_kind IN ('OWNER','SYSTEM')),
  CHECK(state<>'REJECTED' OR actor_kind='OWNER'),
  CHECK((state='PROMOTED')=(evidence_kind IS NOT NULL)),
  CHECK(state NOT IN ('QUARANTINED','REJECTED') OR reason IS NOT NULL),
  PRIMARY KEY(project_id,candidate_id,seq),
  FOREIGN KEY(project_id,candidate_id) REFERENCES lesson_candidate(project_id,id)
) STRICT;
CREATE TABLE lesson_promotion (
  project_id TEXT NOT NULL, candidate_id TEXT NOT NULL, memory_record_id TEXT NOT NULL UNIQUE,
  candidate_hash TEXT NOT NULL {hex_promotion},
  evidence_kind TEXT NOT NULL CHECK(evidence_kind IN ('FINDING','KNOWLEDGE','VERIFICATION','OWNER_APPROVAL')),
  evidence_ref TEXT NOT NULL, actor_kind TEXT NOT NULL CHECK(actor_kind IN ('OWNER','SYSTEM')),
  actor_id TEXT NOT NULL, promoted_at TEXT NOT NULL,
  CHECK(evidence_kind<>'OWNER_APPROVAL' OR actor_kind='OWNER'),
  CHECK(evidence_kind<>'VERIFICATION' OR evidence_ref LIKE 'verification:%'),
  PRIMARY KEY(project_id,candidate_id),
  FOREIGN KEY(project_id,candidate_id) REFERENCES lesson_candidate(project_id,id)
) STRICT;
CREATE TRIGGER lesson_promotion_requires_clean_candidate BEFORE INSERT ON lesson_promotion
  WHEN NOT EXISTS (SELECT 1 FROM lesson_candidate c WHERE c.project_id=NEW.project_id AND c.id=NEW.candidate_id
                   AND c.content_hash=NEW.candidate_hash)
    OR EXISTS (SELECT 1 FROM lesson_event e WHERE e.project_id=NEW.project_id AND e.candidate_id=NEW.candidate_id
               AND e.state IN ('QUARANTINED','REJECTED','PROMOTED'))
  BEGIN SELECT RAISE(ABORT,'promotion_refused'); END;
CREATE TRIGGER memory_lesson_requires_promotion BEFORE INSERT ON memory_record
  WHEN NEW.scope='LESSONS' AND NOT EXISTS (
    SELECT 1 FROM lesson_promotion p JOIN lesson_candidate c ON c.project_id=p.project_id AND c.id=p.candidate_id
    WHERE p.memory_record_id=NEW.id AND p.project_id=NEW.project_id AND c.text=NEW.text
      AND c.data_class=NEW.data_class AND NEW.source_ref='lesson:'||c.id AND NEW.author_kind=p.actor_kind
      AND NEW.author_id=p.actor_id)
  BEGIN SELECT RAISE(ABORT,'lesson_requires_promotion'); END;
CREATE TRIGGER lesson_candidate_write_once_u BEFORE UPDATE ON lesson_candidate
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER lesson_candidate_write_once_d BEFORE DELETE ON lesson_candidate
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER lesson_event_write_once_u BEFORE UPDATE ON lesson_event
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER lesson_event_write_once_d BEFORE DELETE ON lesson_event
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER lesson_promotion_write_once_u BEFORE UPDATE ON lesson_promotion
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER lesson_promotion_write_once_d BEFORE DELETE ON lesson_promotion
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
""".format(hex_candidate=_HEX.format('content_hash'), hex_promotion=_HEX.format('candidate_hash'))
# v8 (WP-P04-07): the research workflow. Each question has a write-once list of steps (OPENED first, numbered without
# gaps), knowledge records are linked to the question they were proposed from, and each question has at most one
# outcome. After the outcome no step is taken. A KNOWLEDGE outcome needs a record linked to the same question whose
# current state is APPROVED; ADR input names findings; only the owner or the trusted core takes steps.
SCHEMA_V8 = """
CREATE TABLE research_step (
  project_id TEXT NOT NULL, question_id TEXT NOT NULL, seq INTEGER NOT NULL CHECK(seq>=1),
  kind TEXT NOT NULL CHECK(kind IN ('OPENED','SOURCE','DENIED','FINDING','KNOWLEDGE')),
  ref TEXT NOT NULL, actor_kind TEXT NOT NULL CHECK(actor_kind IN ('OWNER','SYSTEM')), actor_id TEXT NOT NULL,
  at TEXT NOT NULL,
  CHECK((seq=1)=(kind='OPENED')),
  PRIMARY KEY(project_id,question_id,seq),
  FOREIGN KEY(project_id,question_id) REFERENCES research_question(project_id,id)
) STRICT;
CREATE TABLE research_knowledge_link (
  project_id TEXT NOT NULL, record_id TEXT NOT NULL, question_id TEXT NOT NULL,
  PRIMARY KEY(project_id,record_id),
  FOREIGN KEY(project_id,question_id) REFERENCES research_question(project_id,id)
) STRICT;
CREATE TABLE research_outcome (
  project_id TEXT NOT NULL, question_id TEXT NOT NULL,
  kind TEXT NOT NULL CHECK(kind IN ('KNOWLEDGE','ADR_INPUT','BLOCKER')), record_id TEXT,
  finding_ids_json TEXT NOT NULL CHECK(json_valid(finding_ids_json)), summary TEXT NOT NULL,
  actor_kind TEXT NOT NULL CHECK(actor_kind IN ('OWNER','SYSTEM')), actor_id TEXT NOT NULL, closed_at TEXT NOT NULL,
  CHECK((kind='KNOWLEDGE')=(record_id IS NOT NULL)),
  CHECK(kind<>'ADR_INPUT' OR json_array_length(finding_ids_json)>0),
  PRIMARY KEY(project_id,question_id),
  FOREIGN KEY(project_id,question_id) REFERENCES research_question(project_id,id)
) STRICT;
CREATE TRIGGER research_step_in_order BEFORE INSERT ON research_step
  WHEN NEW.seq <> (SELECT count(*) FROM research_step s WHERE s.project_id=NEW.project_id
                   AND s.question_id=NEW.question_id) + 1
  BEGIN SELECT RAISE(ABORT,'step_out_of_order'); END;
CREATE TRIGGER research_step_after_close BEFORE INSERT ON research_step
  WHEN EXISTS (SELECT 1 FROM research_outcome o WHERE o.project_id=NEW.project_id AND o.question_id=NEW.question_id)
  BEGIN SELECT RAISE(ABORT,'question_closed'); END;
CREATE TRIGGER research_link_requires_record BEFORE INSERT ON research_knowledge_link
  WHEN NOT EXISTS (SELECT 1 FROM knowledge_version v WHERE v.project_id=NEW.project_id
                   AND v.record_id=NEW.record_id AND v.revision=0)
  BEGIN SELECT RAISE(ABORT,'link_requires_record'); END;
CREATE TRIGGER research_outcome_knowledge_approved BEFORE INSERT ON research_outcome
  WHEN NEW.kind='KNOWLEDGE' AND (
    NOT EXISTS (SELECT 1 FROM research_knowledge_link l WHERE l.project_id=NEW.project_id
                AND l.record_id=NEW.record_id AND l.question_id=NEW.question_id)
    OR COALESCE((SELECT v.state FROM knowledge_version v WHERE v.project_id=NEW.project_id
                 AND v.record_id=NEW.record_id ORDER BY v.revision DESC LIMIT 1), '')<>'APPROVED')
  BEGIN SELECT RAISE(ABORT,'outcome_refused'); END;
CREATE TRIGGER research_step_write_once_u BEFORE UPDATE ON research_step
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_step_write_once_d BEFORE DELETE ON research_step
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_knowledge_link_write_once_u BEFORE UPDATE ON research_knowledge_link
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_knowledge_link_write_once_d BEFORE DELETE ON research_knowledge_link
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_outcome_write_once_u BEFORE UPDATE ON research_outcome
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER research_outcome_write_once_d BEFORE DELETE ON research_outcome
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
"""
# v9 (WP-P05-00, TRACE-01): the trusted record of requirement versions. One row per revision, append-only; the
# latest revision of each requirement is its current state. The run-start preflight re-checks a frozen contract's
# requirements against these rows (check_baseline), so a requirement that changed, disappeared or lost its approval
# after the freeze stops the run. An approval exists only on an APPROVED row, and is bound to that row's version
# and content hash.
SCHEMA_V9 = """
CREATE TABLE requirement_version (
  project_id TEXT NOT NULL REFERENCES project(id), id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0),
  version INTEGER NOT NULL CHECK(version>=1),
  state TEXT NOT NULL CHECK(state IN ('CAPTURED','INFERRED','ASSUMED','RESEARCH_REQUIRED','DECISION_REQUIRED',
                                      'CONFLICTED','CONFIRMED','APPROVED','DEFERRED','REJECTED','SUPERSEDED')),
  statement TEXT NOT NULL, intent_ids_json TEXT NOT NULL CHECK(json_valid(intent_ids_json)),
  confirmation_ref TEXT, approval_json TEXT CHECK(approval_json IS NULL OR json_valid(approval_json)),
  conflict_ids_json TEXT NOT NULL CHECK(json_valid(conflict_ids_json)), content_hash TEXT NOT NULL {hex_content},
  CHECK((state='APPROVED')=(approval_json IS NOT NULL)),
  PRIMARY KEY(project_id,id,revision)
) STRICT;
CREATE TRIGGER requirement_version_in_order BEFORE INSERT ON requirement_version
  WHEN NEW.revision <= COALESCE((SELECT max(v.revision) FROM requirement_version v
                                 WHERE v.project_id=NEW.project_id AND v.id=NEW.id), -1)
  BEGIN SELECT RAISE(ABORT,'requirement_out_of_order'); END;
CREATE TRIGGER requirement_version_write_once_u BEFORE UPDATE ON requirement_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER requirement_version_write_once_d BEFORE DELETE ON requirement_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
""".format(hex_content=_HEX.format('content_hash'))
# v10 (WP-P05-01, INT-06 BA-01): business analysis (BRD) versions, one row per revision, append-only; the latest
# revision is the current state. The body is the canonical record; on read it is rebuilt and its content hash compared
# with the stored one. An approval exists only on an APPROVED row and binds that row's version and content hash.
SCHEMA_V10 = """
CREATE TABLE brd_version (
  project_id TEXT NOT NULL REFERENCES project(id), id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0),
  version INTEGER NOT NULL CHECK(version>=1), state TEXT NOT NULL CHECK(state IN ('DRAFT','APPROVED')),
  intent_hash TEXT NOT NULL {hex_intent}, content_hash TEXT NOT NULL {hex_content},
  body_json TEXT NOT NULL CHECK(json_valid(body_json)),
  CHECK((state='APPROVED')=(json_extract(body_json,'$.approval') IS NOT NULL)),
  PRIMARY KEY(project_id,id,revision)
) STRICT;
CREATE TRIGGER brd_version_in_order BEFORE INSERT ON brd_version
  WHEN NEW.revision <= COALESCE((SELECT max(v.revision) FROM brd_version v
                                 WHERE v.project_id=NEW.project_id AND v.id=NEW.id), -1)
  BEGIN SELECT RAISE(ABORT,'brd_out_of_order'); END;
CREATE TRIGGER brd_version_write_once_u BEFORE UPDATE ON brd_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER brd_version_write_once_d BEFORE DELETE ON brd_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
""".format(hex_intent=_HEX.format('intent_hash'), hex_content=_HEX.format('content_hash'))
# v11 (WP-P05-02, INT-06/INT-07, TRACE-01): the design chain behind HG-02.
# - intent_snapshot: the full intent model (brief sources and items), content-addressed and write-once; on read the
#   model is rebuilt and its hash compared with the key.
# - prd_version: product definition versions, like brd_version.
# - requirement_baseline: the ordered, append-only history of HG-02 freezes and HG-08 reopens. A freeze names an
#   intent snapshot that must exist; seq increases by one per project.
SCHEMA_V11 = """
CREATE TABLE intent_snapshot (
  project_id TEXT NOT NULL REFERENCES project(id), content_hash TEXT NOT NULL {hex_content},
  body_json TEXT NOT NULL CHECK(json_valid(body_json)),
  PRIMARY KEY(project_id,content_hash)
) STRICT;
CREATE TRIGGER intent_snapshot_write_once_u BEFORE UPDATE ON intent_snapshot
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER intent_snapshot_write_once_d BEFORE DELETE ON intent_snapshot
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TABLE prd_version (
  project_id TEXT NOT NULL REFERENCES project(id), id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0),
  version INTEGER NOT NULL CHECK(version>=1), state TEXT NOT NULL CHECK(state IN ('DRAFT','APPROVED')),
  content_hash TEXT NOT NULL {hex_content}, body_json TEXT NOT NULL CHECK(json_valid(body_json)),
  CHECK((state='APPROVED')=(json_extract(body_json,'$.approval') IS NOT NULL)),
  PRIMARY KEY(project_id,id,revision)
) STRICT;
CREATE TRIGGER prd_version_in_order BEFORE INSERT ON prd_version
  WHEN NEW.revision <= COALESCE((SELECT max(v.revision) FROM prd_version v
                                 WHERE v.project_id=NEW.project_id AND v.id=NEW.id), -1)
  BEGIN SELECT RAISE(ABORT,'prd_out_of_order'); END;
CREATE TRIGGER prd_version_write_once_u BEFORE UPDATE ON prd_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER prd_version_write_once_d BEFORE DELETE ON prd_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TABLE requirement_baseline (
  project_id TEXT NOT NULL REFERENCES project(id), seq INTEGER NOT NULL CHECK(seq>=1),
  kind TEXT NOT NULL CHECK(kind IN ('FREEZE','REOPEN')), intent_hash TEXT,
  content_hash TEXT NOT NULL {hex_content}, body_json TEXT NOT NULL CHECK(json_valid(body_json)),
  CHECK((kind='FREEZE')=(intent_hash IS NOT NULL)),
  CHECK(json_extract(body_json,'$.kind')=kind AND json_extract(body_json,'$.seq')=seq),
  PRIMARY KEY(project_id,seq),
  FOREIGN KEY(project_id,intent_hash) REFERENCES intent_snapshot(project_id,content_hash)
) STRICT;
CREATE TRIGGER requirement_baseline_in_order BEFORE INSERT ON requirement_baseline
  WHEN NEW.seq <> COALESCE((SELECT max(b.seq) FROM requirement_baseline b WHERE b.project_id=NEW.project_id), 0) + 1
  BEGIN SELECT RAISE(ABORT,'baseline_out_of_order'); END;
CREATE TRIGGER requirement_baseline_write_once_u BEFORE UPDATE ON requirement_baseline
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER requirement_baseline_write_once_d BEFORE DELETE ON requirement_baseline
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
""".format(hex_content=_HEX.format('content_hash'))
# v12 (WP-P05-03, INT-07, HG-03): ADR versions and design versions, one row per revision, append-only; the latest
# revision is the current state. An owner decision exists only on a decided ADR row (not PROPOSED) and an approval
# only on an APPROVED design row. Bodies are canonical records, rebuilt and hash-checked on read.
SCHEMA_V12 = """
CREATE TABLE adr_version (
  project_id TEXT NOT NULL REFERENCES project(id), id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0),
  version INTEGER NOT NULL CHECK(version>=1),
  status TEXT NOT NULL CHECK(status IN ('PROPOSED','ACCEPTED','REJECTED','SUPERSEDED')),
  content_hash TEXT NOT NULL {hex_content}, body_json TEXT NOT NULL CHECK(json_valid(body_json)),
  CHECK((status='PROPOSED')=(json_extract(body_json,'$.approval') IS NULL)),
  PRIMARY KEY(project_id,id,revision)
) STRICT;
CREATE TRIGGER adr_version_in_order BEFORE INSERT ON adr_version
  WHEN NEW.revision <= COALESCE((SELECT max(v.revision) FROM adr_version v
                                 WHERE v.project_id=NEW.project_id AND v.id=NEW.id), -1)
  BEGIN SELECT RAISE(ABORT,'adr_out_of_order'); END;
CREATE TRIGGER adr_version_write_once_u BEFORE UPDATE ON adr_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER adr_version_write_once_d BEFORE DELETE ON adr_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TABLE design_version (
  project_id TEXT NOT NULL REFERENCES project(id), id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0),
  version INTEGER NOT NULL CHECK(version>=1), state TEXT NOT NULL CHECK(state IN ('DRAFT','APPROVED')),
  content_hash TEXT NOT NULL {hex_content}, body_json TEXT NOT NULL CHECK(json_valid(body_json)),
  CHECK((state='APPROVED')=(json_extract(body_json,'$.approval') IS NOT NULL)),
  PRIMARY KEY(project_id,id,revision)
) STRICT;
CREATE TRIGGER design_version_in_order BEFORE INSERT ON design_version
  WHEN NEW.revision <= COALESCE((SELECT max(v.revision) FROM design_version v
                                 WHERE v.project_id=NEW.project_id AND v.id=NEW.id), -1)
  BEGIN SELECT RAISE(ABORT,'design_out_of_order'); END;
CREATE TRIGGER design_version_write_once_u BEFORE UPDATE ON design_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER design_version_write_once_d BEFORE DELETE ON design_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
""".format(hex_content=_HEX.format('content_hash'))
# v13 (WP-P05-04, MAC-005 PLAN-01): plan (WBS, task DAG, backlog) versions, one row per revision, append-only; the
# latest revision is the current state. An approval exists only on an APPROVED row. Bodies are canonical records,
# rebuilt and hash-checked on read.
SCHEMA_V13 = """
CREATE TABLE plan_version (
  project_id TEXT NOT NULL REFERENCES project(id), id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0),
  version INTEGER NOT NULL CHECK(version>=1), state TEXT NOT NULL CHECK(state IN ('DRAFT','APPROVED')),
  content_hash TEXT NOT NULL {hex_content}, body_json TEXT NOT NULL CHECK(json_valid(body_json)),
  CHECK((state='APPROVED')=(json_extract(body_json,'$.approval') IS NOT NULL)),
  PRIMARY KEY(project_id,id,revision)
) STRICT;
CREATE TRIGGER plan_version_in_order BEFORE INSERT ON plan_version
  WHEN NEW.revision <= COALESCE((SELECT max(v.revision) FROM plan_version v
                                 WHERE v.project_id=NEW.project_id AND v.id=NEW.id), -1)
  BEGIN SELECT RAISE(ABORT,'plan_out_of_order'); END;
CREATE TRIGGER plan_version_write_once_u BEFORE UPDATE ON plan_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER plan_version_write_once_d BEFORE DELETE ON plan_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
""".format(hex_content=_HEX.format('content_hash'))
# v14 (WP-P05-05, INT-07 PLAN-01, MAC-APP-006 D): acceptance design versions, one row per revision, append-only; the
# latest revision is the current state. An approval exists only on an APPROVED row. Bodies are canonical records,
# rebuilt and hash-checked on read.
SCHEMA_V14 = """
CREATE TABLE acceptance_version (
  project_id TEXT NOT NULL REFERENCES project(id), id TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=0),
  version INTEGER NOT NULL CHECK(version>=1), state TEXT NOT NULL CHECK(state IN ('DRAFT','APPROVED')),
  content_hash TEXT NOT NULL {hex_content}, body_json TEXT NOT NULL CHECK(json_valid(body_json)),
  CHECK((state='APPROVED')=(json_extract(body_json,'$.approval') IS NOT NULL)),
  PRIMARY KEY(project_id,id,revision)
) STRICT;
CREATE TRIGGER acceptance_version_in_order BEFORE INSERT ON acceptance_version
  WHEN NEW.revision <= COALESCE((SELECT max(v.revision) FROM acceptance_version v
                                 WHERE v.project_id=NEW.project_id AND v.id=NEW.id), -1)
  BEGIN SELECT RAISE(ABORT,'acceptance_out_of_order'); END;
CREATE TRIGGER acceptance_version_write_once_u BEFORE UPDATE ON acceptance_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER acceptance_version_write_once_d BEFORE DELETE ON acceptance_version
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
""".format(hex_content=_HEX.format('content_hash'))
# v15 (WP-P05-07b, INT-03): the interview. Questions and answers are write-once rows; an answer names a question of
# the same project and carries its topic and context hash, at most one per question. Bodies are canonical records,
# rebuilt and hash-checked on read.
SCHEMA_V15 = """
CREATE TABLE interview_question (
  project_id TEXT NOT NULL REFERENCES project(id), id TEXT NOT NULL, topic TEXT NOT NULL,
  context_hash TEXT NOT NULL {hex_context}, content_hash TEXT NOT NULL {hex_content},
  body_json TEXT NOT NULL CHECK(json_valid(body_json)),
  CHECK(json_extract(body_json,'$.id')=id AND json_extract(body_json,'$.topic')=topic
        AND json_extract(body_json,'$.context_hash')=context_hash),
  PRIMARY KEY(project_id,id),
  UNIQUE(project_id,id,topic,context_hash)
) STRICT;
CREATE TRIGGER interview_question_write_once_u BEFORE UPDATE ON interview_question
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER interview_question_write_once_d BEFORE DELETE ON interview_question
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TABLE interview_answer (
  project_id TEXT NOT NULL, question_id TEXT NOT NULL, topic TEXT NOT NULL, context_hash TEXT NOT NULL,
  content_hash TEXT NOT NULL {hex_content}, body_json TEXT NOT NULL CHECK(json_valid(body_json)),
  CHECK(json_extract(body_json,'$.question_id')=question_id AND json_extract(body_json,'$.topic')=topic
        AND json_extract(body_json,'$.context_hash')=context_hash),
  PRIMARY KEY(project_id,question_id),
  FOREIGN KEY(project_id,question_id,topic,context_hash)
    REFERENCES interview_question(project_id,id,topic,context_hash)
) STRICT;
CREATE TRIGGER interview_answer_write_once_u BEFORE UPDATE ON interview_answer
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER interview_answer_write_once_d BEFORE DELETE ON interview_answer
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
""".format(hex_context=_HEX.format('context_hash'), hex_content=_HEX.format('content_hash'))
SCHEMA_V16 = """
CREATE TABLE run_control (
  project_id TEXT NOT NULL, run_id TEXT NOT NULL,
  plan_id TEXT NOT NULL, plan_version INTEGER NOT NULL CHECK(plan_version>=1), plan_hash TEXT NOT NULL {hex_plan},
  acceptance_id TEXT NOT NULL, acceptance_version INTEGER NOT NULL CHECK(acceptance_version>=1),
  acceptance_hash TEXT NOT NULL {hex_acc},
  base_commit TEXT NOT NULL, chain_head TEXT NOT NULL,
  stop_intent INTEGER NOT NULL DEFAULT 0 CHECK(stop_intent IN (0,1)),
  pause_intent INTEGER NOT NULL DEFAULT 0 CHECK(pause_intent IN (0,1)),
  final_suite_passed INTEGER NOT NULL DEFAULT 0 CHECK(final_suite_passed IN (0,1)),
  stop_reason TEXT,
  PRIMARY KEY(project_id,run_id),
  FOREIGN KEY(project_id,run_id) REFERENCES run(project_id,id)
) STRICT;
CREATE TRIGGER run_control_binding_fixed BEFORE UPDATE OF plan_id,plan_version,plan_hash,acceptance_id,
  acceptance_version,acceptance_hash,base_commit ON run_control
  BEGIN SELECT RAISE(ABORT,'binding_fixed'); END;
CREATE TRIGGER run_control_no_delete BEFORE DELETE ON run_control BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TABLE runtime_task (
  project_id TEXT NOT NULL, run_id TEXT NOT NULL, task_id TEXT NOT NULL,
  plan_order INTEGER NOT NULL CHECK(plan_order>=0),
  requirement_ids_json TEXT NOT NULL CHECK(json_valid(requirement_ids_json)),
  oracle_refs_json TEXT NOT NULL CHECK(json_valid(oracle_refs_json)),
  state TEXT NOT NULL CHECK(state IN ('BACKLOG','READY','IMPLEMENTING','TESTING','VERIFYING','REVIEWING','ACCEPTED',
                                      'BLOCKED','QUARANTINED','CANCELLED')),
  revision INTEGER NOT NULL CHECK(revision>=1),
  attempts_used INTEGER NOT NULL CHECK(attempts_used BETWEEN 0 AND 3),
  max_attempts INTEGER NOT NULL CHECK(max_attempts BETWEEN 1 AND 3),
  last_failure TEXT, not_before TEXT, hold INTEGER NOT NULL DEFAULT 0 CHECK(hold IN (0,1)),
  PRIMARY KEY(project_id,run_id,task_id),
  CHECK(attempts_used<=max_attempts), CHECK(hold=0 OR state='BLOCKED'),
  FOREIGN KEY(project_id,run_id) REFERENCES run_control(project_id,run_id)
) STRICT;
CREATE TRIGGER runtime_task_no_delete BEFORE DELETE ON runtime_task BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER runtime_task_revision BEFORE UPDATE ON runtime_task
  WHEN NEW.revision != OLD.revision + 1 OR NEW.plan_order != OLD.plan_order
    OR NEW.requirement_ids_json != OLD.requirement_ids_json OR NEW.oracle_refs_json != OLD.oracle_refs_json
    OR NEW.max_attempts != OLD.max_attempts OR NEW.attempts_used < OLD.attempts_used
  BEGIN SELECT RAISE(ABORT,'task_write_rejected'); END;
CREATE TABLE runtime_brief (
  project_id TEXT NOT NULL, run_id TEXT NOT NULL, task_id TEXT NOT NULL,
  brief TEXT NOT NULL CHECK(length(brief) BETWEEN 1 AND 20000),
  budget_minutes INTEGER NOT NULL CHECK(budget_minutes BETWEEN 1 AND 480),
  PRIMARY KEY(project_id,run_id,task_id),
  FOREIGN KEY(project_id,run_id,task_id) REFERENCES runtime_task(project_id,run_id,task_id)
) STRICT;
CREATE TRIGGER runtime_brief_write_once_u BEFORE UPDATE ON runtime_brief BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER runtime_brief_write_once_d BEFORE DELETE ON runtime_brief BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TABLE runtime_dependency (
  project_id TEXT NOT NULL, run_id TEXT NOT NULL, task_id TEXT NOT NULL, depends_on TEXT NOT NULL,
  PRIMARY KEY(project_id,run_id,task_id,depends_on), CHECK(task_id!=depends_on),
  FOREIGN KEY(project_id,run_id,task_id) REFERENCES runtime_task(project_id,run_id,task_id),
  FOREIGN KEY(project_id,run_id,depends_on) REFERENCES runtime_task(project_id,run_id,task_id)
) STRICT;
CREATE TRIGGER runtime_dependency_write_once_u BEFORE UPDATE ON runtime_dependency
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER runtime_dependency_write_once_d BEFORE DELETE ON runtime_dependency
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TABLE attempt (
  project_id TEXT NOT NULL, attempt_id TEXT NOT NULL, run_id TEXT NOT NULL, task_id TEXT NOT NULL,
  ordinal INTEGER NOT NULL CHECK(ordinal BETWEEN 1 AND 3), fence INTEGER NOT NULL CHECK(fence>0),
  base_commit TEXT NOT NULL, started_at TEXT NOT NULL,
  PRIMARY KEY(project_id,attempt_id), UNIQUE(project_id,run_id,task_id,ordinal), UNIQUE(project_id,run_id,task_id,fence),
  FOREIGN KEY(project_id,run_id,task_id) REFERENCES runtime_task(project_id,run_id,task_id)
) STRICT;
CREATE TRIGGER attempt_write_once_u BEFORE UPDATE ON attempt BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER attempt_write_once_d BEFORE DELETE ON attempt BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TABLE lease (
  project_id TEXT NOT NULL, run_id TEXT NOT NULL, task_id TEXT NOT NULL, holder TEXT NOT NULL,
  fence INTEGER NOT NULL CHECK(fence>0), expires_at TEXT NOT NULL,
  released INTEGER NOT NULL DEFAULT 0 CHECK(released IN (0,1)),
  PRIMARY KEY(project_id,run_id,task_id),
  FOREIGN KEY(project_id,run_id,task_id) REFERENCES runtime_task(project_id,run_id,task_id)
) STRICT;
CREATE TRIGGER lease_fence_grows BEFORE UPDATE ON lease
  WHEN NOT ((NEW.fence = OLD.fence + 1) OR (NEW.fence = OLD.fence AND OLD.released = 0 AND NEW.released = 1
            AND NEW.holder = OLD.holder AND NEW.expires_at = OLD.expires_at))
  BEGIN SELECT RAISE(ABORT,'stale_fence'); END;
CREATE TRIGGER lease_no_delete BEFORE DELETE ON lease BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TABLE checkpoint (
  project_id TEXT NOT NULL, run_id TEXT NOT NULL, seq INTEGER NOT NULL CHECK(seq>=1), task_id TEXT NOT NULL,
  from_state TEXT NOT NULL, to_state TEXT NOT NULL, task_revision INTEGER NOT NULL CHECK(task_revision>=1),
  attempt_id TEXT, fence INTEGER, candidate_sha TEXT, provider_ref TEXT,
  journal_seq INTEGER NOT NULL CHECK(journal_seq>=1), action TEXT, failure_class TEXT, at TEXT NOT NULL,
  PRIMARY KEY(project_id,run_id,seq), CHECK((action IS NULL) = (failure_class IS NULL)),
  FOREIGN KEY(project_id,run_id,task_id) REFERENCES runtime_task(project_id,run_id,task_id)
) STRICT;
CREATE TRIGGER checkpoint_write_once_u BEFORE UPDATE ON checkpoint BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER checkpoint_write_once_d BEFORE DELETE ON checkpoint BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER checkpoint_no_gap BEFORE INSERT ON checkpoint
  WHEN NEW.seq != (SELECT COALESCE(MAX(seq),0) + 1 FROM checkpoint WHERE project_id=NEW.project_id AND run_id=NEW.run_id)
  BEGIN SELECT RAISE(ABORT,'checkpoint_gap'); END;
CREATE TABLE subscriber_offset (
  project_id TEXT NOT NULL, subscriber_id TEXT NOT NULL, stream_id TEXT NOT NULL, epoch TEXT NOT NULL,
  last_ack INTEGER NOT NULL CHECK(last_ack>=0), PRIMARY KEY(project_id,subscriber_id,stream_id,epoch),
  FOREIGN KEY(project_id,stream_id,epoch) REFERENCES stream_head(project_id,stream_id,epoch)
) STRICT;
CREATE TRIGGER subscriber_offset_monotonic BEFORE UPDATE ON subscriber_offset
  WHEN NEW.last_ack < OLD.last_ack BEGIN SELECT RAISE(ABORT,'ack_regressed'); END
""".format(hex_plan=_HEX.format('plan_hash'), hex_acc=_HEX.format('acceptance_hash'))
SCHEMA_V17 = """
ALTER TABLE event_journal ADD COLUMN prev_hash TEXT CHECK(prev_hash IS NULL OR (length(prev_hash)=64 AND prev_hash NOT GLOB '*[^0-9a-f]*'));
ALTER TABLE event_journal ADD COLUMN entry_hash TEXT CHECK(entry_hash IS NULL OR (length(entry_hash)=64 AND entry_hash NOT GLOB '*[^0-9a-f]*'));
CREATE TABLE security_audit (
  seq INTEGER PRIMARY KEY NOT NULL CHECK(seq>=1), audit_id TEXT NOT NULL UNIQUE, occurred_at TEXT NOT NULL,
  principal TEXT NOT NULL, surface TEXT NOT NULL CHECK(surface IN ('COMMAND','QUERY','REPLAY','PUBLISH','CONTROL')),
  topic TEXT, requested_project TEXT, reason TEXT NOT NULL, count INTEGER NOT NULL CHECK(count>=1),
  prev_hash TEXT NOT NULL CHECK(length(prev_hash)=64), entry_hash TEXT NOT NULL CHECK(length(entry_hash)=64)
) STRICT;
CREATE TRIGGER security_audit_append_only_u BEFORE UPDATE ON security_audit
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER security_audit_append_only_d BEFORE DELETE ON security_audit
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TABLE evidence_manifest (
  manifest_hash TEXT PRIMARY KEY NOT NULL CHECK(length(manifest_hash)=64), project_id TEXT NOT NULL,
  run_id TEXT NOT NULL, manifest_json TEXT NOT NULL CHECK(json_valid(manifest_json)), recorded_at TEXT NOT NULL
) STRICT;
CREATE TRIGGER evidence_manifest_append_only_u BEFORE UPDATE ON evidence_manifest
  BEGIN SELECT RAISE(ABORT,'append_only'); END;
CREATE TRIGGER evidence_manifest_append_only_d BEFORE DELETE ON evidence_manifest
  BEGIN SELECT RAISE(ABORT,'append_only'); END
"""


def _chain_row(r):
    """A ChainRow from an event_journal row selected with _CHAIN_COLUMNS."""
    return ChainRow(r[0], r[1], r[2], r[3], r[4], r[5], r[6], json.loads(r[7]), r[8], r[9], r[10], r[11], r[12],
                    r[13], r[14], r[15], r[16])


_CHAIN_COLUMNS = ('project_id,stream_id,epoch,seq,event_id,topic,schema_version,payload_json,source,correlation_id,'
                  'causation_id,occurred_at,run_id,task_id,attempt_id,prev_hash,entry_hash')


def _backfill_chain(conn):
    """v17 code step (TD-013 item 2): chain every existing journal row in seq order per stream and epoch. The
    append-only trigger is dropped and recreated inside this migration transaction only. A v16 journal is chained
    as it stands; the chain cannot vouch for rows written before v17."""
    conn.execute('DROP TRIGGER event_journal_append_only_u')
    rows = conn.execute('SELECT ' + _CHAIN_COLUMNS + ' FROM event_journal ORDER BY project_id,stream_id,epoch,seq'
                        ).fetchall()
    prev_key, prev = None, GENESIS
    for row in rows:
        c = _chain_row(row)
        key = (c.project_id, c.stream_id, c.epoch)
        if key != prev_key:
            prev_key, prev = key, GENESIS
        h = link(prev, c.fields())
        conn.execute('UPDATE event_journal SET prev_hash=?, entry_hash=? WHERE project_id=? AND stream_id=? AND '
                     'epoch=? AND seq=?', (prev, h, c.project_id, c.stream_id, c.epoch, c.seq))
        prev = h
    conn.execute("CREATE TRIGGER event_journal_append_only_u BEFORE UPDATE ON event_journal "
                 "BEGIN SELECT RAISE(ABORT,'append_only'); END")


MIGRATION_STEPS = {17: _backfill_chain}          # version -> Python step after the SQL, same transaction
MIGRATIONS = {1: SCHEMA, 2: SCHEMA_V2, 3: SCHEMA_V3, 4: SCHEMA_V4, 5: SCHEMA_V5,
              6: SCHEMA_V6, 7: SCHEMA_V7, 8: SCHEMA_V8, 9: SCHEMA_V9, 10: SCHEMA_V10,
              11: SCHEMA_V11, 12: SCHEMA_V12, 13: SCHEMA_V13,
              14: SCHEMA_V14, 15: SCHEMA_V15, 16: SCHEMA_V16, 17: SCHEMA_V17}   # version -> statements; one tx each


def _approval_json(a):
    if a is None:
        return None
    return _plain_json({'ref': a.ref, 'approver_id': a.approver_id, 'project_id': a.project_id,
                        'requirement_id': a.requirement_id, 'version': a.version, 'content_hash': a.content_hash,
                        'expires_at': None if a.expires_at is None else _ts(a.expires_at)})


def _approval(text):
    if text is None:
        return None
    d = json.loads(text)
    return Approval(d['ref'], d['approver_id'], d['project_id'], d['requirement_id'], d['version'],
                    d['content_hash'], None if d['expires_at'] is None else _dt(d['expires_at']))


def _ts(dt):
    return dt.astimezone(timezone.utc).isoformat()


def _dt(text):
    return datetime.fromisoformat(text)


def _plain_json(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _json(obj):
    return json.dumps(thaw_json(obj), ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


class _Work:
    def __init__(self, conn, writable, epoch):
        self._c, self._w, self._epoch = conn, writable, epoch

    def _write(self):
        if not self._w:
            raise ContractError('read_only', 'store')

    def _one(self, sql, args=()):
        return self._c.execute(sql, args).fetchone()

    def project_exists(self, project_id):
        return self._one('SELECT 1 FROM project WHERE id=?', (project_id,)) is not None

    def project_revision(self, project_id):
        row = self._one('SELECT revision FROM project WHERE id=?', (project_id,))
        if row is None:
            raise ContractError('unknown_project', 'project_id')
        return row[0]

    def set_project_revision(self, project_id, revision):
        self._write()
        cur = self._c.execute('UPDATE project SET revision=? WHERE id=? AND revision=?',
                              (revision, project_id, revision - 1))
        if cur.rowcount != 1:
            raise ContractError('revision_not_monotonic', 'project_id')

    def project_state(self, project_id):
        row = self._one('SELECT state FROM project WHERE id=?', (project_id,))
        if row is None:
            raise ContractError('unknown_project', 'project_id')
        return ProjectState(row[0])

    def set_project_state(self, project_id, state):
        self._write()
        if not isinstance(state, ProjectState):
            raise ContractError('invalid_state', 'project.state')
        if self._c.execute('UPDATE project SET state=? WHERE id=?', (state.value, project_id)).rowcount != 1:
            raise ContractError('unknown_project', 'project_id')

    def contract_project(self, contract_hash):
        row = self._one('SELECT project_id FROM approved_contract WHERE contract_hash=?', (contract_hash,))
        return row[0] if row else None

    def contract(self, contract_hash):
        row = self._one('SELECT contract_json FROM approved_contract WHERE contract_hash=?', (contract_hash,))
        if row is None or row[0] is None:
            return None                                  # v1 rows carry no contract body: not usable
        c = contract_from_canonical(json.loads(row[0]))
        if c.hash != contract_hash:
            raise ContractError('contract_hash_mismatch', 'contract')      # stored body was altered
        return c

    def active_manifest(self, project_id, kind):
        row = self._one('SELECT manifest_hash,entries_json FROM approved_manifest WHERE project_id=? AND kind=?',
                        (project_id, kind.value))
        if row is None:
            return None
        m = Manifest(project_id, kind, tuple(tuple(e) for e in json.loads(row[1])))
        if m.hash != row[0]:
            raise ContractError('manifest_hash_mismatch', 'manifest')      # stored entries were altered
        return m

    _REQ_COLS = ('project_id,id,revision,version,state,statement,intent_ids_json,confirmation_ref,approval_json,'
                 'conflict_ids_json,content_hash')

    @staticmethod
    def _requirement(row):
        req = Requirement(row[0], row[1], row[5], tuple(json.loads(row[6])), RequirementState(row[4]), version=row[3],
                          revision=row[2], confirmation_ref=row[7], approval=_approval(row[8]),
                          conflict_ids=tuple(json.loads(row[9])))
        if req.content_hash != row[10]:
            raise ContractError('requirement_hash_mismatch', 'requirement')    # stored text was altered
        return req

    def requirements(self, project_id):
        rows = self._c.execute(
            'SELECT %s FROM requirement_version v WHERE project_id=? AND revision=(SELECT max(w.revision) '
            'FROM requirement_version w WHERE w.project_id=v.project_id AND w.id=v.id) ORDER BY id'
            % self._REQ_COLS, (project_id,)).fetchall()
        return tuple(self._requirement(r) for r in rows)

    def put_requirement(self, req):
        self._write()
        if not isinstance(req, Requirement):
            raise ContractError('not_a_requirement', 'requirement')
        if not self.project_exists(req.project_id):
            raise ContractError('unknown_project', 'project_id')
        last = self._one('SELECT revision FROM requirement_version WHERE project_id=? AND id=? '
                         'ORDER BY revision DESC LIMIT 1', (req.project_id, req.id))
        if last is not None and req.revision != last[0] + 1:
            raise ContractError('requirement_write_rejected', 'requirement')
        try:
            self._c.execute('INSERT INTO requirement_version(%s) VALUES (?,?,?,?,?,?,?,?,?,?,?)' % self._REQ_COLS,
                            (req.project_id, req.id, req.revision, req.version, req.state.value, req.statement,
                             _plain_json(list(req.intent_ids)), req.confirmation_ref, _approval_json(req.approval),
                             _plain_json(list(req.conflict_ids)), req.content_hash))
        except sqlite3.IntegrityError:
            raise ContractError('requirement_write_rejected', 'requirement') from None

    def business_analyses(self, project_id):
        rows = self._c.execute(
            'SELECT body_json,content_hash FROM brd_version v WHERE project_id=? AND revision=(SELECT max(w.revision) '
            'FROM brd_version w WHERE w.project_id=v.project_id AND w.id=v.id) ORDER BY id', (project_id,)).fetchall()
        out = []
        for body, digest in rows:
            brd = brd_from_canonical(json.loads(body))
            if brd.content_hash != digest or brd.project_id != project_id:
                raise ContractError('brd_hash_mismatch', 'brd')            # stored body was altered
            out.append(brd)
        return tuple(out)

    def put_business_analysis(self, brd):
        self._write()
        if not isinstance(brd, BusinessAnalysis):
            raise ContractError('not_a_brd', 'brd')
        if not self.project_exists(brd.project_id):
            raise ContractError('unknown_project', 'project_id')
        last = self._one('SELECT revision FROM brd_version WHERE project_id=? AND id=? ORDER BY revision DESC LIMIT 1',
                         (brd.project_id, brd.id))
        if last is not None and brd.revision != last[0] + 1:
            raise ContractError('brd_write_rejected', 'brd')
        try:
            self._c.execute('INSERT INTO brd_version(project_id,id,revision,version,state,intent_hash,content_hash,'
                            'body_json) VALUES (?,?,?,?,?,?,?,?)',
                            (brd.project_id, brd.id, brd.revision, brd.version, brd.state.value, brd.intent_hash,
                             brd.content_hash, _plain_json(brd_canonical(brd))))
        except sqlite3.IntegrityError:
            raise ContractError('brd_write_rejected', 'brd') from None

    def intent_model(self, project_id, content_hash):
        row = self._one('SELECT body_json FROM intent_snapshot WHERE project_id=? AND content_hash=?',
                        (project_id, content_hash))
        if row is None:
            return None
        model = model_from_canonical(json.loads(row[0]))
        if model.content_hash != content_hash or model.project_id != project_id:
            raise ContractError('intent_hash_mismatch', 'intent')          # stored body was altered
        return model

    def put_intent_model(self, model):
        """Record an intent model snapshot (idempotent for an identical model); return its content hash."""
        self._write()
        if not isinstance(model, IntentModel):
            raise ContractError('not_an_intent_model', 'intent')
        if not self.project_exists(model.project_id):
            raise ContractError('unknown_project', 'project_id')
        digest = model.content_hash
        self._c.execute('INSERT OR IGNORE INTO intent_snapshot(project_id,content_hash,body_json) VALUES (?,?,?)',
                        (model.project_id, digest, _plain_json(model_canonical(model))))
        return digest

    def product_definitions(self, project_id):
        rows = self._c.execute(
            'SELECT body_json,content_hash FROM prd_version v WHERE project_id=? AND revision=(SELECT max(w.revision) '
            'FROM prd_version w WHERE w.project_id=v.project_id AND w.id=v.id) ORDER BY id', (project_id,)).fetchall()
        out = []
        for body, digest in rows:
            prd = prd_from_canonical(json.loads(body))
            if prd.content_hash != digest or prd.project_id != project_id:
                raise ContractError('prd_hash_mismatch', 'prd')            # stored body was altered
            out.append(prd)
        return tuple(out)

    def put_product_definition(self, prd):
        self._write()
        if not isinstance(prd, ProductDefinition):
            raise ContractError('not_a_prd', 'prd')
        if not self.project_exists(prd.project_id):
            raise ContractError('unknown_project', 'project_id')
        last = self._one('SELECT revision FROM prd_version WHERE project_id=? AND id=? ORDER BY revision DESC LIMIT 1',
                         (prd.project_id, prd.id))
        if last is not None and prd.revision != last[0] + 1:
            raise ContractError('prd_write_rejected', 'prd')
        try:
            self._c.execute('INSERT INTO prd_version(project_id,id,revision,version,state,content_hash,body_json) '
                            'VALUES (?,?,?,?,?,?,?)',
                            (prd.project_id, prd.id, prd.revision, prd.version, prd.state.value, prd.content_hash,
                             _plain_json(prd_canonical(prd))))
        except sqlite3.IntegrityError:
            raise ContractError('prd_write_rejected', 'prd') from None

    def adrs(self, project_id):
        rows = self._c.execute(
            'SELECT body_json,content_hash FROM adr_version v WHERE project_id=? AND revision=(SELECT max(w.revision) '
            'FROM adr_version w WHERE w.project_id=v.project_id AND w.id=v.id) ORDER BY id', (project_id,)).fetchall()
        out = []
        for body, digest in rows:
            rec = adr_from_canonical(json.loads(body))
            if rec.content_hash != digest or rec.project_id != project_id:
                raise ContractError('adr_hash_mismatch', 'adr')          # stored body was altered
            out.append(rec)
        return tuple(out)

    def put_adr(self, rec):
        self._write()
        if not isinstance(rec, Adr):
            raise ContractError('not_an_adr', 'adr')
        if not self.project_exists(rec.project_id):
            raise ContractError('unknown_project', 'project_id')
        last = self._one('SELECT revision FROM adr_version WHERE project_id=? AND id=? ORDER BY revision DESC LIMIT 1',
                         (rec.project_id, rec.id))
        if last is not None and rec.revision != last[0] + 1:
            raise ContractError('adr_write_rejected', 'adr')
        try:
            self._c.execute('INSERT INTO adr_version(project_id,id,revision,version,status,content_hash,body_json) '
                            'VALUES (?,?,?,?,?,?,?)',
                            (rec.project_id, rec.id, rec.revision, rec.version, rec.status.value, rec.content_hash,
                             _plain_json(adr_canonical(rec))))
        except sqlite3.IntegrityError:
            raise ContractError('adr_write_rejected', 'adr') from None

    def designs(self, project_id):
        rows = self._c.execute(
            'SELECT body_json,content_hash FROM design_version v WHERE project_id=? AND revision=(SELECT max(w.revision) '
            'FROM design_version w WHERE w.project_id=v.project_id AND w.id=v.id) ORDER BY id', (project_id,)).fetchall()
        out = []
        for body, digest in rows:
            rec = design_from_canonical(json.loads(body))
            if rec.content_hash != digest or rec.project_id != project_id:
                raise ContractError('design_hash_mismatch', 'design')          # stored body was altered
            out.append(rec)
        return tuple(out)

    def put_design(self, rec):
        self._write()
        if not isinstance(rec, Design):
            raise ContractError('not_a_design', 'design')
        if not self.project_exists(rec.project_id):
            raise ContractError('unknown_project', 'project_id')
        last = self._one('SELECT revision FROM design_version WHERE project_id=? AND id=? ORDER BY revision DESC LIMIT 1',
                         (rec.project_id, rec.id))
        if last is not None and rec.revision != last[0] + 1:
            raise ContractError('design_write_rejected', 'design')
        try:
            self._c.execute('INSERT INTO design_version(project_id,id,revision,version,state,content_hash,body_json) '
                            'VALUES (?,?,?,?,?,?,?)',
                            (rec.project_id, rec.id, rec.revision, rec.version, rec.state.value, rec.content_hash,
                             _plain_json(design_canonical(rec))))
        except sqlite3.IntegrityError:
            raise ContractError('design_write_rejected', 'design') from None

    def plans(self, project_id):
        rows = self._c.execute(
            'SELECT body_json,content_hash FROM plan_version v WHERE project_id=? AND revision=(SELECT max(w.revision) '
            'FROM plan_version w WHERE w.project_id=v.project_id AND w.id=v.id) ORDER BY id', (project_id,)).fetchall()
        out = []
        for body, digest in rows:
            rec = plan_from_canonical(json.loads(body))
            if rec.content_hash != digest or rec.project_id != project_id:
                raise ContractError('plan_hash_mismatch', 'plan')          # stored body was altered
            out.append(rec)
        return tuple(out)

    def put_plan(self, rec):
        self._write()
        if not isinstance(rec, Plan):
            raise ContractError('not_a_plan', 'plan')
        if not self.project_exists(rec.project_id):
            raise ContractError('unknown_project', 'project_id')
        last = self._one('SELECT revision FROM plan_version WHERE project_id=? AND id=? ORDER BY revision DESC LIMIT 1',
                         (rec.project_id, rec.id))
        if last is not None and rec.revision != last[0] + 1:
            raise ContractError('plan_write_rejected', 'plan')
        try:
            self._c.execute('INSERT INTO plan_version(project_id,id,revision,version,state,content_hash,body_json) '
                            'VALUES (?,?,?,?,?,?,?)',
                            (rec.project_id, rec.id, rec.revision, rec.version, rec.state.value, rec.content_hash,
                             _plain_json(plan_canonical(rec))))
        except sqlite3.IntegrityError:
            raise ContractError('plan_write_rejected', 'plan') from None

    def acceptance_designs(self, project_id):
        rows = self._c.execute(
            'SELECT body_json,content_hash FROM acceptance_version v WHERE project_id=? AND revision=(SELECT max(w.revision) '
            'FROM acceptance_version w WHERE w.project_id=v.project_id AND w.id=v.id) ORDER BY id', (project_id,)).fetchall()
        out = []
        for body, digest in rows:
            rec = acceptance_from_canonical(json.loads(body))
            if rec.content_hash != digest or rec.project_id != project_id:
                raise ContractError('acceptance_hash_mismatch', 'acceptance')          # stored body was altered
            out.append(rec)
        return tuple(out)

    def put_acceptance(self, rec):
        self._write()
        if not isinstance(rec, AcceptanceDesign):
            raise ContractError('not_an_acceptance_design', 'acceptance')
        if not self.project_exists(rec.project_id):
            raise ContractError('unknown_project', 'project_id')
        last = self._one('SELECT revision FROM acceptance_version WHERE project_id=? AND id=? ORDER BY revision DESC LIMIT 1',
                         (rec.project_id, rec.id))
        if last is not None and rec.revision != last[0] + 1:
            raise ContractError('acceptance_write_rejected', 'acceptance')
        try:
            self._c.execute('INSERT INTO acceptance_version(project_id,id,revision,version,state,content_hash,body_json) '
                            'VALUES (?,?,?,?,?,?,?)',
                            (rec.project_id, rec.id, rec.revision, rec.version, rec.state.value, rec.content_hash,
                             _plain_json(acceptance_canonical(rec))))
        except sqlite3.IntegrityError:
            raise ContractError('acceptance_write_rejected', 'acceptance') from None

    def questions(self, project_id):
        out = []
        for body, digest in self._c.execute('SELECT body_json,content_hash FROM interview_question WHERE project_id=? '
                                            'ORDER BY id', (project_id,)).fetchall():
            q = question_from_canonical(json.loads(body))
            if q.project_id != project_id or canonical_hash(question_canonical(q)) != digest:
                raise ContractError('question_hash_mismatch', 'question')        # stored body was altered
            out.append(q)
        return tuple(out)

    def put_question(self, q):
        self._write()
        if not isinstance(q, Question):
            raise ContractError('not_a_question', 'question')
        if not self.project_exists(q.project_id):
            raise ContractError('unknown_project', 'project_id')
        body = question_canonical(q)
        try:
            self._c.execute('INSERT INTO interview_question(project_id,id,topic,context_hash,content_hash,body_json) '
                            'VALUES (?,?,?,?,?,?)', (q.project_id, q.id, q.topic, q.context_hash,
                                                     canonical_hash(body), _plain_json(body)))
        except sqlite3.IntegrityError:
            raise ContractError('question_write_rejected', 'question') from None

    def answers(self, project_id):
        out = []
        for body, digest in self._c.execute('SELECT body_json,content_hash FROM interview_answer WHERE project_id=? '
                                            'ORDER BY question_id', (project_id,)).fetchall():
            a = answer_from_canonical(json.loads(body))
            if a.project_id != project_id or canonical_hash(answer_canonical(a)) != digest:
                raise ContractError('answer_hash_mismatch', 'answer')            # stored body was altered
            out.append(a)
        return tuple(out)

    def put_answer(self, a):
        self._write()
        if not isinstance(a, Answer):
            raise ContractError('not_an_answer', 'answer')
        body = answer_canonical(a)
        try:
            self._c.execute('INSERT INTO interview_answer(project_id,question_id,topic,context_hash,content_hash,'
                            'body_json) VALUES (?,?,?,?,?,?)', (a.project_id, a.question_id, a.topic, a.context_hash,
                                                                canonical_hash(body), _plain_json(body)))
        except sqlite3.IntegrityError:
            raise ContractError('answer_write_rejected', 'answer') from None

    def baselines(self, project_id):
        out = []
        for seq, body, digest in self._c.execute(
                'SELECT seq,body_json,content_hash FROM requirement_baseline WHERE project_id=? ORDER BY seq',
                (project_id,)).fetchall():
            entry = entry_from_canonical(json.loads(body))
            if entry.project_id != project_id or entry.seq != seq or entry.content_hash != digest:
                raise ContractError('baseline_hash_mismatch', 'baseline')  # stored body was altered
            out.append(entry)
        return tuple(out)

    def active_baseline(self, project_id):
        history = self.baselines(project_id)
        return history[-1] if history and isinstance(history[-1], RequirementBaseline) else None

    def append_baseline(self, entry):
        self._write()
        if not isinstance(entry, (RequirementBaseline, BaselineReopen)):
            raise ContractError('not_a_baseline_entry', 'baseline')
        if not self.project_exists(entry.project_id):
            raise ContractError('unknown_project', 'project_id')
        last = self._one('SELECT max(seq) FROM requirement_baseline WHERE project_id=?', (entry.project_id,))[0] or 0
        if entry.seq != last + 1:
            raise ContractError('baseline_write_rejected', 'baseline')
        freeze = isinstance(entry, RequirementBaseline)
        if freeze:
            check_baseline_refs(self, entry)
        elif self.active_baseline(entry.project_id) is None or \
                self.active_baseline(entry.project_id).seq != entry.reopens:
            raise ContractError('baseline_write_rejected', 'baseline')
        try:
            self._c.execute('INSERT INTO requirement_baseline(project_id,seq,kind,intent_hash,content_hash,body_json) '
                            'VALUES (?,?,?,?,?,?)',
                            (entry.project_id, entry.seq, 'FREEZE' if freeze else 'REOPEN',
                             entry.intent_hash if freeze else None, entry.content_hash,
                             _plain_json(entry_canonical(entry))))
        except sqlite3.IntegrityError:
            raise ContractError('baseline_write_rejected', 'baseline') from None

    @staticmethod
    def _run(row):
        return RunRecord(row[0], row[1], RunState(row[4]), row[3], row[2], _dt(row[5]))

    def get_run(self, project_id, run_id):
        row = self._one('SELECT project_id,id,contract_hash,revision,state,created_at FROM run '
                        'WHERE project_id=? AND id=?', (project_id, run_id))
        return self._run(row) if row else None

    def put_run(self, run):
        self._write()
        if not isinstance(run, RunRecord):
            raise ContractError('not_a_run', 'run')
        old = self.get_run(run.project_id, run.run_id)
        if old is None:
            if run.revision != 1:
                raise ContractError('run_write_rejected', 'run')
            self._c.execute('INSERT INTO run(project_id,id,contract_hash,revision,state,created_at) '
                            'VALUES (?,?,?,?,?,?)', (run.project_id, run.run_id, run.contract_hash, run.revision,
                                                     run.state.value, _ts(run.created_at)))
            return
        if run.revision != old.revision + 1 or run.contract_hash != old.contract_hash:
            raise ContractError('run_write_rejected', 'run')
        self._c.execute('UPDATE run SET revision=?, state=? WHERE project_id=? AND id=? AND revision=?',
                        (run.revision, run.state.value, run.project_id, run.run_id, old.revision))

    def active_runs(self):
        rows = self._c.execute("SELECT project_id,id,contract_hash,revision,state,created_at FROM run "
                               "WHERE state NOT IN ('COMPLETED','STOPPED') ORDER BY project_id,id").fetchall()
        return tuple(self._run(r) for r in rows)

    def get_receipt(self, key):
        row = self._one('SELECT digest,receipt_id,status,result_json,created_at FROM command_receipt WHERE '
                        'project_id=? AND principal_id=? AND scope_key=? AND idem_key=?',
                        (key.project_id, key.principal, key.scope_key, key.idempotency_key))
        if row is None:
            return None
        return Receipt(key, row[0], row[1], ResultStatus(row[2]), json.loads(row[3]), _dt(row[4]))

    def put_receipt(self, receipt):
        self._write()
        if not isinstance(receipt, Receipt):
            raise ContractError('not_a_receipt', 'receipt')
        k = receipt.key
        try:
            self._c.execute('INSERT INTO command_receipt VALUES (?,?,?,?,?,?,?,?,?)',
                            (k.project_id, k.principal, k.scope_key, k.idempotency_key, receipt.digest,
                             _json(receipt.result), receipt.receipt_id, receipt.status.value,
                             _ts(receipt.created_at)))
        except sqlite3.IntegrityError:
            raise ContractError('receipt_exists', 'receipt') from None

    def last_sequence(self, stream_id):
        row = self._one('SELECT last_seq FROM stream_head WHERE stream_id=? AND epoch=?', (stream_id, self._epoch))
        return row[0] if row else 0

    def append_event(self, event):
        self._write()
        if not isinstance(event, Event) or not event.durable or event.project_id is None:
            raise ContractError('not_a_durable_event', 'event')
        last = self.last_sequence(event.stream_id)
        if event.sequence != last + 1:
            raise ContractError('sequence_gap', 'sequence')
        if last == 0:
            self._c.execute('INSERT INTO stream_head(project_id,stream_id,epoch,last_seq) VALUES (?,?,?,0)',
                            (event.project_id, event.stream_id, self._epoch))
        cur = self._c.execute('UPDATE stream_head SET last_seq=? WHERE project_id=? AND stream_id=? AND epoch=? '
                              'AND last_seq=?', (event.sequence, event.project_id, event.stream_id, self._epoch, last))
        if cur.rowcount != 1:
            raise ContractError('stream_project_mismatch', 'stream_id')
        prev = self.chain_anchor(event.stream_id, last)
        payload_json = _json(event.payload)
        cols = (event.project_id, event.stream_id, self._epoch, event.sequence, event.event_id, event.topic,
                payload_json, event.schema_version, event.source, event.correlation_id, event.causation_id,
                _ts(event.timestamp), event.run_id, event.task_id, event.attempt_id)
        fields = [event.project_id, event.stream_id, self._epoch, event.sequence, event.event_id, event.topic,
                  event.schema_version, json.loads(payload_json), event.source, event.correlation_id,
                  event.causation_id, _ts(event.timestamp), event.run_id, event.task_id, event.attempt_id]
        try:
            self._c.execute('INSERT INTO event_journal VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                            cols + (prev, link(prev, fields)))
        except sqlite3.IntegrityError:
            raise ContractError('duplicate_event', 'event_id') from None

    # ------------------------------------------------------------- evidence manifests (TD-016 item 2)
    def put_evidence_manifest(self, manifest_hash, project_id, run_id, canonical, recorded_at):
        """Write-once: the canonical manifest whose hash `evidence.recorded` names."""
        self._write()
        if canonical_hash(canonical) != manifest_hash:
            raise ContractError('manifest_hash_mismatch', 'manifest_hash')
        try:
            self._c.execute('INSERT INTO evidence_manifest VALUES (?,?,?,?,?)',
                            (manifest_hash, project_id, run_id, _plain_json(canonical), _ts(recorded_at)))
        except sqlite3.IntegrityError:
            raise ContractError('manifest_exists', 'manifest_hash') from None

    def evidence_manifests(self, project_id, run_id):
        """((manifest_hash, canonical dict), ...) of a run, in recording order."""
        rows = self._c.execute('SELECT manifest_hash, manifest_json FROM evidence_manifest WHERE project_id=? AND '
                               'run_id=? ORDER BY recorded_at, rowid', (project_id, run_id)).fetchall()
        return tuple((r[0], json.loads(r[1])) for r in rows)

    # ------------------------------------------------------------- security audit (TD-014)
    def append_audit(self, entry):
        """Append one audit entry to the global chain; returns its seq."""
        self._write()
        if not isinstance(entry, AuditEntry):
            raise ContractError('not_an_audit_entry', 'entry')
        last = self._one('SELECT seq, entry_hash FROM security_audit ORDER BY seq DESC LIMIT 1')
        seq, prev = (last[0] + 1, last[1]) if last else (1, GENESIS)
        self._c.execute('INSERT INTO security_audit VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                        (seq, entry.audit_id, entry.occurred_at, entry.principal, entry.surface.value, entry.topic,
                         entry.requested_project, entry.reason, entry.count, prev, audit_hash(prev, seq, entry)))
        return seq

    def _audit_rows(self, where='', args=(), order='ASC', limit=-1):
        rows = self._c.execute('SELECT seq,audit_id,occurred_at,principal,surface,topic,requested_project,reason,count,'
                               'prev_hash,entry_hash FROM security_audit ' + where + ' ORDER BY seq ' + order +
                               ' LIMIT ?', args + (limit,)).fetchall()
        return tuple(AuditRow(r[0], AuditEntry(r[1], r[2], r[3], Surface(r[4]), r[5], r[6], r[7], r[8]), r[9], r[10])
                     for r in rows)

    def audit_chain(self):
        return self._audit_rows()

    def audit_for_project(self, project_id, limit):
        """Newest first; only rows that name this project (TD-014 item 4)."""
        return self._audit_rows('WHERE requested_project=?', (project_id,), 'DESC', limit)

    def audit_unscoped_count(self):
        return self._one('SELECT count(*) FROM security_audit WHERE requested_project IS NULL')[0]

    def chain_anchor(self, stream_id, seq):
        """The stored entry_hash of entry `seq` of this stream (current epoch); GENESIS for seq 0 (TD-013)."""
        if seq == 0:
            return GENESIS
        row = self._one('SELECT entry_hash FROM event_journal WHERE stream_id=? AND epoch=? AND seq=?',
                        (stream_id, self._epoch, seq))
        return row[0] if row else None

    def chain_rows(self, stream_id, from_seq=1):
        """The stored chain rows of this stream (current epoch) from `from_seq`, ascending (TD-013 item 3)."""
        rows = self._c.execute('SELECT ' + _CHAIN_COLUMNS + ' FROM event_journal WHERE stream_id=? AND epoch=? AND '
                               'seq>=? ORDER BY seq', (stream_id, self._epoch, from_seq)).fetchall()
        return tuple(_chain_row(r) for r in rows)

    def events_after(self, stream_id, after, limit):
        rows = self._c.execute(
            'SELECT topic,schema_version,event_id,source,correlation_id,causation_id,occurred_at,payload_json,'
            'project_id,run_id,task_id,attempt_id,stream_id,seq FROM event_journal WHERE stream_id=? AND epoch=? '
            'AND seq>? ORDER BY seq LIMIT ?', (stream_id, self._epoch, after, limit)).fetchall()
        return tuple(Event(r[0], r[1], r[2], r[3], r[4], r[5], _dt(r[6]), json.loads(r[7]), project_id=r[8],
                           run_id=r[9], task_id=r[10], attempt_id=r[11], stream_id=r[12], sequence=r[13])
                     for r in rows)

    def add_approval(self, approval):
        self._write()
        if not isinstance(approval, ApprovalRecord):
            raise ContractError('not_an_approval', 'approval')
        a = approval
        try:
            self._c.execute('INSERT INTO run_approval VALUES (?,?,?,?,?,?,?,?,?)',
                            (a.approval_id, a.project_id, a.run_id, a.contract_hash, a.candidate_sha, a.policy_hash,
                             _ts(a.expires_at), a.approver, _ts(a.granted_at)))
        except sqlite3.IntegrityError:
            raise ContractError('approval_rejected', 'approval') from None

    def approvals(self, project_id, run_id):
        rows = self._c.execute('SELECT approval_id,project_id,run_id,contract_hash,candidate_sha,policy_hash,'
                               'expires_at,approver,granted_at FROM run_approval WHERE project_id=? AND run_id=? '
                               'ORDER BY granted_at,approval_id', (project_id, run_id)).fetchall()
        return tuple(ApprovalRecord(r[0], r[1], r[2], r[3], r[4], r[5], _dt(r[6]), r[7], _dt(r[8])) for r in rows)


class SQLiteStore:
    def __init__(self, path, busy_timeout_ms=5000):
        path = Path(path)
        if not path.is_absolute() or path.suffix != '.sqlite3':
            raise ContractError('invalid_database_path', 'path')
        self.path = path
        self._lock = threading.RLock()
        self._conn = None
        self._lockfile = self._acquire_owner_lock(path.with_name(path.name + '.lock'))
        try:
            self._conn = sqlite3.connect(str(path), isolation_level=None, timeout=busy_timeout_ms / 1000,
                                         check_same_thread=False)
            self._configure()
            self._epoch = self._migrate()
        except BaseException:
            if self._conn is not None:                 # a failed open must not leak the connection/file handle
                self._conn.close()
                self._conn = None
            self._release_owner_lock()
            raise

    # --- single owner process (OS lock held for the store's lifetime) ---
    @staticmethod
    def _acquire_owner_lock(lock_path):
        fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT, 0o600)
        try:
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        except OSError:
            os.close(fd)
            raise ContractError('store_locked', 'path') from None
        return fd

    def _release_owner_lock(self):
        if self._lockfile is not None:
            try:
                os.lseek(self._lockfile, 0, 0)
                msvcrt.locking(self._lockfile, msvcrt.LK_UNLCK, 1)
            finally:
                os.close(self._lockfile)
                self._lockfile = None

    def _configure(self):
        mode = self._conn.execute('PRAGMA journal_mode=WAL').fetchone()[0]
        if mode.lower() != 'wal':
            raise ContractError('wal_unavailable', 'path')
        self._conn.execute('PRAGMA synchronous=FULL')
        self._conn.execute('PRAGMA foreign_keys=ON')
        self._conn.execute('PRAGMA secure_delete=ON')               # deleted memory leaves no stale pages

    def _migrate(self):
        version = self._conn.execute('PRAGMA user_version').fetchone()[0]
        if version > SCHEMA_VERSION:
            raise ContractError('schema_too_new', 'user_version')
        if version == 0 and self._conn.execute("SELECT count(*) FROM sqlite_master WHERE type='table'").fetchone()[0]:
            raise ContractError('unknown_database', 'path')            # never adopt a foreign database
        for target in range(version + 1, SCHEMA_VERSION + 1):
            self._conn.execute('BEGIN IMMEDIATE')                       # each migration step is one transaction
            try:
                for stmt in (s for s in MIGRATIONS[target].split(';\n') if s.strip()):
                    self._conn.execute(stmt)
                if target in MIGRATION_STEPS:
                    MIGRATION_STEPS[target](self._conn)
                if target == 1:
                    self._conn.execute("INSERT INTO store_meta VALUES ('epoch',?)",
                                       ('epoch-' + os.urandom(8).hex(),))
                self._conn.execute('PRAGMA user_version=%d' % target)
                self._conn.execute('COMMIT')
            except BaseException:
                self._conn.execute('ROLLBACK')
                raise
        return self._conn.execute("SELECT value FROM store_meta WHERE key='epoch'").fetchone()[0]

    def close(self):
        with self._lock:
            if self._conn is not None:
                self._conn.close()
                self._conn = None
            self._release_owner_lock()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    @contextmanager
    def transaction(self):
        with self._lock:
            if self._conn is None:
                raise ContractError('store_closed', 'store')
            self._conn.execute('BEGIN IMMEDIATE')
            try:
                yield _Work(self._conn, True, self._epoch)
            except BaseException:
                self._conn.execute('ROLLBACK')
                raise
            self._conn.execute('COMMIT')

    @contextmanager
    def read(self):
        with self._lock:
            if self._conn is None:
                raise ContractError('store_closed', 'store')
            self._conn.execute('BEGIN')                        # one consistent snapshot for the whole read
            try:
                yield _Work(self._conn, False, self._epoch)
            finally:
                self._conn.execute('COMMIT')

    # --- trusted setup (composition root / tests; not reachable through commands) ---
    def register_project(self, project_id):
        check_id(project_id, 'project_id')
        with self.transaction() as tx:
            try:
                tx._c.execute("INSERT INTO project(id,state) VALUES (?,'DISCOVERY')", (project_id,))
            except sqlite3.IntegrityError:
                raise ContractError('duplicate_project', 'project_id') from None

    def register_contract(self, contract):
        """Record an owner-approved frozen contract (trusted path; recording the approval is the caller's duty)."""
        if not isinstance(contract, RunContract):
            raise ContractError('not_a_contract', 'contract')
        with self.transaction() as tx:
            if not tx.project_exists(contract.project_id):
                raise ContractError('unknown_project', 'project_id')
            tx._c.execute('INSERT OR IGNORE INTO approved_contract(contract_hash,project_id,contract_json) '
                          'VALUES (?,?,?)', (contract.hash, contract.project_id, _plain_json(contract.canonical())))
        return contract.hash

    def register_business_analysis(self, brd):
        """Record a BRD version (trusted path; the domain step that produced it is the caller's duty)."""
        with self.transaction() as tx:
            tx.put_business_analysis(brd)
        return brd.content_hash

    def register_intent_model(self, model):
        """Record an intent model snapshot (trusted path)."""
        with self.transaction() as tx:
            return tx.put_intent_model(model)

    def register_product_definition(self, prd):
        """Record a PRD version (trusted path; the domain step that produced it is the caller's duty)."""
        with self.transaction() as tx:
            tx.put_product_definition(prd)
        return prd.content_hash

    def register_adr(self, adr):
        """Record an ADR version (trusted path; the domain step that produced it is the caller's duty)."""
        with self.transaction() as tx:
            tx.put_adr(adr)
        return adr.content_hash

    def register_design(self, design):
        """Record a design version (trusted path; the domain step that produced it is the caller's duty)."""
        with self.transaction() as tx:
            tx.put_design(design)
        return design.content_hash

    def register_plan(self, plan):
        """Record a plan version (trusted path; the domain step that produced it is the caller's duty)."""
        with self.transaction() as tx:
            tx.put_plan(plan)
        return plan.content_hash

    def register_acceptance(self, acceptance):
        """Record an acceptance design version (trusted path; the domain step that produced it is the caller's duty)."""
        with self.transaction() as tx:
            tx.put_acceptance(acceptance)
        return acceptance.content_hash

    def register_baseline(self, entry):
        """Append an HG-02 freeze or HG-08 reopen (trusted path; the owner's decision is the caller's duty)."""
        with self.transaction() as tx:
            tx.append_baseline(entry)
        return entry.seq

    def register_requirement(self, requirement):
        """Record a requirement version (trusted path; the domain transition that produced it is the caller's duty)."""
        with self.transaction() as tx:
            tx.put_requirement(requirement)
        return requirement.content_hash

    def register_manifest(self, manifest):
        """Make an owner-approved manifest the active one of its kind (replacing makes older contracts stale)."""
        if not isinstance(manifest, Manifest):
            raise ContractError('not_a_manifest', 'manifest')
        with self.transaction() as tx:
            if not tx.project_exists(manifest.project_id):
                raise ContractError('unknown_project', 'project_id')
            tx._c.execute('INSERT INTO approved_manifest VALUES (?,?,?,?) ON CONFLICT(project_id,kind) DO UPDATE '
                          'SET manifest_hash=excluded.manifest_hash, entries_json=excluded.entries_json',
                          (manifest.project_id, manifest.kind.value, manifest.hash,
                           _plain_json([list(e) for e in manifest.entries])))
        return manifest.hash

    def claim_owner(self, sid):
        """Record the OS account (SID) that owns this store on first use; return the recorded owner. Later
        callers never replace it (an agent account cannot take ownership by running first afterwards)."""
        if not isinstance(sid, str) or not sid.startswith('S-1-') or len(sid) > 200:
            raise ContractError('invalid_sid', 'sid')
        with self.transaction() as tx:
            tx._c.execute("INSERT OR IGNORE INTO store_meta VALUES ('owner_sid',?)", (sid,))
            return tx._c.execute("SELECT value FROM store_meta WHERE key='owner_sid'").fetchone()[0]

    def project_ids(self):
        with self.read() as r:
            return tuple(row[0] for row in r._c.execute('SELECT id FROM project ORDER BY id'))

    def integrity_check(self):
        with self._lock:
            return (self._conn.execute('PRAGMA integrity_check').fetchone()[0],
                    self._conn.execute('PRAGMA foreign_key_check').fetchall())
