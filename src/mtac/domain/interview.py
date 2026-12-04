"""INT-03 adaptive interview (blueprint §5): ask only material questions, never repeat one unchanged.

- Q0 legal/security/data and Q1 business outcome are mandatory; no limit can drop them.
- Q2 costly/irreversible architecture questions must offer options.
- Q3 reversible preferences use an authorized default when one exists.
- Q4 technical details go to research, not to the owner.
- A question already answered in the same context (topic + context hash) is suppressed; a changed
  context may ask again. Questions sharing a topic and context are grouped into one.
- Unanswered asked questions block only the requirements they concern; independent work continues.
"""
from dataclasses import dataclass
from enum import Enum

from mtac.domain.common import (HEX64, Actor, ActorKind, DomainError, check_id, check_ref, check_same_project,
                                check_text)
from mtac.domain.requirement import RequirementState as R


class Tier(Enum):
    Q0 = 0      # legal / security / data — mandatory
    Q1 = 1      # business outcome — mandatory before baseline
    Q2 = 2      # costly or irreversible architecture — needs options
    Q3 = 3      # reversible preference — authorized default allowed
    Q4 = 4      # technical detail — research independently


MANDATORY = (Tier.Q0, Tier.Q1)
BLOCKING = (Tier.Q0, Tier.Q1, Tier.Q2)


@dataclass(frozen=True)
class Question:
    project_id: str
    id: str
    tier: Tier
    topic: str                       # stable key of what is being decided, e.g. 'data.retention'
    text: str
    context_hash: str                # hash of the facts the question depends on when generated
    requirement_ids: tuple = ()
    options: tuple = ()

    def __post_init__(self):
        check_id(self.project_id, 'question.project_id')
        check_id(self.id, 'question.id')
        if not isinstance(self.tier, Tier):
            raise DomainError('invalid_tier', 'question.tier')
        check_ref(self.topic, 'question.topic')
        check_text(self.text, 'question.text', 4000)
        if not isinstance(self.context_hash, str) or not HEX64.match(self.context_hash):
            raise DomainError('invalid_hash', 'question.context_hash')
        for r in self.requirement_ids:
            check_id(r, 'question.requirement_ids')
        if self.tier is Tier.Q2 and len(self.options) < 2:
            raise DomainError('architecture_question_needs_options', 'question.options')


@dataclass(frozen=True)
class Answer:
    project_id: str
    question_id: str
    topic: str
    context_hash: str
    value: str
    answered_by: Actor
    ref: str

    def __post_init__(self):
        check_text(self.value, 'answer.value', 8000)
        check_ref(self.ref, 'answer.ref')
        if not isinstance(self.answered_by, Actor) or self.answered_by.kind is not ActorKind.OWNER:
            raise DomainError('owner_required', 'answer')           # an agent cannot answer its own question


@dataclass(frozen=True)
class AuthorizedDefault:
    topic: str
    value: str
    delegation_ref: str


@dataclass(frozen=True)
class InterviewPlan:
    ask: tuple                       # grouped questions for the owner, most critical tier first
    research: tuple                  # Q4: researched, not asked
    defaults_applied: tuple          # (question, AuthorizedDefault)
    suppressed_repeats: tuple        # already answered in the same context
    deferred: tuple                  # optional (Q2/Q3) beyond the limit
    groups: tuple                    # (asked question id, all merged question ids)
    blocked_requirements: frozenset  # requirements waiting on an asked Q0–Q2 question


