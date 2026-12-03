"""In-memory reference implementation of StorePort (WP-P03-03). Copy-on-write under one lock: a transaction works
on a private copy and replaces the state only when the block exits normally, so state, events and receipts
commit together or not at all. Not durable: the SQLite store (WP-P03-04) is the durable implementation and must
pass the same contract tests."""
import copy
import threading
from contextlib import contextmanager

from mtac.domain.common import check_id
from mtac.domain.business import BusinessAnalysis
from mtac.domain.contract import RunContract
from mtac.domain.manifest import Manifest
from mtac.domain.requirement import Requirement
from mtac.domain.run import RunRecord
from mtac.ports.messages import ContractError, Event
from mtac.ports.store import ApprovalRecord, Receipt, ReceiptKey


class _State:
    def __init__(self):
        self.projects = {}          # project_id -> revision
        self.contracts = {}         # contract_hash -> RunContract (approved frozen contracts)
        self.manifests = {}         # (project_id, ManifestKind) -> Manifest (active approved manifest)
        self.requirements = {}      # (project_id, requirement_id) -> [Requirement], one per revision
        self.brds = {}              # (project_id, brd_id) -> [BusinessAnalysis], one per revision
        self.runs = {}              # (project_id, run_id) -> RunRecord
        self.receipts = {}          # ReceiptKey -> Receipt
        self.streams = {}           # stream_id -> [Event]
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
