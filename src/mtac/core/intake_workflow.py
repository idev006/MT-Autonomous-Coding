"""Intake through the core: intent model, requirements, interview and the HG-02/HG-08 baseline (INT-02..07; WP-P05-07b).

The intake workflow records the discovery records of one project inside the caller's store transaction. It adds no
rule of its own to a record: each check is the record's domain function, fed with the records this project holds now.

- **open intake:** the intent model, requirements, questions and answers change only while the project is in
  DISCOVERY and has no active baseline (`phase_closed`, `baseline_active`). A frozen baseline closes intake until
  the owner reopens it (HG-08).
- **intent model:** a full snapshot (brief sources and items), content-addressed and write-once. A requirement names
  the snapshot its intent items come from; a BRD names the one it was derived from.
- **requirement:** a new one takes its origin state from the weakest intent item it traces to (`from_intent`); an
  existing one changes only through its domain `revise` (a new CAPTURED version, confirmation and approval revoked)
  or its domain `transition` (confirm, approve, defer, reject, supersede, research or decision needed).
- **interview:** questions are write-once; an answer is the owner's, once per question, bound to the question's
  topic and context hash.
- **readiness:** `baseline_readiness` over the stored requirements, questions and answers, plus the conflicts the
  domain detector finds among the facets of the intent model the PRD's BRD was derived from.
- **freeze (HG-02)** and **reopen (HG-08):** the domain `freeze` and `reopen`, appended to the baseline history.
"""
from mtac.core import design_workflow as dw
from mtac.domain import baseline as bl
from mtac.domain import conflict as cfl
from mtac.domain import interview as iv
from mtac.domain import requirement as rq
from mtac.domain.common import Actor, ActorKind, DomainError
from mtac.domain.intent import model_from_canonical
from mtac.domain.project import ProjectState

DECISIONS = {s.value: s for s in (rq.R.RESEARCH_REQUIRED, rq.R.DECISION_REQUIRED, rq.R.CONFIRMED, rq.R.APPROVED,
                                  rq.R.CONFLICTED, rq.R.DEFERRED, rq.R.REJECTED, rq.R.SUPERSEDED, rq.R.CAPTURED)}
REOPEN_STATES = (ProjectState.DISCOVERY, ProjectState.DESIGN)      # where a baseline governs the work


def _owner(actor):
    if not isinstance(actor, Actor) or actor.kind is not ActorKind.OWNER:
        raise DomainError('owner_required', 'actor')
    return actor


def _open(tx, project_id, what):
    if tx.project_state(project_id) is not ProjectState.DISCOVERY:
        raise DomainError('phase_closed', what)
    if tx.active_baseline(project_id) is not None:
        raise DomainError('baseline_active', 'HG-08')               # the owner reopens the baseline first


def _requirement(tx, project_id, requirement_id):
    return next((r for r in tx.requirements(project_id) if r.id == requirement_id), None)


def record_intent(actor, project_id, body, *, tx):
    """Record an intent model snapshot; returns the model."""
    _owner(actor)
    _open(tx, project_id, 'intent')
    model = model_from_canonical(body)
    if model.project_id != project_id:
        raise DomainError('cross_project', 'intent')
    if tx.intent_model(project_id, model.content_hash) is not None:
        raise DomainError('no_change', 'intent')
    tx.put_intent_model(model)
    return model


def _items(tx, project_id, intent_hash, intent_ids):
    model = tx.intent_model(project_id, intent_hash)
    if model is None:
        raise DomainError('intent_model_missing', 'requirement')
    # an empty trace is refused by the record itself (`from_intent`, `Requirement`)
    if len(set(intent_ids)) != len(intent_ids):
        raise DomainError('requirement_needs_intent_trace', 'requirement.intent_ids')
    return tuple(model.item(i) for i in intent_ids)                  # unknown_intent_item when one is not there


def record_requirement(actor, project_id, requirement_id, statement, intent_hash, intent_ids, *, tx):
    """Record a new requirement traced to intent items, or revise the current one; returns the stored version."""
    _owner(actor)
    _open(tx, project_id, 'requirement')
    items = _items(tx, project_id, intent_hash, tuple(intent_ids))
    prior = _requirement(tx, project_id, requirement_id)
    if prior is None:
        new = rq.from_intent(project_id, requirement_id, statement, items)
    else:
        if (prior.statement, tuple(sorted(prior.intent_ids))) == (statement, tuple(sorted(intent_ids))):
            raise DomainError('no_change', 'requirement')
        new, _ = rq.revise(prior, statement=statement, intent_ids=tuple(intent_ids), actor=actor,
                           expected_revision=prior.revision)
    tx.put_requirement(new)
    return new


