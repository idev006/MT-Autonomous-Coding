"""In-memory reference implementation of StorePort (WP-P03-03). Copy-on-write under one lock: a transaction works
on a private copy and replaces the state only when the block exits normally, so state, events and receipts
commit together or not at all. Not durable: the SQLite store (WP-P03-04) is the durable implementation and must
pass the same contract tests."""
import copy
import json
import threading
from contextlib import contextmanager

from mtac.domain.audit import AuditEntry, AuditRow, audit_hash
from mtac.domain.chain import GENESIS, ChainRow, chain_timestamp, link
from mtac.domain.common import canonical_hash, check_id
from mtac.domain.architecture import Adr, Design
from mtac.domain.baseline import BaselineReopen, RequirementBaseline
from mtac.domain.business import BusinessAnalysis
from mtac.domain.contract import RunContract
from mtac.domain.intent import IntentModel
from mtac.domain.interview import Answer, Question
from mtac.domain.manifest import Manifest
from mtac.domain.plan import Plan
from mtac.domain.project import ProjectState
from mtac.domain.acceptance import AcceptanceDesign
from mtac.domain.product import ProductDefinition
from mtac.domain.requirement import Requirement
from mtac.domain.run import RunRecord
from mtac.ports.messages import ContractError, Event, thaw_json
from mtac.ports.store import ApprovalRecord, Receipt, ReceiptKey, check_baseline_refs


EPOCH = 'memory'                # the in-memory store has one epoch


class _State:
    def __init__(self):
        self.projects = {}          # project_id -> revision
        self.project_states = {}    # project_id -> ProjectState (absent: DISCOVERY, as registered)
        self.contracts = {}         # contract_hash -> RunContract (approved frozen contracts)
        self.manifests = {}         # (project_id, ManifestKind) -> Manifest (active approved manifest)
        self.requirements = {}      # (project_id, requirement_id) -> [Requirement], one per revision
        self.brds = {}              # (project_id, brd_id) -> [BusinessAnalysis], one per revision
        self.intents = {}           # (project_id, content_hash) -> IntentModel (write-once snapshots)
        self.prds = {}              # (project_id, prd_id) -> [ProductDefinition], one per revision
        self.adrs = {}              # (project_id, adr_id) -> [Adr], one per revision
        self.designs = {}           # (project_id, design_id) -> [Design], one per revision
        self.plans = {}             # (project_id, plan_id) -> [Plan], one per revision
        self.acceptance = {}        # (project_id, acceptance_id) -> [AcceptanceDesign], one per revision
        self.baselines = {}         # project_id -> [RequirementBaseline | BaselineReopen], ordered by seq
        self.questions = {}         # (project_id, question_id) -> Question (write-once)
        self.answers = {}           # (project_id, question_id) -> Answer (write-once, one per question)
        self.runs = {}              # (project_id, run_id) -> RunRecord
        self.receipts = {}          # ReceiptKey -> Receipt
        self.streams = {}           # stream_id -> [Event]
        self.manifests_ev = {}      # manifest_hash -> (order, project, run, canonical) (TD-016)
        self.audit = {}             # seq -> AuditRow (TD-014)
        self.chain = {}             # stream_id -> [ChainRow] (TD-013; same hashing as the SQLite store)
        self.approvals = {}         # (project_id, run_id) -> [ApprovalRecord]