def plan(project_id, questions, answers=(), defaults=(), max_optional=None):
    for q in questions:
        check_same_project(q.project_id, project_id, 'question')
    for a in answers:
        check_same_project(a.project_id, project_id, 'answer')
    answered = {(a.topic, a.context_hash) for a in answers}
    default_for = {d.topic: d for d in defaults}
    ask, research, applied, suppressed, deferred = [], [], [], [], []
    merged, blocked = {}, set()
    for q in sorted(questions, key=lambda q: (q.tier.value, q.topic, q.id)):
        key = (q.topic, q.context_hash)
        if key in answered:
            suppressed.append(q)
        elif q.tier is Tier.Q4:
            research.append(q)
        elif q.tier is Tier.Q3 and q.topic in default_for:
            applied.append((q, default_for[q.topic]))
        elif key in merged:                                   # same decision, asked once
            merged[key][1].append(q)
        else:
            merged[key] = (q, [q])
    optional_used = 0
    groups = []
    for head, members in merged.values():
        if head.tier not in MANDATORY and max_optional is not None and optional_used >= max_optional:
            deferred.extend(members)
            for m in members:
                if m.tier in BLOCKING:
                    blocked.update(m.requirement_ids)
            continue
        if head.tier not in MANDATORY:
            optional_used += 1
        ask.append(head)
        groups.append((head.id, tuple(m.id for m in members)))
        for m in members:
            if m.tier in BLOCKING:
                blocked.update(m.requirement_ids)
    return InterviewPlan(tuple(ask), tuple(research), tuple(applied), tuple(suppressed), tuple(deferred),
                         tuple(groups), frozenset(blocked))


@dataclass(frozen=True)
class BaselineReport:
    ready: bool
    reasons: tuple


def baseline_readiness(project_id, requirements, questions, answers, conflicts=()):
    """HG-02 precondition: business outcome answered, no open Q0/Q1, no unresolved conflict,
    and every live requirement APPROVED (§5 'validate summary ... before approval')."""
    reasons = []
    answered = {(a.topic, a.context_hash) for a in answers}
    open_mandatory = [q.id for q in questions if q.tier in MANDATORY and (q.topic, q.context_hash) not in answered]
    if open_mandatory:
        reasons.append('open_mandatory_questions:' + ','.join(sorted(open_mandatory)))
    q_by_topic = {(q.topic, q.context_hash): q for q in questions}
    if not any(q_by_topic.get((a.topic, a.context_hash)) and q_by_topic[(a.topic, a.context_hash)].tier is Tier.Q1
               for a in answers):
        reasons.append('business_outcome_not_answered')
    if conflicts:
        reasons.append('unresolved_conflicts:' + ','.join(sorted(c.id for c in conflicts)))
    live = [r for r in requirements if r.state not in (R.DEFERRED, R.REJECTED, R.SUPERSEDED)]
    for r in requirements:
        check_same_project(r.project_id, project_id, 'requirement')
    if not live:
        reasons.append('no_requirements')
    not_approved = sorted(r.id for r in live if r.state is not R.APPROVED)
    if not_approved:
        reasons.append('not_approved:' + ','.join(not_approved))
    return BaselineReport(not reasons, tuple(reasons))


def question_canonical(q):
    """A question as plain data (WP-P05-07b): stored write-once and rebuilt by `question_from_canonical`."""
    return {'project_id': q.project_id, 'id': q.id, 'tier': q.tier.name, 'topic': q.topic, 'text': q.text,
            'context_hash': q.context_hash, 'requirement_ids': list(q.requirement_ids), 'options': list(q.options)}


def question_from_canonical(data):
    try:
        if not isinstance(data['requirement_ids'], list) or not isinstance(data['options'], list):
            raise TypeError
        for o in data['options']:
            check_text(o, 'question.options', 2000)
        return Question(data['project_id'], data['id'], Tier[data['tier']], data['topic'], data['text'],
                        data['context_hash'], tuple(data['requirement_ids']), tuple(data['options']))
    except (KeyError, TypeError):
        raise DomainError('malformed_question', 'question') from None


def answer_canonical(a):
    """An answer as plain data. Only an owner answers, so the answerer is stored by id alone."""
    return {'project_id': a.project_id, 'question_id': a.question_id, 'topic': a.topic,
            'context_hash': a.context_hash, 'value': a.value, 'answered_by': a.answered_by.id, 'ref': a.ref}


def answer_from_canonical(data):
    try:
        check_id(data['project_id'], 'answer.project_id')
        check_id(data['question_id'], 'answer.question_id')
        return Answer(data['project_id'], data['question_id'], data['topic'], data['context_hash'], data['value'],
                      Actor(ActorKind.OWNER, data['answered_by']), data['ref'])
    except (KeyError, TypeError):
        raise DomainError('malformed_answer', 'answer') from None
