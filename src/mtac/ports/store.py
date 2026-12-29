"""Trusted state store port (blueprint §7; MT-CP §3–4; specs/v060/persistence.sql).

The core changes state only inside one `transaction()`: state, durable events and the command receipt commit
together or not at all. WP-03 ships an in-memory reference implementation; WP-04 adds SQLite (WAL, FULL) behind
the same port, and both run the same contract tests.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol, runtime_checkable

from mtac.domain.common import HEX64, check_aware, check_id, check_ref
from mtac.ports.messages import ContractError, ResultStatus, check_topic, freeze_json


@dataclass(frozen=True)
class ReceiptKey:
    """specs/v060 command_receipt primary key: (project, principal, scope_key = topic, idempotency key)."""
    project_id: str
    principal: str
    scope_key: str
    idempotency_key: str

    def __post_init__(self):
        check_id(self.project_id, 'project_id')
        check_ref(self.principal, 'principal')
        check_topic(self.scope_key)
        if not isinstance(self.idempotency_key, str) or not 1 <= len(self.idempotency_key) <= 128:
            raise ContractError('invalid_idempotency_key', 'idempotency_key')


@dataclass(frozen=True)
class Receipt:
    key: ReceiptKey
    digest: str                      # canonical payload digest; same key + other digest is a conflict
    receipt_id: str
    status: ResultStatus
    result: object
    created_at: datetime

    def __post_init__(self):
        if not isinstance(self.key, ReceiptKey):
            raise ContractError('invalid_key', 'key')
        if not isinstance(self.digest, str) or not HEX64.match(self.digest):
            raise ContractError('invalid_hash', 'digest')
        check_ref(self.receipt_id, 'receipt_id')
        if self.status not in (ResultStatus.ACCEPTED, ResultStatus.SUCCEEDED):
            raise ContractError('receipt_status', 'status')     # only effects that happened are receipted
        object.__setattr__(self, 'result', freeze_json(self.result, 'result'))
        check_aware(self.created_at, 'created_at')


@dataclass(frozen=True)
class ApprovalRecord:
    """A human approval bound to exact parameters (SEC-12): run, contract, candidate, policy and expiry."""
    approval_id: str
    project_id: str
    run_id: str
    contract_hash: str
    candidate_sha: str
    policy_hash: str
    expires_at: datetime
    approver: str
    granted_at: datetime

    def __post_init__(self):
        check_ref(self.approval_id, 'approval_id')
        check_id(self.project_id, 'project_id')
        check_id(self.run_id, 'run_id')
        for name in ('contract_hash', 'policy_hash'):
            if not isinstance(getattr(self, name), str) or not HEX64.match(getattr(self, name)):
                raise ContractError('invalid_hash', name)
        if not isinstance(self.candidate_sha, str) or len(self.candidate_sha) != 40 or \
                any(c not in '0123456789abcdef' for c in self.candidate_sha):
            raise ContractError('invalid_sha', 'candidate_sha')
        check_aware(self.expires_at, 'expires_at')
        check_aware(self.granted_at, 'granted_at')
        check_ref(self.approver, 'approver')
        if self.expires_at <= self.granted_at:
            raise ContractError('expired_on_grant', 'expires_at')


def check_baseline_refs(tx, baseline):
    """A freeze may name only records the store holds: the intent snapshot and the current BRD and PRD versions."""
    if tx.intent_model(baseline.project_id, baseline.intent_hash) is None:
        raise ContractError('baseline_unknown_intent', 'baseline')
    for name, recs in (('brd', tx.business_analyses(baseline.project_id)),
                       ('prd', tx.product_definitions(baseline.project_id))):
        ref = getattr(baseline, name)
        if not any((r.id, r.version, r.content_hash) == (ref.id, ref.version, ref.content_hash) for r in recs):
            raise ContractError('baseline_unknown_' + name, 'baseline')


@runtime_checkable
class UnitOfWork(Protocol):
    def project_exists(self, project_id) -> bool: ...
    def project_revision(self, project_id) -> int: ...
    def set_project_revision(self, project_id, revision) -> None: ...
    def project_state(self, project_id): ...               # the stored ProjectState (§7; WP-P05-07)
    def set_project_state(self, project_id, state) -> None: ...  # set by the core's gated transition only
    def contract_project(self, contract_hash): ...          # project of an approved frozen contract, or None
    def contract(self, contract_hash): ...                  # the approved RunContract, or None
    def active_manifest(self, project_id, kind): ...        # the approved Manifest of this kind, or None
    def requirements(self, project_id) -> tuple: ...       # the current version of each requirement (TRACE-01)
    def put_requirement(self, requirement) -> None: ...    # append a version; revision must follow the last one
    def business_analyses(self, project_id) -> tuple: ...  # the current version of each BRD (INT-06)
    def put_business_analysis(self, brd) -> None: ...      # append a version; revision must follow the last one
    def intent_model(self, project_id, content_hash): ...  # the stored IntentModel snapshot, or None (WP-P05-02)
    def put_intent_model(self, model) -> str: ...           # write-once snapshot; returns its content hash
    def product_definitions(self, project_id) -> tuple: ... # the current version of each PRD (INT-07)
    def put_product_definition(self, prd) -> None: ...     # append a version; revision must follow the last one
    def adrs(self, project_id) -> tuple: ...               # the current version of each ADR (INT-07, WP-P05-03)
    def put_adr(self, adr) -> None: ...                    # append a version; revision must follow the last one
    def designs(self, project_id) -> tuple: ...            # the current version of each design (HG-03)
    def put_design(self, design) -> None: ...              # append a version; revision must follow the last one
    def plans(self, project_id) -> tuple: ...              # the current version of each plan (PLAN-01, WP-P05-04)
    def put_plan(self, plan) -> None: ...                  # append a version; revision must follow the last one
    def acceptance_designs(self, project_id) -> tuple: ... # the current version of each acceptance design (WP-P05-05)
    def put_acceptance(self, acceptance) -> None: ...      # append a version; revision must follow the last one
    def questions(self, project_id) -> tuple: ...          # interview questions, by id (INT-03, WP-P05-07b)
    def put_question(self, question) -> None: ...          # write-once
    def answers(self, project_id) -> tuple: ...            # owner answers, by question id
    def put_answer(self, answer) -> None: ...              # write-once; names a stored question and its topic/context
    def baselines(self, project_id) -> tuple: ...          # ordered HG-02 freezes and HG-08 reopens
    def active_baseline(self, project_id): ...             # the last entry if it is a freeze, else None
    def append_baseline(self, entry) -> None: ...          # seq must be the next one; a freeze names stored records
    def get_run(self, project_id, run_id): ...
    def put_run(self, run) -> None: ...
    def active_runs(self) -> tuple: ...
    def get_receipt(self, key): ...
    def put_receipt(self, receipt) -> None: ...
    def last_sequence(self, stream_id) -> int: ...
    def append_event(self, event) -> None: ...             # sequence must be last_sequence + 1 (no gaps)
    def events_after(self, stream_id, after, limit) -> tuple: ...
    def chain_rows(self, stream_id, from_seq=1) -> tuple: ...   # TD-013: stored ChainRows, current epoch, ascending
    def chain_anchor(self, stream_id, seq): ...            # stored entry_hash of entry `seq`; GENESIS for 0
    def put_evidence_manifest(self, manifest_hash, project_id, run_id, canonical, recorded_at) -> None: ...  # TD-016
    def evidence_manifests(self, project_id, run_id) -> tuple: ...   # ((hash, canonical dict), ...) in order
    def append_audit(self, entry) -> int: ...              # TD-014: one global chained, append-only audit
    def audit_chain(self) -> tuple: ...                    # every AuditRow, ascending
    def audit_for_project(self, project_id, limit) -> tuple: ...   # newest first, rows naming this project only
    def audit_unscoped_count(self) -> int: ...             # rows with no (valid) project
    def add_approval(self, approval) -> None: ...
    def approvals(self, project_id, run_id) -> tuple: ...


@runtime_checkable
class StorePort(Protocol):
    def transaction(self):
        """Context manager yielding a UnitOfWork; commits on normal exit, discards everything on exception."""

    def read(self):
        """Context manager yielding a read-only UnitOfWork over a consistent snapshot."""