class _Work:
    def __init__(self, state, writable):
        self._s, self._w = state, writable

    def _write(self):
        if not self._w:
            raise ContractError('read_only', 'store')

    def project_exists(self, project_id):
        return project_id in self._s.projects

    def project_revision(self, project_id):
        if project_id not in self._s.projects:
            raise ContractError('unknown_project', 'project_id')
        return self._s.projects[project_id]

    def set_project_revision(self, project_id, revision):
        self._write()
        if self._s.projects.get(project_id) is None or revision != self._s.projects[project_id] + 1:
            raise ContractError('revision_not_monotonic', 'project_id')
        self._s.projects[project_id] = revision

    def project_state(self, project_id):
        if project_id not in self._s.projects:
            raise ContractError('unknown_project', 'project_id')
        return self._s.project_states.get(project_id, ProjectState.DISCOVERY)

    def set_project_state(self, project_id, state):
        self._write()
        if project_id not in self._s.projects:
            raise ContractError('unknown_project', 'project_id')
        if not isinstance(state, ProjectState):
            raise ContractError('invalid_state', 'project.state')
        self._s.project_states[project_id] = state

    def contract_project(self, contract_hash):
        c = self._s.contracts.get(contract_hash)
        return c.project_id if c else None

    def contract(self, contract_hash):
        return self._s.contracts.get(contract_hash)

    def active_manifest(self, project_id, kind):
        return self._s.manifests.get((project_id, kind))

    def requirements(self, project_id):
        return tuple(v[-1] for (p, _), v in sorted(self._s.requirements.items()) if p == project_id)

    def put_requirement(self, req):
        self._write()
        if not isinstance(req, Requirement):
            raise ContractError('not_a_requirement', 'requirement')
        if req.project_id not in self._s.projects:
            raise ContractError('unknown_project', 'project_id')
        versions = self._s.requirements.setdefault((req.project_id, req.id), [])
        if versions and req.revision != versions[-1].revision + 1:
            raise ContractError('requirement_write_rejected', 'requirement')
        versions.append(req)

    def business_analyses(self, project_id):
        return tuple(v[-1] for (p, _), v in sorted(self._s.brds.items()) if p == project_id)

    def put_business_analysis(self, brd):
        self._write()
        if not isinstance(brd, BusinessAnalysis):
            raise ContractError('not_a_brd', 'brd')
        if brd.project_id not in self._s.projects:
            raise ContractError('unknown_project', 'project_id')
        versions = self._s.brds.setdefault((brd.project_id, brd.id), [])
        if versions and brd.revision != versions[-1].revision + 1:
            raise ContractError('brd_write_rejected', 'brd')
        versions.append(brd)

    def intent_model(self, project_id, content_hash):
        return self._s.intents.get((project_id, content_hash))

    def put_intent_model(self, model):
        self._write()
        if not isinstance(model, IntentModel):
            raise ContractError('not_an_intent_model', 'intent')
        if model.project_id not in self._s.projects:
            raise ContractError('unknown_project', 'project_id')
        digest = model.content_hash
        self._s.intents.setdefault((model.project_id, digest), model)
        return digest

    def product_definitions(self, project_id):
        return tuple(v[-1] for (p, _), v in sorted(self._s.prds.items()) if p == project_id)

    def put_product_definition(self, prd):
        self._write()
        if not isinstance(prd, ProductDefinition):
            raise ContractError('not_a_prd', 'prd')
        if prd.project_id not in self._s.projects:
            raise ContractError('unknown_project', 'project_id')
        versions = self._s.prds.setdefault((prd.project_id, prd.id), [])
        if versions and prd.revision != versions[-1].revision + 1:
            raise ContractError('prd_write_rejected', 'prd')
        versions.append(prd)

    def adrs(self, project_id):
        return tuple(v[-1] for (p, _), v in sorted(self._s.adrs.items()) if p == project_id)

    def put_adr(self, rec):
        self._write()
        if not isinstance(rec, Adr):
            raise ContractError('not_an_adr', 'adr')
        if rec.project_id not in self._s.projects:
            raise ContractError('unknown_project', 'project_id')
        versions = self._s.adrs.setdefault((rec.project_id, rec.id), [])
        if versions and rec.revision != versions[-1].revision + 1:
            raise ContractError('adr_write_rejected', 'adr')
        versions.append(rec)

    def designs(self, project_id):
        return tuple(v[-1] for (p, _), v in sorted(self._s.designs.items()) if p == project_id)

    def put_design(self, rec):
        self._write()
        if not isinstance(rec, Design):
            raise ContractError('not_a_design', 'design')
        if rec.project_id not in self._s.projects:
            raise ContractError('unknown_project', 'project_id')
        versions = self._s.designs.setdefault((rec.project_id, rec.id), [])
        if versions and rec.revision != versions[-1].revision + 1:
            raise ContractError('design_write_rejected', 'design')
        versions.append(rec)

    def plans(self, project_id):
        return tuple(v[-1] for (p, _), v in sorted(self._s.plans.items()) if p == project_id)

    def put_plan(self, rec):
        self._write()
        if not isinstance(rec, Plan):
            raise ContractError('not_a_plan', 'plan')
        if rec.project_id not in self._s.projects:
            raise ContractError('unknown_project', 'project_id')
        versions = self._s.plans.setdefault((rec.project_id, rec.id), [])
        if versions and rec.revision != versions[-1].revision + 1:
            raise ContractError('plan_write_rejected', 'plan')
        versions.append(rec)

    def acceptance_designs(self, project_id):
        return tuple(v[-1] for (p, _), v in sorted(self._s.acceptance.items()) if p == project_id)

    def put_acceptance(self, rec):
        self._write()
        if not isinstance(rec, AcceptanceDesign):
            raise ContractError('not_an_acceptance_design', 'acceptance')
        if rec.project_id not in self._s.projects:
            raise ContractError('unknown_project', 'project_id')
        versions = self._s.acceptance.setdefault((rec.project_id, rec.id), [])
        if versions and rec.revision != versions[-1].revision + 1:
            raise ContractError('acceptance_write_rejected', 'acceptance')
        versions.append(rec)

    def questions(self, project_id):
        return tuple(q for (p, _), q in sorted(self._s.questions.items()) if p == project_id)

    def put_question(self, q):
        self._write()
        if not isinstance(q, Question):
            raise ContractError('not_a_question', 'question')
        if q.project_id not in self._s.projects:
            raise ContractError('unknown_project', 'project_id')
        if (q.project_id, q.id) in self._s.questions:
            raise ContractError('question_write_rejected', 'question')
        self._s.questions[(q.project_id, q.id)] = q

    def answers(self, project_id):
        return tuple(a for (p, _), a in sorted(self._s.answers.items()) if p == project_id)

    def put_answer(self, a):
        self._write()
        if not isinstance(a, Answer):
            raise ContractError('not_an_answer', 'answer')
        q = self._s.questions.get((a.project_id, a.question_id))
        if q is None or (q.topic, q.context_hash) != (a.topic, a.context_hash) or \
                (a.project_id, a.question_id) in self._s.answers:
            raise ContractError('answer_write_rejected', 'answer')
        self._s.answers[(a.project_id, a.question_id)] = a

    def baselines(self, project_id):
        return tuple(self._s.baselines.get(project_id, ()))

    def active_baseline(self, project_id):
        history = self.baselines(project_id)
        return history[-1] if history and isinstance(history[-1], RequirementBaseline) else None

    def append_baseline(self, entry):
        self._write()
        if not isinstance(entry, (RequirementBaseline, BaselineReopen)):
            raise ContractError('not_a_baseline_entry', 'baseline')
        if entry.project_id not in self._s.projects:
            raise ContractError('unknown_project', 'project_id')
        history = self._s.baselines.get(entry.project_id, [])
        if entry.seq != len(history) + 1:
            raise ContractError('baseline_write_rejected', 'baseline')
        if isinstance(entry, RequirementBaseline):
            check_baseline_refs(self, entry)
        elif self.active_baseline(entry.project_id) is None or \
                self.active_baseline(entry.project_id).seq != entry.reopens:
            raise ContractError('baseline_write_rejected', 'baseline')
        self._s.baselines.setdefault(entry.project_id, []).append(entry)

    def get_run(self, project_id, run_id):
        return self._s.runs.get((project_id, run_id))

    def put_run(self, run):
        self._write()
        if not isinstance(run, RunRecord):
            raise ContractError('not_a_run', 'run')
        old = self._s.runs.get((run.project_id, run.run_id))
        if old is None and run.revision != 1 or old is not None and (run.revision != old.revision + 1
                                                                     or run.contract_hash != old.contract_hash):
            raise ContractError('run_write_rejected', 'run')
        self._s.runs[(run.project_id, run.run_id)] = run

    def active_runs(self):
        return tuple(r for r in self._s.runs.values() if r.active)

    def get_receipt(self, key):
        return self._s.receipts.get(key)

    def put_receipt(self, receipt):
        self._write()
        if not isinstance(receipt, Receipt) or receipt.key in self._s.receipts:
            raise ContractError('receipt_exists', 'receipt')
        self._s.receipts[receipt.key] = receipt

    def last_sequence(self, stream_id):
        events = self._s.streams.get(stream_id, [])
        return events[-1].sequence if events else 0

    def append_event(self, event):
        self._write()
        if not isinstance(event, Event) or not event.durable:
            raise ContractError('not_a_durable_event', 'event')
        if event.sequence != self.last_sequence(event.stream_id) + 1:
            raise ContractError('sequence_gap', 'sequence')
        if any(e.event_id == event.event_id for evs in self._s.streams.values() for e in evs):
            raise ContractError('duplicate_event', 'event_id')
        self._s.streams.setdefault(event.stream_id, []).append(event)
        prev = self.chain_anchor(event.stream_id, event.sequence - 1)
        fields = [event.project_id, event.stream_id, EPOCH, event.sequence, event.event_id, event.topic,
                  event.schema_version, thaw_json(event.payload), event.source, event.correlation_id,
                  event.causation_id, chain_timestamp(event.timestamp), event.run_id, event.task_id, event.attempt_id]
        self._s.chain.setdefault(event.stream_id, []).append(ChainRow(*fields, prev, link(prev, fields)))

    def put_evidence_manifest(self, manifest_hash, project_id, run_id, canonical, recorded_at):
        self._write()
        if canonical_hash(canonical) != manifest_hash:
            raise ContractError('manifest_hash_mismatch', 'manifest_hash')
        if manifest_hash in self._s.manifests_ev:
            raise ContractError('manifest_exists', 'manifest_hash')
        self._s.manifests_ev[manifest_hash] = (len(self._s.manifests_ev), project_id, run_id,
                                               json.loads(json.dumps(canonical)))

    def evidence_manifests(self, project_id, run_id):
        rows = sorted(self._s.manifests_ev.items(), key=lambda kv: kv[1][0])
        return tuple((h, v[3]) for h, v in rows if v[1] == project_id and v[2] == run_id)

    def append_audit(self, entry):
        self._write()
        if not isinstance(entry, AuditEntry):
            raise ContractError('not_an_audit_entry', 'entry')
        last = self._s.audit.get(len(self._s.audit))
        seq, prev = (last.seq + 1, last.entry_hash) if last else (1, GENESIS)
        self._s.audit[seq] = AuditRow(seq, entry, prev, audit_hash(prev, seq, entry))
        return seq

    def audit_chain(self):
        return tuple(self._s.audit[k] for k in sorted(self._s.audit))

    def audit_for_project(self, project_id, limit):
        return tuple(r for r in reversed(self.audit_chain()) if r.entry.requested_project == project_id)[:limit]

    def audit_unscoped_count(self):
        return sum(1 for r in self._s.audit.values() if r.entry.requested_project is None)

    def chain_anchor(self, stream_id, seq):
        if seq == 0:
            return GENESIS
        rows = [c for c in self._s.chain.get(stream_id, []) if c.seq == seq]
        return rows[0].entry_hash if rows else None

    def chain_rows(self, stream_id, from_seq=1):
        return tuple(c for c in self._s.chain.get(stream_id, []) if c.seq >= from_seq)

    def events_after(self, stream_id, after, limit):
        return tuple(e for e in self._s.streams.get(stream_id, []) if e.sequence > after)[:limit]

    def add_approval(self, approval):
        self._write()
        if not isinstance(approval, ApprovalRecord):
            raise ContractError('not_an_approval', 'approval')
        if (approval.project_id, approval.run_id) not in self._s.runs or any(
                a.approval_id == approval.approval_id for lst in self._s.approvals.values() for a in lst):
            raise ContractError('approval_rejected', 'approval')
        self._s.approvals.setdefault((approval.project_id, approval.run_id), []).append(approval)

    def approvals(self, project_id, run_id):
        return tuple(self._s.approvals.get((project_id, run_id), ()))


