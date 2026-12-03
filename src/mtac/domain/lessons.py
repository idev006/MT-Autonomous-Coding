"""Lessons and verified promotion (WP-P04-06; blueprint §5 "lessons learned", "poisoning defense", "Learning means
verified records"; §8 SEC-15; INT-11; MEM-02; SEC-T15).

Pure rules, no I/O. The lesson store and the core lesson service apply them.

- **Candidates:** anyone may propose a lesson: the owner, the trusted core, or an agent (for its own project).
  A candidate is not memory: nothing reads it as a lesson until it is promoted.
  - RESTRICTED data never becomes a lesson. An agent's candidate is PUBLIC or INTERNAL.
  - **Screening at proposal** (`screen`): heuristic injection flags (instruction override, role marker,
    exfiltration request, tool request, hidden text, in English and Thai) and the outbound privacy check
    (credentials, local user paths, e-mail). A candidate with any finding is QUARANTINED at once (SEC-T15).
- **States:** PROPOSED → PROMOTED, QUARANTINED or REJECTED; QUARANTINED → REJECTED. A quarantined candidate is
  never promoted; PROMOTED and REJECTED are final.
- **Promotion** (`promote`) needs all of:
  - a trusted role: the owner or the trusted core. An agent never promotes, and agent text is never evidence;
  - evidence (`Evidence`), checked by the trusted side:
    - FINDING: a stored finding of the same project supported by class A or B;
    - KNOWLEDGE: a knowledge record of the same project that is trusted now (VERIFIED or APPROVED, and fresh);
    - VERIFICATION: a `verification:<id>` reference from the trusted core or the owner;
    - OWNER_APPROVAL: an approval reference, from the owner only;
  - a clean screen again at promotion time.
- **Result:** a LESSONS memory record whose `source_ref` is `lesson:<candidate id>`, with the candidate's exact
  text and data class, plus a `LessonPromotion` that binds the record to the candidate's content hash and the
  evidence. Candidate, events, promotion and record together are the provenance chain (MEM-02).
"""
from dataclasses import dataclass
from enum import Enum

from mtac.domain.common import (ActorKind, DataClass, DomainError, HEX64, canonical_hash, check_aware, check_id,
                                check_ref, check_text)
from mtac.domain.memory import AGENT_DATA, RETENTION, MemoryRecord, Scope
from mtac.domain.research import SourceClass
from mtac.domain.untrusted import check_outbound, flag_kinds

MAX_TEXT = 4000
TRUSTED_ROLES = (ActorKind.OWNER, ActorKind.SYSTEM)


class LessonState(Enum):
    PROPOSED = 'PROPOSED'
    PROMOTED = 'PROMOTED'
    QUARANTINED = 'QUARANTINED'
    REJECTED = 'REJECTED'


L = LessonState
EDGES = {
    L.PROPOSED: {L.PROMOTED, L.QUARANTINED, L.REJECTED},
    L.QUARANTINED: {L.REJECTED},
    L.PROMOTED: set(),
    L.REJECTED: set(),
}


class EvidenceKind(Enum):
    FINDING = 'FINDING'
    KNOWLEDGE = 'KNOWLEDGE'
    VERIFICATION = 'VERIFICATION'
    OWNER_APPROVAL = 'OWNER_APPROVAL'


@dataclass(frozen=True)
class Evidence:
    kind: EvidenceKind
    ref: str                     # finding id, knowledge record id, `verification:<id>`, or an approval reference

    def __post_init__(self):
        if not isinstance(self.kind, EvidenceKind):
            raise DomainError('invalid_evidence_kind', 'evidence.kind')
        if self.kind in (EvidenceKind.FINDING, EvidenceKind.KNOWLEDGE):
            check_id(self.ref, 'evidence.ref')
        else:
            check_ref(self.ref, 'evidence.ref')
        if self.kind is EvidenceKind.VERIFICATION and not self.ref.startswith('verification:'):
            raise DomainError('evidence_must_be_verification', 'evidence.ref')


