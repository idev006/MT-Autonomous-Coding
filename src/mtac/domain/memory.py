"""Scoped memory (WP-P04-05; blueprint §5 "Six memory scopes ... scoped access, no cross-project retrieval by
default, deletion/retention"; §8 data classes and retention; INT-10, MAC-008; MEM-01; SEC-14; ADV-09).

Pure rules, no I/O. The store and the core service apply them; the clock is passed in.

- **Scopes:**
  - ORGANIZATION: organization standards, the only scope shared across projects;
  - OWNER_PREFERENCES: needs a consent reference;
  - PROJECT_SSOT: approved project truth;
  - EXECUTION: run context, bound to one run;
  - RESEARCH;
  - LESSONS.
- **Who writes what** (`check_write`):
  - the owner writes ORGANIZATION (with an approval reference) and OWNER_PREFERENCES (with consent);
  - the trusted core (SYSTEM) writes PROJECT_SSOT (with an approval reference), RESEARCH (with a source
    reference) and EXECUTION;
  - an agent writes only EXECUTION notes of its own run, and those are marked untrusted;
  - nobody writes LESSONS here: lessons enter only through verified promotion (WP-P04-06).
- **Who reads what** (`visible`):
  - every read names one project and sees only that project's records, plus ORGANIZATION;
  - expired records are never returned;
  - an agent sees only PUBLIC or INTERNAL data, and only the EXECUTION notes of its own run.
- **Retention:** each scope has a maximum lifetime, from the §8 proposals:
  - EXECUTION: 30 days, like runtime logs;
  - RESEARCH, LESSONS and OWNER_PREFERENCES: 365 days, like verified evidence;
  - PROJECT_SSOT and ORGANIZATION: the project lifetime, so no maximum.

  §8 says a retention proposal needs approval. These values are the blueprint's proposals and apply to
  synthetic data only until the owner approves them.
- **Deletion:** the owner deletes on request; the trusted core deletes only expired records. A hold blocks both
  (§8: "holds override deletion"). Agents never delete.
"""
from dataclasses import dataclass
from datetime import timedelta
from enum import Enum

from mtac.domain.common import (ActorKind, DataClass, DomainError, canonical_hash, check_aware, check_id, check_ref,
                                check_text)

MAX_TEXT = 20000


class Scope(Enum):
    ORGANIZATION = 'ORGANIZATION'
    OWNER_PREFERENCES = 'OWNER_PREFERENCES'
    PROJECT_SSOT = 'PROJECT_SSOT'
    EXECUTION = 'EXECUTION'
    RESEARCH = 'RESEARCH'
    LESSONS = 'LESSONS'


SHARED_SCOPES = (Scope.ORGANIZATION,)                   # readable from every project; nothing else is
RETENTION = {                                          # maximum lifetime; None = project lifetime (§8 proposals)
    Scope.ORGANIZATION: None,
    Scope.OWNER_PREFERENCES: timedelta(days=365),
    Scope.PROJECT_SSOT: None,
    Scope.EXECUTION: timedelta(days=30),
    Scope.RESEARCH: timedelta(days=365),
    Scope.LESSONS: timedelta(days=365),
}
WRITERS = {                                            # who may write a scope (an agent: own-run EXECUTION only)
    Scope.ORGANIZATION: (ActorKind.OWNER,),
    Scope.OWNER_PREFERENCES: (ActorKind.OWNER,),
    Scope.PROJECT_SSOT: (ActorKind.SYSTEM,),
    Scope.EXECUTION: (ActorKind.SYSTEM, ActorKind.AGENT),
    Scope.RESEARCH: (ActorKind.SYSTEM,),
    Scope.LESSONS: (),                                 # verified promotion only (WP-P04-06)
}
AGENT_DATA = (DataClass.PUBLIC, DataClass.INTERNAL)


class Reader(Enum):
    TRUSTED = 'TRUSTED'          # the trusted core, or an authenticated scoped reader of the project
    AGENT = 'AGENT'              # an untrusted agent, bound to one project and one run


class DeletionReason(Enum):
    OWNER_REQUEST = 'OWNER_REQUEST'
    RETENTION_EXPIRED = 'RETENTION_EXPIRED'