class MemoryStore:
    def __init__(self):
        self._state = _State()
        self._lock = threading.RLock()
        self._owner = None

    @contextmanager
    def transaction(self):
        with self._lock:
            draft = copy.copy(self._state)
            for name in vars(draft):                  # shallow-copy each table; records are immutable
                setattr(draft, name, {k: (list(v) if isinstance(v, list) else v)
                                      for k, v in getattr(self._state, name).items()})
            yield _Work(draft, True)
            self._state = draft                        # only reached when the block did not raise

    @contextmanager
    def read(self):
        with self._lock:
            yield _Work(self._state, False)

    # --- trusted setup (composition root / tests; not reachable through commands) ---
    def register_project(self, project_id):
        check_id(project_id, 'project_id')
        with self.transaction() as tx:
            if tx.project_exists(project_id):
                raise ContractError('duplicate_project', 'project_id')
            tx._s.projects[project_id] = 0

    def register_contract(self, contract):
        """Record an owner-approved frozen contract (trusted path; recording the approval is the caller's duty)."""
        if not isinstance(contract, RunContract):
            raise ContractError('not_a_contract', 'contract')
        with self.transaction() as tx:
            if not tx.project_exists(contract.project_id):
                raise ContractError('unknown_project', 'project_id')
            tx._s.contracts[contract.hash] = contract
        return contract.hash

    def claim_owner(self, sid):
        if not isinstance(sid, str) or not sid.startswith('S-1-'):
            raise ContractError('invalid_sid', 'sid')
        with self._lock:
            self._owner = self._owner or sid
            return self._owner

    def project_ids(self):
        with self.read() as r:
            return tuple(sorted(r._s.projects))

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
            tx._s.manifests[(manifest.project_id, manifest.kind)] = manifest
        return manifest.hash


def deep_copy_for_tests(store):
    """Snapshot of the whole state (tests compare before/after to prove nothing changed). Records are immutable,
    so copying each table (and each list) is a complete snapshot."""
    with store.read() as r:
        return {name: {k: (tuple(v) if isinstance(v, list) else v) for k, v in table.items()}
                for name, table in vars(r._s).items()}


__all__ = ['MemoryStore', 'ReceiptKey', 'deep_copy_for_tests']