@dataclass(frozen=True)
class LessonCandidate:
    project_id: str
    id: str
    text: str
    data_class: DataClass
    origin_kind: ActorKind       # who proposed it
    origin_id: str
    origin_ref: str              # where it came from, e.g. `run:<id>`, `finding:<id>`, `note:<memory id>`
    proposed_at: object          # aware datetime

    def __post_init__(self):
        check_id(self.project_id, 'lesson.project_id')
        check_id(self.id, 'lesson.id')
        check_text(self.text, 'lesson.text', MAX_TEXT)
        if not isinstance(self.data_class, DataClass):
            raise DomainError('invalid_data_class', 'lesson.data_class')
        if self.data_class is DataClass.RESTRICTED:
            raise DomainError('restricted_never_a_lesson', 'lesson.data_class')
        if not isinstance(self.origin_kind, ActorKind):
            raise DomainError('invalid_origin', 'lesson.origin_kind')
        if self.origin_kind is ActorKind.AGENT and self.data_class not in AGENT_DATA:
            raise DomainError('agent_data_class_denied', 'lesson.data_class')
        check_ref(self.origin_id, 'lesson.origin_id')
        check_ref(self.origin_ref, 'lesson.origin_ref')
        check_aware(self.proposed_at, 'lesson.proposed_at')

    @property
    def content_hash(self):
        return canonical_hash({'project_id': self.project_id, 'id': self.id, 'text': self.text,
                               'data_class': self.data_class.value, 'origin_kind': self.origin_kind.value,
                               'origin_id': self.origin_id, 'origin_ref': self.origin_ref,
                               'proposed_at': self.proposed_at.isoformat()})


@dataclass(frozen=True)
class LessonEvent:
    project_id: str
    candidate_id: str
    seq: int
    state: LessonState
    actor_kind: ActorKind
    actor_id: str
    at: object
    reason: str = None           # QUARANTINED and REJECTED: why
    evidence: Evidence = None    # PROMOTED: the evidence

    def __post_init__(self):
        if not isinstance(self.state, LessonState) or not isinstance(self.actor_kind, ActorKind):
            raise DomainError('invalid_event', 'lesson.event')
        if type(self.seq) is not int or self.seq < 1:
            raise DomainError('invalid_seq', 'lesson.event.seq')
        check_ref(self.actor_id, 'lesson.event.actor_id')
        check_aware(self.at, 'lesson.event.at')
        if self.reason is not None:
            check_ref(self.reason, 'lesson.event.reason')
        if self.state in (L.QUARANTINED, L.REJECTED) and self.reason is None:
            raise DomainError('reason_required', 'lesson.event.reason')
        if (self.state is L.PROMOTED) != isinstance(self.evidence, Evidence):
            raise DomainError('evidence_mismatch', 'lesson.event.evidence')


@dataclass(frozen=True)
class LessonPromotion:
    project_id: str
    candidate_id: str
    memory_record_id: str
    candidate_hash: str
    evidence: Evidence
    actor_kind: ActorKind
    actor_id: str
    promoted_at: object

    def __post_init__(self):
        check_id(self.project_id, 'promotion.project_id')
        check_id(self.candidate_id, 'promotion.candidate_id')
        check_id(self.memory_record_id, 'promotion.memory_record_id')
        if not isinstance(self.candidate_hash, str) or not HEX64.match(self.candidate_hash):
            raise DomainError('invalid_hash', 'promotion.candidate_hash')
        if not isinstance(self.evidence, Evidence):
            raise DomainError('evidence_required', 'promotion.evidence')
        if self.actor_kind not in TRUSTED_ROLES:
            raise DomainError('agent_cannot_promote', 'promotion.actor')
        if self.evidence.kind is EvidenceKind.OWNER_APPROVAL and self.actor_kind is not ActorKind.OWNER:
            raise DomainError('owner_approval_requires_owner', 'promotion.actor')
        check_ref(self.actor_id, 'promotion.actor_id')
        check_aware(self.promoted_at, 'promotion.promoted_at')


def screen(text):
    """Reasons to quarantine a lesson text: heuristic injection flags and the privacy check. Empty means clean."""
    reasons = ['flag:' + k.value for k in flag_kinds(text)]
    try:
        check_outbound(text, channel='lesson', max_len=MAX_TEXT)
    except DomainError as exc:
        reasons.append('privacy:' + exc.reason + (':' + exc.subject if exc.subject else ''))
    return tuple(reasons)


