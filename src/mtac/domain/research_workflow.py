"""Research workflow rules (WP-P04-07; blueprint §5 Research workflow; INT-05, MAC-003).

Pure rules, no I/O. The trusted research workflow (`mtac.core.research_workflow`) applies them.

§5: gap → precise question → sources → assessment → comparison → finding → review → approved knowledge, ADR input
or blocker, with search iterations, time and cost bounded.

- **Steps.** A question's history is a write-once list of steps: OPENED first, then SOURCE (a source acquired),
  DENIED (an acquisition refused and recorded), FINDING and KNOWLEDGE (a knowledge record proposed from the
  question's findings). Steps are taken by the owner or the trusted core, never by an agent.
- **Budget** (`ResearchBudget` of the question):
  - every acquisition attempt, acquired or denied, is one search iteration;
  - acquired sources are counted against `max_sources`;
  - time runs from the question's creation; after `max_seconds` no research step is taken.

  A step that would exceed a bound is refused, and the question is closed as a BLOCKER that names the bound.
  Review, verification, approval and closing are not research steps and are not bounded by the budget.
  **Cost:** no paid provider is ever used (no paid fallback); this workflow makes no provider call at all.
- **Outcomes**, exactly one per question, after which no step is taken:
  - KNOWLEDGE: a knowledge record proposed from this question, APPROVED by the owner and trusted now;
  - ADR_INPUT: findings of this question with a summary, as input to an ADR (P05);
  - BLOCKER: a summary of why the question cannot be answered now.
- **Verification by support** (VERIFIED without a `verification:` reference) needs every finding of the record to
  be supported by class A or B, and none of them may cite flagged content (WP-P04-03 heuristics): flagged content
  needs a verification reference.
- Free text that becomes ADR input or a blocker is screened by the injection detectors; flagged text is refused.
"""
from dataclasses import dataclass
from enum import Enum

from mtac.domain.common import (ActorKind, DomainError, check_aware, check_id, check_ref, check_same_project,
                                check_text)
from mtac.domain.research import KnowledgeState, ResearchQuestion, SourceClass, trusted_now
from mtac.domain.untrusted import flag_kinds


class StepKind(Enum):
    OPENED = 'OPENED'
    SOURCE = 'SOURCE'
    DENIED = 'DENIED'
    FINDING = 'FINDING'
    KNOWLEDGE = 'KNOWLEDGE'


ITERATION_STEPS = (StepKind.SOURCE, StepKind.DENIED)        # each acquisition attempt is one search iteration


class OutcomeKind(Enum):
    KNOWLEDGE = 'KNOWLEDGE'
    ADR_INPUT = 'ADR_INPUT'
    BLOCKER = 'BLOCKER'


def check_actor(actor_kind, actor_id):
    """Workflow steps and outcomes are taken by the owner or the trusted core, never by an agent."""
    if actor_kind not in (ActorKind.OWNER, ActorKind.SYSTEM):
        raise DomainError('trusted_role_required', 'actor')
    check_ref(actor_id, 'actor_id')


@dataclass(frozen=True)
class Step:
    project_id: str
    question_id: str
    seq: int
    kind: StepKind
    ref: str                     # the question, source, finding or knowledge record id the step concerns
    actor_kind: ActorKind
    actor_id: str
    at: object

    def __post_init__(self):
        check_id(self.project_id, 'step.project_id')
        check_id(self.question_id, 'step.question_id')
        if type(self.seq) is not int or self.seq < 1:
            raise DomainError('invalid_seq', 'step.seq')
        if not isinstance(self.kind, StepKind):
            raise DomainError('invalid_step', 'step.kind')
        if (self.seq == 1) != (self.kind is StepKind.OPENED):
            raise DomainError('opened_must_be_first', 'step')
        check_id(self.ref, 'step.ref')
        check_actor(self.actor_kind, self.actor_id)
        check_aware(self.at, 'step.at')


@dataclass(frozen=True)
class Usage:
    iterations: int
    sources: int
    elapsed_seconds: float


def usage(question, steps, now):
    check_aware(now, 'now')
    return Usage(sum(1 for s in steps if s.kind in ITERATION_STEPS),
                 sum(1 for s in steps if s.kind is StepKind.SOURCE),
                 (now - question.created_at).total_seconds())


