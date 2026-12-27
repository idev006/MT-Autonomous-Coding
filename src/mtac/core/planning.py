"""Planning engine boundary (blueprint §4.1: Planning "design/requirements → DAG task proposals; core validates scope
and cycles"; ROLE_CONTRACTS Planner "no scope expansion"; MAC-005; WP-P05-04).

The Planning engine is an EnginePort with one operation, `planning.propose`. Its request carries the HG-03-approved
design and the baselined needs only. Each result proposal is untrusted:

- only a `plan` proposal is accepted (`not_a_plan_proposal`); it cannot carry authority — status, approval, version,
  revision, state, or a baseline or design choice (`claims_authority`); the core sets the project, the baseline and
  design references and the DRAFT state;
- unknown fields and malformed values are refused (`unexpected_field`, `cross_project`, `malformed_proposal`);
- **scope** is validated here: a task on a PRD exclusion or outside the baseline is refused
  (`excluded_requirement`, `outside_baseline`), as is a task citing an element the design lacks
  (`unknown_element`) — refused, never silently kept;
- **cycles** are validated here: a dependency cycle or an unknown dependency is refused (`dependency_cycle`,
  `unknown_dependency`).

Other findings (coverage, WBS shape) stay as blockers on the DRAFT for revision before the owner's approval.
"""
from dataclasses import dataclass
from types import MappingProxyType

from mtac.domain import plan as pl
from mtac.domain.architecture import BaselineRef, DesignState
from mtac.domain.common import DomainError
from mtac.domain.product import DocRef
from mtac.ports.engine import EngineOutcome, EngineRequest, EngineResult, RuntimeRole  # TD-005 R11

OPERATION = 'planning.propose'
SCHEMA_VERSION = 1
AUTHORITY_FIELDS = frozenset({'status', 'approval', 'version', 'revision', 'state', 'baseline', 'design'})
PLAN_FIELDS = frozenset({'kind', 'project_id', 'id', 'work_packages', 'tasks'})


@dataclass(frozen=True)
class Admission:
    admitted: tuple                  # DRAFT Plan records
    refused: tuple                   # (proposal index, reason)


def _check_inputs(design, baseline):
    if baseline is None:
        raise DomainError('no_active_baseline', 'planning')
    if design is None or design.project_id != baseline.project_id or design.state is not DesignState.APPROVED or \
            (design.baseline.seq, design.baseline.content_hash) != (baseline.seq, baseline.content_hash):
        raise DomainError('design_not_approved', 'planning')


def planning_request(execution_id, design, baseline, requirements):
    """The engine's input: the approved design's elements and the baselined requirements, nothing else."""
    _check_inputs(design, baseline)
    by_ref = {(r.id, r.version, r.content_hash): r for r in requirements if r.project_id == baseline.project_id}
    needs = []
    for ref in baseline.requirements:
        req = by_ref.get((ref.requirement_id, ref.version, ref.content_hash))
        if req is None:
            raise DomainError('requirement_missing', ref.requirement_id)
        needs.append([req.id, req.version, req.statement])
    return EngineRequest(execution_id, OPERATION, SCHEMA_VERSION, {
        'project_id': baseline.project_id, 'baseline': [baseline.seq, baseline.content_hash],
        'design': [design.id, design.version, design.content_hash],
        'elements': [[e.id, e.kind.value, e.name, list(e.requirement_ids)] for e in design.elements],
        'requirements': needs}, RuntimeRole.PLANNER_ARCHITECT)


def _thaw(value):
    if isinstance(value, MappingProxyType):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return tuple(_thaw(v) for v in value)
    return value


def _plan(p, project_id, design, baseline):
    return pl.Plan(
        project_id, p['id'], BaselineRef(baseline.seq, baseline.content_hash),
        DocRef(design.id, design.version, design.content_hash),
        tuple(pl.WorkPackage(i, t, par) for i, t, par in p['work_packages']),
        tuple(pl.Task(i, ti, wp, tuple(rq), tuple(el), pl.ReadyCriteria(s, ts, eb, tuple(aa), bm), pl.Estimate(lo, hi),
                      tuple(dp))
              for i, ti, wp, rq, el, dp, (s, ts, eb, aa, bm), (lo, hi) in p['tasks']))


def _admit_one(p, project_id, design, baseline, prd):
    if p.get('kind') != 'plan':
        return None, 'not_a_plan_proposal'
    if set(p) & AUTHORITY_FIELDS:
        return None, 'claims_authority'
    if set(p) - PLAN_FIELDS:
        return None, 'unexpected_field'
    if p.get('project_id', project_id) != project_id:
        return None, 'cross_project'
    try:
        plan = _plan(p, project_id, design, baseline)
    except (DomainError, KeyError, TypeError, ValueError, AttributeError):
        return None, 'malformed_proposal'
    scope = pl.scope_findings(plan, baseline, prd)
    if scope:
        reasons = {r for _, r in scope}
        return None, 'excluded_requirement' if 'excluded_requirement' in reasons else 'outside_baseline'
    elements = {e.id for e in design.elements}
    if any(e not in elements for t in plan.tasks for e in t.element_ids):
        return None, 'unknown_element'
    known = {t.id for t in plan.tasks}
    if any(d not in known for t in plan.tasks for d in t.depends_on):
        return None, 'unknown_dependency'
    if pl.dependency_cycles(plan):
        return None, 'dependency_cycle'
    return plan, None


def admit(result, *, project_id, design, baseline, prd):
    """Turn a Planning engine result into DRAFT plans, or refusals (scope and cycles validated by the core)."""
    if not isinstance(result, EngineResult):
        raise DomainError('not_an_engine_result', 'planning')
    _check_inputs(design, baseline)
    if baseline.project_id != project_id:
        raise DomainError('no_active_baseline', 'planning')
    if prd is None or (prd.id, prd.version, prd.content_hash) != (baseline.prd.id, baseline.prd.version,
                                                                  baseline.prd.content_hash):
        raise DomainError('prd_changed', 'planning')
    if result.outcome is not EngineOutcome.SUCCEEDED:
        return Admission((), tuple((i, 'engine_failed') for i in range(len(result.proposals))))
    admitted, refused = [], []
    for i, raw in enumerate(result.proposals):
        record, why = _admit_one(_thaw(raw), project_id, design, baseline, prd)
        if why:
            refused.append((i, why))
        else:
            admitted.append(record)
    return Admission(tuple(admitted), tuple(refused))
