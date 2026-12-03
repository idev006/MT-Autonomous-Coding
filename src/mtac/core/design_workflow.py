"""Design workflow S08-S18 on the trusted store (INT-06..08, MAC-005; HG-03; WP-P05-07a).

The workflow records, approves and gates the design records of one project inside the caller's store transaction.
It adds no rule of its own to a record: every check is the record's domain function, fed with the records this
project holds now.

- **phase:** BRD and PRD change only while the project is in DISCOVERY; ADRs, the design, the plan and the
  acceptance design only in DESIGN (`phase_closed`). After HG-03 nothing changes until HG-08 moves the project back.
- **record** (owner or agent): a new record starts as DRAFT (PROPOSED for an ADR) at version 1; a record that exists
  changes only through its domain `revise` (a new DRAFT version, any approval dropped). A submitted body that claims
  a state, an approval or another project is refused (`claims_authority`, `cross_project`).
- **approve** (owner only, by each domain approval): BRD, PRD, design, plan and acceptance approval, and ADR accept, reject and supersede. The
  owner names the exact revision approved (`expected_revision`); each approval is the domain's own, bound to version
  and content hash.
- **transition** (owner only) along the project edges of §7. HG-02 (DISCOVERY -> DESIGN) needs the active baseline
  (`transition_report`). HG-03 (DESIGN -> APPROVED) needs the design, plan and acceptance design approved now and a
  clean `trace.check` (no finding, every baselined requirement traced). HG-08 moves back. HG-05 and HG-07 belong to
  later phases and are refused here.
"""
from dataclasses import dataclass

from mtac.core import trace as ct
from mtac.domain import acceptance as ac
from mtac.domain import architecture as ar
from mtac.domain import business as ba
from mtac.domain import plan as pl
from mtac.domain import product as pd
from mtac.domain.baseline import active, transition_report
from mtac.domain.common import Actor, ActorKind, DomainError, check_ref, require_owner
from mtac.domain.manifest import ManifestKind
from mtac.domain.project import PROJECT_EDGES, ProjectState


@dataclass(frozen=True)
class Kind:
    name: str
    parse: object                    # canonical dict -> record
    list: str                        # store reader method: current versions of the project
    put: str                         # store writer method
    revise: object
    fields: tuple                    # what revise may change
    initial: object                  # the state a new record starts in


KINDS = {k.name: k for k in (
    Kind('brd', ba.brd_from_canonical, 'business_analyses', 'put_business_analysis', ba.revise,
         ('intent_hash',) + ba.SECTIONS, ba.BrdState.DRAFT),
    Kind('prd', pd.prd_from_canonical, 'product_definitions', 'put_product_definition', pd.revise,
         ('brd', 'scope', 'exclusions'), pd.PrdState.DRAFT),
    Kind('adr', ar.adr_from_canonical, 'adrs', 'put_adr', ar.revise_adr, tuple(sorted(ar._ADR_FIELDS)),
         ar.AdrStatus.PROPOSED),
    Kind('design', ar.design_from_canonical, 'designs', 'put_design', ar.revise_design, ('baseline', 'elements'),
         ar.DesignState.DRAFT),
    Kind('plan', pl.plan_from_canonical, 'plans', 'put_plan', pl.revise,
         ('baseline', 'design', 'work_packages', 'tasks'), pl.PlanState.DRAFT),
    Kind('acceptance', ac.acceptance_from_canonical, 'acceptance_designs', 'put_acceptance', ac.revise,
         ('baseline', 'plan', 'manifest_hash', 'criteria'), ac.AcceptanceState.DRAFT),
)}
OWNER_GATES = {'HG-02', 'HG-03', 'HG-08'}           # the project edges this phase may take
# The project state in which a record kind may change: BRD and PRD before the HG-02 freeze, the design records
# between HG-02 and HG-03. After HG-03 nothing changes until the owner moves the project back (HG-08).
PHASE = {'brd': ProjectState.DISCOVERY, 'prd': ProjectState.DISCOVERY, 'adr': ProjectState.DESIGN,
         'design': ProjectState.DESIGN, 'plan': ProjectState.DESIGN, 'acceptance': ProjectState.DESIGN}


def _state(rec):
    return rec.status if isinstance(rec, ar.Adr) else rec.state


def _kind(name):
    if name not in KINDS:
        raise DomainError('unknown_kind', 'design.kind')
    return KINDS[name]


def _author(actor):
    if not isinstance(actor, Actor) or actor.kind not in (ActorKind.OWNER, ActorKind.AGENT):
        raise DomainError('owner_or_agent_required', 'actor')
    return actor


def _open(tx, project_id, kind):
    if tx.project_state(project_id) is not PHASE[kind]:
        raise DomainError('phase_closed', kind)


def current(tx, kind, project_id, record_id):
    return next((r for r in getattr(tx, _kind(kind).list)(project_id) if r.id == record_id), None)


def record(actor, project_id, kind, body, *, tx):
    """Record a new design record or a revision of one; returns the stored version."""
    actor, k = _author(actor), _kind(kind)
    _open(tx, project_id, kind)
    rec = k.parse(body)                              # the parser refuses anything but a well-formed record
    if rec.project_id != project_id:
        raise DomainError('cross_project', kind)
    if _state(rec) is not k.initial:                 # each record refuses an approval outside its approved state
        raise DomainError('claims_authority', kind)
    prior = current(tx, kind, project_id, rec.id)
    if prior is None:
        if (rec.version, rec.revision) != (1, 0):
            raise DomainError('claims_authority', kind)
        new = rec
    else:
        new = k.revise(prior, actor=actor, expected_revision=prior.revision,
                       **{f: getattr(rec, f) for f in k.fields})
    getattr(tx, k.put)(new)
    return new


