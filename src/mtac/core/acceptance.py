"""Acceptance-design engine boundary (blueprint §6 S18; ROLE_CONTRACTS Planner/Architect "approved requirements →
ADR, DAG, acceptance proposal; no scope expansion"; MAC-APP-006 D; WP-P05-05).

The engine is an EnginePort with one operation, `acceptance.propose`. Its request carries the approved plan's tasks,
the baselined requirements and the **paths** of the protected acceptance suite, nothing else. Each result proposal is
untrusted:

- only an `acceptance` proposal is accepted (`not_an_acceptance_proposal`); it cannot carry authority — status,
  approval, version, revision, state, or a baseline, plan or manifest choice (`claims_authority`); the core sets the
  project, those references and the DRAFT state;
- an oracle is cited as [path, test id] only; **the core binds the file hash** from the approved manifest, so an
  engine cannot cite a test outside the protected suite (`unknown_test_file`) or pin a hash of its own;
- unknown fields and malformed values are refused (`unexpected_field`, `cross_project`, `malformed_proposal`);
- scope: a criterion on a PRD exclusion or outside the baseline is refused (`excluded_requirement`,
  `outside_baseline`), as is one naming a task the plan lacks (`unknown_task`).

Coverage findings stay as blockers on the DRAFT. No admitted criterion is an oracle until the owner reviews it.
"""
from dataclasses import dataclass
from types import MappingProxyType

from mtac.domain import acceptance as ac
from mtac.domain.architecture import BaselineRef
from mtac.domain.common import DomainError
from mtac.domain.manifest import Manifest, ManifestKind
from mtac.domain.plan import PlanState
from mtac.domain.product import DocRef
from mtac.ports.engine import EngineOutcome, EngineRequest, EngineResult, RuntimeRole  # TD-005 R11

OPERATION = 'acceptance.propose'
SCHEMA_VERSION = 1
AUTHORITY_FIELDS = frozenset({'status', 'approval', 'version', 'revision', 'state', 'baseline', 'plan',
                              'manifest_hash'})
ACCEPTANCE_FIELDS = frozenset({'kind', 'project_id', 'id', 'criteria'})


@dataclass(frozen=True)
class Admission:
    admitted: tuple                  # DRAFT AcceptanceDesign records
    refused: tuple                   # (proposal index, reason)


def _check_inputs(plan, baseline, manifest):
    if baseline is None:
        raise DomainError('no_active_baseline', 'acceptance')
    if plan is None or plan.project_id != baseline.project_id or plan.state is not PlanState.APPROVED or \
            (plan.baseline.seq, plan.baseline.content_hash) != (baseline.seq, baseline.content_hash):
        raise DomainError('plan_not_approved', 'acceptance')
    if not isinstance(manifest, Manifest) or manifest.kind is not ManifestKind.ACCEPTANCE or \
            manifest.project_id != baseline.project_id:
        raise DomainError('no_acceptance_manifest', 'acceptance')


def acceptance_request(execution_id, plan, baseline, requirements, manifest):
    """The engine's input: the approved plan's tasks, the baselined requirements and the protected test paths."""
    _check_inputs(plan, baseline, manifest)
    by_ref = {(r.id, r.version, r.content_hash): r for r in requirements if r.project_id == baseline.project_id}
    needs = []
    for ref in baseline.requirements:
        req = by_ref.get((ref.requirement_id, ref.version, ref.content_hash))
        if req is None:
            raise DomainError('requirement_missing', ref.requirement_id)
        needs.append([req.id, req.version, req.statement])
    return EngineRequest(execution_id, OPERATION, SCHEMA_VERSION, {
        'project_id': baseline.project_id, 'baseline': [baseline.seq, baseline.content_hash],
        'plan': [plan.id, plan.version, plan.content_hash],
        'tasks': [[t.id, t.title, list(t.requirement_ids), t.ready.expected_behavior] for t in plan.tasks],
        'requirements': needs, 'test_files': [p for p, _ in manifest.entries]}, RuntimeRole.PLANNER_ARCHITECT)


def _thaw(value):
    if isinstance(value, MappingProxyType):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return tuple(_thaw(v) for v in value)
    return value


class _UnknownFile(Exception):
    pass


def _oracle(row, files):
    path, test_id = row
    if path not in files:
        raise _UnknownFile
    return ac.OracleRef(path, test_id, files[path])


def _design(p, project_id, plan, baseline, manifest):
    files = dict(manifest.entries)
    return ac.AcceptanceDesign(
        project_id, p['id'], BaselineRef(baseline.seq, baseline.content_hash),
        DocRef(plan.id, plan.version, plan.content_hash), manifest.hash,
        tuple(ac.Criterion(i, r, tuple(ts), g, w, th, tuple(_oracle(o, files) for o in os))
              for i, r, ts, g, w, th, os in p['criteria']))


def _admit_one(p, project_id, plan, baseline, prd, manifest):
    if p.get('kind') != 'acceptance':
        return None, 'not_an_acceptance_proposal'
    if set(p) & AUTHORITY_FIELDS:
        return None, 'claims_authority'
    if set(p) - ACCEPTANCE_FIELDS:
        return None, 'unexpected_field'
    if p.get('project_id', project_id) != project_id:
        return None, 'cross_project'
    try:
        acc = _design(p, project_id, plan, baseline, manifest)
    except _UnknownFile:
        return None, 'unknown_test_file'
    except (DomainError, KeyError, TypeError, ValueError, AttributeError):
        return None, 'malformed_proposal'
    frozen = {r.requirement_id for r in baseline.requirements}
    reqs = {c.requirement_id for c in acc.criteria}
    if reqs & prd.excluded_requirements:
        return None, 'excluded_requirement'
    if reqs - frozen:
        return None, 'outside_baseline'
    tasks = {t.id for t in plan.tasks}
    if any(t not in tasks for c in acc.criteria for t in c.task_ids):
        return None, 'unknown_task'
    return acc, None


def admit(result, *, project_id, plan, baseline, prd, manifest):
    """Turn an acceptance engine result into DRAFT acceptance designs, or refusals."""
    if not isinstance(result, EngineResult):
        raise DomainError('not_an_engine_result', 'acceptance')
    _check_inputs(plan, baseline, manifest)
    if baseline.project_id != project_id:
        raise DomainError('no_active_baseline', 'acceptance')
    if prd is None or (prd.id, prd.version, prd.content_hash) != (baseline.prd.id, baseline.prd.version,
                                                                  baseline.prd.content_hash):
        raise DomainError('prd_changed', 'acceptance')
    if result.outcome is not EngineOutcome.SUCCEEDED:
        return Admission((), tuple((i, 'engine_failed') for i in range(len(result.proposals))))
    admitted, refused = [], []
    for i, raw in enumerate(result.proposals):
        record, why = _admit_one(_thaw(raw), project_id, plan, baseline, prd, manifest)
        if why:
            refused.append((i, why))
        else:
            admitted.append(record)
    return Admission(tuple(admitted), tuple(refused))