@dataclass(frozen=True)
class MemoryRecord:
    id: str
    scope: Scope
    project_id: str              # None exactly for ORGANIZATION
    text: str
    data_class: DataClass
    author_kind: ActorKind
    author_id: str
    created_at: object           # aware datetime
    expires_at: object = None    # aware datetime; required where the scope has a maximum lifetime
    run_id: str = None           # EXECUTION only, required there
    consent_ref: str = None      # OWNER_PREFERENCES
    approval_ref: str = None     # ORGANIZATION, PROJECT_SSOT
    source_ref: str = None       # RESEARCH

    def __post_init__(self):
        check_id(self.id, 'memory.id')
        if not isinstance(self.scope, Scope):
            raise DomainError('invalid_scope', 'memory.scope')
        if (self.scope is Scope.ORGANIZATION) != (self.project_id is None):
            raise DomainError('organization_scope_has_no_project' if self.project_id is not None
                              else 'project_required', 'memory.project_id')
        if self.project_id is not None:
            check_id(self.project_id, 'memory.project_id')
        check_text(self.text, 'memory.text', MAX_TEXT)
        if not isinstance(self.data_class, DataClass):
            raise DomainError('invalid_data_class', 'memory.data_class')
        if not isinstance(self.author_kind, ActorKind):
            raise DomainError('invalid_author', 'memory.author_kind')
        check_ref(self.author_id, 'memory.author_id')
        check_aware(self.created_at, 'memory.created_at')
        limit = RETENTION[self.scope]
        if self.expires_at is None:
            if limit is not None:
                raise DomainError('expiry_required', 'memory.expires_at')
        else:
            check_aware(self.expires_at, 'memory.expires_at')
            if self.expires_at <= self.created_at:
                raise DomainError('expires_before_created', 'memory.expires_at')
            if limit is not None and self.expires_at - self.created_at > limit:
                raise DomainError('retention_exceeded', 'memory.expires_at')
        if (self.scope is Scope.EXECUTION) != (self.run_id is not None):
            raise DomainError('run_scope_mismatch', 'memory.run_id')
        if self.run_id is not None:
            check_id(self.run_id, 'memory.run_id')
        for value, kind in ((self.consent_ref, 'memory.consent_ref'), (self.approval_ref, 'memory.approval_ref'),
                            (self.source_ref, 'memory.source_ref')):
            if value is not None:
                check_ref(value, kind)
        if self.scope is Scope.OWNER_PREFERENCES and self.consent_ref is None:
            raise DomainError('consent_required', 'memory.consent_ref')
        if self.scope in (Scope.ORGANIZATION, Scope.PROJECT_SSOT) and self.approval_ref is None:
            raise DomainError('approval_required', 'memory.approval_ref')
        if self.scope is Scope.RESEARCH and self.source_ref is None:
            raise DomainError('source_required', 'memory.source_ref')

    @property
    def trusted(self):
        """Written by the owner or the trusted core. An agent's note is never trusted."""
        return self.author_kind is not ActorKind.AGENT

    @property
    def content_hash(self):
        return canonical_hash({
            'id': self.id, 'scope': self.scope.value, 'project_id': self.project_id, 'text': self.text,
            'data_class': self.data_class.value, 'author_kind': self.author_kind.value, 'author_id': self.author_id,
            'created_at': self.created_at.isoformat(),
            'expires_at': self.expires_at.isoformat() if self.expires_at else None, 'run_id': self.run_id,
            'consent_ref': self.consent_ref, 'approval_ref': self.approval_ref, 'source_ref': self.source_ref})

    def expired(self, now):
        check_aware(now, 'now')
        return self.expires_at is not None and now >= self.expires_at


def check_write(record, *, actor_kind, actor_id, project_id, run_id=None):
    """The actor may write this record into this project (and, for an agent, this run)."""
    if not isinstance(record, MemoryRecord):
        raise DomainError('not_a_record', 'record')
    if not isinstance(actor_kind, ActorKind):
        raise DomainError('invalid_actor', 'actor')
    if actor_kind not in WRITERS[record.scope]:
        raise DomainError('lessons_require_promotion' if record.scope is Scope.LESSONS else 'scope_write_denied',
                          record.scope.value)
    if record.author_kind is not actor_kind or record.author_id != actor_id:
        raise DomainError('author_mismatch', 'memory.author')
    check_id(project_id, 'project_id')
    if record.project_id is not None and record.project_id != project_id:
        raise DomainError('cross_project_denied', 'memory.project_id')
    if actor_kind is ActorKind.AGENT:
        check_id(run_id, 'run_id')
        if record.run_id != run_id:
            raise DomainError('other_run_denied', 'memory.run_id')
        if record.data_class not in AGENT_DATA:
            raise DomainError('agent_data_class_denied', 'memory.data_class')
    return record


def visible(record, *, reader, project_id, now, run_id=None):
    """Whether a reader acting in `project_id` (an agent: in run `run_id`) may see the record now."""
    if not isinstance(reader, Reader):
        raise DomainError('invalid_reader', 'reader')
    check_id(project_id, 'project_id')
    if record.expired(now):
        return False
    if record.project_id != project_id and record.scope not in SHARED_SCOPES:
        return False
    if reader is Reader.AGENT:
        if record.data_class not in AGENT_DATA:
            return False
        if record.scope is Scope.EXECUTION and (run_id is None or record.run_id != run_id):
            return False
    return True


def check_delete(record, *, actor_kind, reason, now, hold_ref=None):
    """Owner request, or the trusted core removing an expired record. A hold blocks every deletion."""
    if not isinstance(reason, DeletionReason):
        raise DomainError('invalid_reason', 'reason')
    if hold_ref is not None:
        raise DomainError('record_on_hold', 'memory.hold')
    if reason is DeletionReason.OWNER_REQUEST:
        if actor_kind is not ActorKind.OWNER:
            raise DomainError('owner_required', 'memory.delete')
    elif actor_kind is not ActorKind.SYSTEM:
        raise DomainError('system_required', 'memory.retention')
    elif not record.expired(now):
        raise DomainError('not_expired', 'memory.expires_at')
    return True