def approve(actor, project_id, kind, record_id, *, expected_revision, ref, now, decision=None, by=None, tx):
    """The owner's approval (or ADR decision) of the record's current revision; returns the stored version(s)."""
    if not isinstance(actor, Actor):
        raise DomainError('actor_required')
    _open(tx, project_id, _kind(kind).name)
    rec = current(tx, kind, project_id, record_id)
    if rec is None:
        raise DomainError('unknown_record', kind)
    kw = dict(actor=actor, expected_revision=expected_revision, ref=ref)
    base, adrs = tx.active_baseline(project_id), tx.adrs(project_id)
    if kind == 'brd':
        model = tx.intent_model(project_id, rec.intent_hash)
        if model is None:
            raise DomainError('intent_model_missing', 'brd')
        out = (ba.approve(rec, model, **kw),)
    elif kind == 'prd':
        brd = current(tx, 'brd', project_id, rec.brd.id)
        model = tx.intent_model(project_id, brd.intent_hash) if brd else None
        if brd is None or model is None:
            raise DomainError('brd_missing', 'prd')
        out = (pd.approve(rec, brd, model, tx.requirements(project_id), now, **kw),)
    elif kind == 'adr':
        out = _decide_adr(tx, rec, base, adrs, decision, by, kw)
    elif kind == 'design':
        out = (ar.approve_design(rec, adrs, base, **kw),)
    else:
        prd = current(tx, 'prd', project_id, base.prd.id) if base else None
        design = current(tx, 'design', project_id, rec.design.id) if kind == 'plan' else None
        if kind == 'plan':
            if design is None:
                raise DomainError('design_missing', 'plan')
            out = (pl.approve(rec, design, adrs, base, prd, **kw),)
        else:
            plan = current(tx, 'plan', project_id, rec.plan.id)
            design = current(tx, 'design', project_id, plan.design.id) if plan else None
            if plan is None or design is None:
                raise DomainError('plan_missing', 'acceptance')
            out = (ac.approve(rec, plan, design, adrs, base, prd,
                              tx.active_manifest(project_id, ManifestKind.ACCEPTANCE), **kw),)
    for r in out:
        getattr(tx, KINDS['adr' if isinstance(r, ar.Adr) else kind].put)(r)
    return out


def _decide_adr(tx, rec, base, adrs, decision, by, kw):
    if decision == 'ACCEPT':
        return (ar.accept_adr(rec, base, adrs, **kw),)
    if decision == 'REJECT':
        return (ar.reject_adr(rec, **kw),)
    if decision == 'SUPERSEDE':
        new = current(tx, 'adr', rec.project_id, by) if by else None
        if new is None:
            raise DomainError('unknown_record', 'adr.by')
        return (ar.supersede_adr(rec, new, **kw),)
    raise DomainError('decision_required', 'adr.decision')


def design_gate(tx, project_id):
    """HG-03 findings: () when the design, plan and acceptance design are approved now and the trace is clean."""
    rep = ct.report(tx, project_id)
    found = list(rep.findings)
    if not rep.ok and not found:
        found.append(('trace', 'not_traced'))            # e.g. a baseline with no requirement
    snap, _, _ = ct.snapshot(tx, project_id)
    if snap.design is not None and not ar.design_approved(snap.design, snap.adrs, snap.baseline):
        found.append(('design', 'not_approved'))
    if snap.plan is not None and snap.design is not None and \
            not pl.approved(snap.plan, snap.design, snap.adrs, snap.baseline, snap.prd):
        found.append(('plan', 'not_approved'))
    if snap.acceptance is not None and snap.plan is not None and snap.design is not None and \
            not ac.approved(snap.acceptance, snap.plan, snap.design, snap.adrs, snap.baseline, snap.prd,
                            snap.manifest):
        found.append(('acceptance', 'not_approved'))
    return tuple(sorted(set(found)))


def transition(actor, project_id, to, *, ref, tx):
    """The owner moves the project along a §7 edge; returns (from, to, gate)."""
    if not isinstance(actor, Actor):
        raise DomainError('actor_required')
    check_ref(ref, 'approval_ref')
    if not isinstance(to, ProjectState):
        raise DomainError('invalid_state', 'project.state')
    frm = tx.project_state(project_id)
    gate = PROJECT_EDGES.get((frm, to))
    if gate is None:
        raise DomainError('undeclared_transition', frm.value + '->' + to.value)
    require_owner(actor, gate)
    if gate not in OWNER_GATES:
        raise DomainError('gate_not_in_phase', gate)
    if gate == 'HG-02':
        report = transition_report(tx.baselines(project_id), project_id)
        if not report.ready:
            raise DomainError('baseline_not_ready', report.reasons[0])
    elif gate == 'HG-03':
        found = design_gate(tx, project_id)
        if found:
            raise DomainError('design_gate_blocked', found[0][1], findings=found)
    elif to is ProjectState.DISCOVERY and active(tx.baselines(project_id)) is not None:
        raise DomainError('baseline_active', 'HG-08')               # reopen the baseline first
    tx.set_project_state(project_id, to)
    return frm, to, gate