def check_proposer(candidate, *, actor_kind, actor_id, project_id):
    """The proposer is the candidate's origin and works in its project."""
    if not isinstance(candidate, LessonCandidate):
        raise DomainError('not_a_candidate', 'candidate')
    if candidate.origin_kind is not actor_kind or candidate.origin_id != actor_id:
        raise DomainError('origin_mismatch', 'lesson.origin')
    if candidate.project_id != check_id(project_id, 'project_id'):
        raise DomainError('cross_project_denied', 'lesson.project_id')
    return candidate


def initial_state(candidate):
    """PROPOSED, or QUARANTINED with the first screening reason."""
    reasons = screen(candidate.text)
    return (L.QUARANTINED, reasons[0]) if reasons else (L.PROPOSED, None)


def check_change(state, to, *, actor_kind):
    if to not in EDGES.get(state, set()):
        if state is L.QUARANTINED and to is L.PROMOTED:
            raise DomainError('quarantined_never_promoted', 'lesson.state')
        raise DomainError('undeclared_transition', state.value + '->' + getattr(to, 'value', str(to)))
    if actor_kind not in TRUSTED_ROLES:
        raise DomainError('agent_cannot_promote' if to is L.PROMOTED else 'trusted_role_required', 'actor')
    if to is L.REJECTED and actor_kind is not ActorKind.OWNER:
        raise DomainError('owner_required', 'lesson.reject')
    return to


def promote(candidate, state, *, actor_kind, actor_id, evidence, memory_id, now, support=None,
            knowledge_trusted=False, flagged=False, expires_at=None):
    """The LESSONS memory record and the promotion that binds it to the candidate and the evidence.
    `support` and `flagged` (FINDING) and `knowledge_trusted` (KNOWLEDGE) are computed by the trusted side for this
    project. A finding that cites flagged content is never lesson evidence (SEC-15)."""
    check_change(state, L.PROMOTED, actor_kind=actor_kind)
    if not isinstance(evidence, Evidence):
        raise DomainError('evidence_required', 'evidence')
    if evidence.kind is EvidenceKind.OWNER_APPROVAL and actor_kind is not ActorKind.OWNER:
        raise DomainError('owner_approval_requires_owner', 'evidence')
    if evidence.kind is EvidenceKind.FINDING and not (isinstance(support, SourceClass) and
                                                       support.at_least(SourceClass.B)):
        raise DomainError('finding_support_insufficient', 'evidence')
    if evidence.kind is EvidenceKind.FINDING and flagged is not False:
        raise DomainError('finding_cites_flagged_content', 'evidence')
    if evidence.kind is EvidenceKind.KNOWLEDGE and knowledge_trusted is not True:
        raise DomainError('knowledge_not_trusted', 'evidence')
    if screen(candidate.text):
        raise DomainError('malicious_content', 'lesson.text')
    check_aware(now, 'now')
    limit = RETENTION[Scope.LESSONS]
    expires = now + limit if expires_at is None else expires_at
    record = MemoryRecord(memory_id, Scope.LESSONS, candidate.project_id, candidate.text, candidate.data_class,
                          actor_kind, actor_id, now, expires,
                          approval_ref=evidence.ref if evidence.kind is EvidenceKind.OWNER_APPROVAL else None,
                          source_ref='lesson:' + candidate.id)
    promotion = LessonPromotion(candidate.project_id, candidate.id, memory_id, candidate.content_hash, evidence,
                                actor_kind, actor_id, now)
    return record, promotion


def check_lesson_record(record, candidate, promotion):
    """A LESSONS record is exactly the promoted candidate (the store checks this before writing it)."""
    if not isinstance(record, MemoryRecord) or record.scope is not Scope.LESSONS:
        raise DomainError('not_a_lesson', 'record')
    if not (record.project_id == candidate.project_id == promotion.project_id and
            promotion.candidate_id == candidate.id and promotion.memory_record_id == record.id and
            promotion.candidate_hash == candidate.content_hash and record.text == candidate.text and
            record.data_class is candidate.data_class and record.source_ref == 'lesson:' + candidate.id and
            record.author_kind is promotion.actor_kind and record.author_id == promotion.actor_id):
        raise DomainError('lesson_requires_promotion', 'record')
    return record