def decide_requirement(actor, project_id, requirement_id, to, *, expected_revision, ref, conflict_id=None, tx):
    """The owner moves a requirement along its declared edges; returns (stored version, from state)."""
    _owner(actor)
    _open(tx, project_id, 'requirement')
    req = _requirement(tx, project_id, requirement_id)
    if req is None:
        raise DomainError('unknown_record', 'requirement')
    if to not in DECISIONS:
        raise DomainError('invalid_state', 'requirement.state')
    new, ev = rq.transition(req, DECISIONS[to], actor=actor, expected_revision=expected_revision, ref=ref,
                            conflict_id=conflict_id)
    tx.put_requirement(new)
    return new, ev.from_state


def record_question(actor, project_id, body, *, tx):
    """Record an interview question (write-once); returns it."""
    _owner(actor)
    _open(tx, project_id, 'question')
    q = iv.question_from_canonical(body)
    if q.project_id != project_id:
        raise DomainError('cross_project', 'question')
    if any(x.id == q.id for x in tx.questions(project_id)):
        raise DomainError('duplicate_question', 'question.id')
    tx.put_question(q)
    return q


def record_answer(actor, project_id, question_id, value, *, ref, tx):
    """The owner answers a recorded question, once; the answer is bound to its topic and context hash."""
    _owner(actor)
    _open(tx, project_id, 'answer')
    q = next((x for x in tx.questions(project_id) if x.id == question_id), None)
    if q is None:
        raise DomainError('unknown_record', 'question')
    if any(a.question_id == question_id for a in tx.answers(project_id)):
        raise DomainError('already_answered', 'question')
    a = iv.Answer(project_id, q.id, q.topic, q.context_hash, value, actor, ref)
    tx.put_answer(a)
    return a


def chain(tx, project_id, prd_id):
    """(PRD, BRD, intent model) the freeze binds: the current PRD, the BRD it names and that BRD's intent model."""
    prd = dw.current(tx, 'prd', project_id, prd_id)
    if prd is None:
        raise DomainError('unknown_record', 'prd')
    brd = dw.current(tx, 'brd', project_id, prd.brd.id)
    if brd is None:
        raise DomainError('brd_missing', 'prd')
    model = tx.intent_model(project_id, brd.intent_hash)
    if model is None:
        raise DomainError('intent_model_missing', 'brd')
    return prd, brd, model


def conflicts(model):
    """The unresolved conflicts among the intent model's facets (domain detector, brief assertions)."""
    found, _ = cfl.detect(model.project_id, cfl.assertions_from_intent(model))
    return found


def readiness(tx, project_id, model=None):
    """The HG-02 readiness report from the stored records; conflicts are checked when a model is given."""
    return iv.baseline_readiness(project_id, tx.requirements(project_id), tx.questions(project_id),
                                 tx.answers(project_id), conflicts(model) if model is not None else ())


def findings(report):
    """A readiness report as (subject, reason) pairs: `reason:id,id` names each id, a bare reason the baseline."""
    out = []
    for text in report.reasons:
        reason, _, ids = text.partition(':')
        if ids:
            out.extend((i, reason) for i in ids.split(','))
        else:
            out.append(('baseline', reason))
    return tuple(sorted(out))


def freeze(actor, project_id, prd_id, *, ref, now, tx):
    """HG-02: the owner freezes the baseline of the PRD's chain; returns the appended entry."""
    _owner(actor)
    _open(tx, project_id, 'baseline')
    prd, brd, model = chain(tx, project_id, prd_id)
    report = readiness(tx, project_id, model)
    if not report.ready:
        found = findings(report)
        raise DomainError('baseline_not_ready', found[0][1], findings=found)
    entry = bl.freeze(model, brd, prd, tx.requirements(project_id), report, now, history=tx.baselines(project_id),
                      actor=actor, ref=ref)
    tx.append_baseline(entry)
    return entry


def reopen(actor, project_id, *, change_ref, reason, now, tx):
    """HG-08: the owner reopens the active baseline for a governed change; returns the appended entry."""
    _owner(actor)
    if tx.project_state(project_id) not in REOPEN_STATES:
        raise DomainError('phase_closed', 'baseline')
    entry = bl.reopen(tx.baselines(project_id), now, actor=actor, change_ref=change_ref, reason=reason)
    tx.append_baseline(entry)
    return entry