def check_budget(question, steps, now, *, acquiring):
    """Raise `budget_exhausted` (subject: the bound) if the next step would exceed the question's budget.
    `acquiring`: the next step is an acquisition attempt (one more iteration, possibly one more source)."""
    if not isinstance(question, ResearchQuestion):
        raise DomainError('question_required', 'question')
    b, u = question.budget, usage(question, steps, now)
    if u.elapsed_seconds > b.max_seconds:
        raise DomainError('budget_exhausted', 'seconds')
    if acquiring:
        if u.iterations + 1 > b.max_iterations:
            raise DomainError('budget_exhausted', 'iterations')
        if u.sources + 1 > b.max_sources:
            raise DomainError('budget_exhausted', 'sources')
    return u


def verification_support(supports, flagged):
    """The class a knowledge record's findings give for VERIFIED without a verification reference: the weakest
    support over all its findings, or None when any finding has no source support or cites flagged content."""
    if not supports or any(not isinstance(s, SourceClass) for s in supports) or flagged:
        return None
    return max(supports, key=lambda c: c.rank)


def check_free_text(text, kind):
    check_text(text, kind, 4000)
    if flag_kinds(text):
        raise DomainError('flagged_text', kind)                # injected text never becomes ADR input or a blocker
    return text


@dataclass(frozen=True)
class Outcome:
    project_id: str
    question_id: str
    kind: OutcomeKind
    summary: str
    actor_kind: ActorKind
    actor_id: str
    closed_at: object
    record_id: str = None        # KNOWLEDGE only
    finding_ids: tuple = ()      # ADR_INPUT: at least one; BLOCKER: optional (what was found)

    def __post_init__(self):
        check_id(self.project_id, 'outcome.project_id')
        check_id(self.question_id, 'outcome.question_id')
        if not isinstance(self.kind, OutcomeKind):
            raise DomainError('invalid_outcome', 'outcome.kind')
        check_free_text(self.summary, 'outcome.summary')
        check_actor(self.actor_kind, self.actor_id)
        check_aware(self.closed_at, 'outcome.closed_at')
        if not isinstance(self.finding_ids, tuple) or len(set(self.finding_ids)) != len(self.finding_ids):
            raise DomainError('invalid_finding_ids', 'outcome.finding_ids')
        for f in self.finding_ids:
            check_id(f, 'outcome.finding_ids')
        if (self.kind is OutcomeKind.KNOWLEDGE) != (self.record_id is not None):
            raise DomainError('record_only_for_knowledge', 'outcome.record_id')
        if self.record_id is not None:
            check_id(self.record_id, 'outcome.record_id')
        if self.kind is OutcomeKind.ADR_INPUT and not self.finding_ids:
            raise DomainError('adr_input_needs_findings', 'outcome.finding_ids')


def check_close(outcome, question, question_findings, record, record_question, now, observed_versions):
    """An outcome may close `question`: its findings are the question's (`question_findings`: ids), and a KNOWLEDGE
    outcome's record (`record`, linked to `record_question`) was proposed from this question, is APPROVED and is
    trusted now for the observed versions."""
    if not isinstance(outcome, Outcome) or not isinstance(question, ResearchQuestion):
        raise DomainError('outcome_required', 'outcome')
    check_same_project(outcome.project_id, question.project_id, 'question')
    if outcome.question_id != question.id:
        raise DomainError('question_mismatch', 'outcome.question_id')
    if any(f not in question_findings for f in outcome.finding_ids):
        raise DomainError('finding_of_another_question', 'outcome.finding_ids')
    if outcome.kind is OutcomeKind.KNOWLEDGE:
        if record is None or record_question != question.id or record.project_id != question.project_id:
            raise DomainError('knowledge_of_another_question', 'outcome.record_id')
        if record.state is not KnowledgeState.APPROVED:
            raise DomainError('knowledge_not_approved', 'outcome.record_id')
        if not trusted_now(record, now, observed_versions):
            raise DomainError('knowledge_not_trusted', 'outcome.record_id')
    return outcome
