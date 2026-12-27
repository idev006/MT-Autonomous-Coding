"""Architecture engine boundary (blueprint §4.1: Architecture "approved needs → design/ADR alternatives, cannot
change baseline"; ROLE_CONTRACTS Planner/Architect "no scope expansion"; WP-P05-03).

The Architecture engine is an ordinary EnginePort with one operation, `architecture.propose`. The core builds its
request from the active HG-02 baseline only, and treats every result as an untrusted proposal:

- a proposal is an ADR or a design, nothing else (`not_a_design_proposal`): it cannot touch requirements, the BRD,
  the PRD or the baseline;
- it cannot carry authority: status, approval, version, revision, state or a baseline choice are refused
  (`claims_authority`); the core sets the project, the baseline reference and the initial PROPOSED/DRAFT state;
- unknown fields and malformed values are refused (`unexpected_field`, `malformed_proposal`);
- every requirement it cites must be in the active baseline (`outside_baseline`), and an ADR id must be new
  (`duplicate_id`): a proposal never replaces a recorded ADR.

Admission is pure: it returns the admitted records and the refusals. Recording them is the caller's step, and the
owner's decisions (accept, reject, supersede, HG-03 approval) stay in the domain.
"""
from dataclasses import dataclass
from types import MappingProxyType

from mtac.domain import architecture as ar
from mtac.domain.common import DomainError
from mtac.ports.engine import EngineOutcome, EngineRequest, EngineResult, RuntimeRole  # TD-005 R11

OPERATION = 'architecture.propose'
SCHEMA_VERSION = 1
AUTHORITY_FIELDS = frozenset({'status', 'approval', 'version', 'revision', 'state', 'baseline'})
ADR_FIELDS = frozenset({'kind', 'project_id', 'id', 'title', 'context', 'options', 'criteria', 'matrix',
                        'requirement_ids', 'decision', 'rationale', 'consequences', 'supersedes'})
DESIGN_FIELDS = frozenset({'kind', 'project_id', 'id', 'elements'})


@dataclass(frozen=True)
class Admission:
    admitted: tuple                  # Adr (PROPOSED) and Design (DRAFT) records, in proposal order
    refused: tuple                   # (proposal index, reason)


def architecture_request(execution_id, baseline, requirements):
    """The engine's input: the approved needs of the active baseline, nothing else."""
    if baseline is None:
        raise DomainError('no_active_baseline', 'architecture')
    by_ref = {(r.id, r.version, r.content_hash): r for r in requirements if r.project_id == baseline.project_id}
    needs = []
    for ref in baseline.requirements:
        req = by_ref.get((ref.requirement_id, ref.version, ref.content_hash))
        if req is None:
            raise DomainError('requirement_missing', ref.requirement_id)
        needs.append([req.id, req.version, req.statement])
    return EngineRequest(execution_id, OPERATION, SCHEMA_VERSION,
                         {'project_id': baseline.project_id, 'baseline': [baseline.seq, baseline.content_hash],
                          'requirements': needs}, RuntimeRole.PLANNER_ARCHITECT)


def _thaw(value):
    if isinstance(value, MappingProxyType):
        return {k: _thaw(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return tuple(_thaw(v) for v in value)
    return value


def _adr(p, project_id):
    return ar.Adr(
        project_id, p['id'], p['title'], p['context'],
        tuple(ar.Option(i, t, s, tuple(pr), tuple(co)) for i, t, s, pr, co in p['options']),
        tuple(ar.Criterion(i, s) for i, s in p['criteria']),
        tuple(ar.Cell(o, c, ar.Rating(r), n) for o, c, r, n in p['matrix']),
        tuple(p['requirement_ids']), p.get('decision'), p.get('rationale'), tuple(p.get('consequences', ())),
        p.get('supersedes'))


def _design(p, project_id, baseline):
    return ar.Design(
        project_id, p['id'], ar.BaselineRef(baseline.seq, baseline.content_hash),
        tuple(ar.DesignElement(i, ar.ElementKind(k), n, r, tuple(q), tuple(d)) for i, k, n, r, q, d in p['elements']))


def _admit_one(p, project_id, baseline, known_adrs):
    kind = p.get('kind')
    if kind not in ('adr', 'design'):
        return None, 'not_a_design_proposal'
    if set(p) & AUTHORITY_FIELDS:
        return None, 'claims_authority'
    if set(p) - (ADR_FIELDS if kind == 'adr' else DESIGN_FIELDS):
        return None, 'unexpected_field'
    if p.get('project_id', project_id) != project_id:
        return None, 'cross_project'
    try:
        record = _adr(p, project_id) if kind == 'adr' else _design(p, project_id, baseline)
    except (DomainError, KeyError, TypeError, ValueError, AttributeError):
        return None, 'malformed_proposal'
    frozen = {r.requirement_id for r in baseline.requirements}
    cited = record.requirement_ids if kind == 'adr' else [r for e in record.elements for r in e.requirement_ids]
    if any(r not in frozen for r in cited):
        return None, 'outside_baseline'
    if kind == 'adr' and record.id in known_adrs:
        return None, 'duplicate_id'
    return record, None


def admit(result, *, project_id, baseline, adrs):
    """Turn an Architecture engine result into PROPOSED ADRs and DRAFT designs, or refusals."""
    if not isinstance(result, EngineResult):
        raise DomainError('not_an_engine_result', 'architecture')
    if baseline is None or baseline.project_id != project_id:
        raise DomainError('no_active_baseline', 'architecture')
    if result.outcome is not EngineOutcome.SUCCEEDED:
        return Admission((), tuple((i, 'engine_failed') for i in range(len(result.proposals))))
    known = {a.id for a in adrs if a.project_id == project_id}
    admitted, refused = [], []
    for i, raw in enumerate(result.proposals):
        record, why = _admit_one(_thaw(raw), project_id, baseline, known)
        if why:
            refused.append((i, why))
        else:
            admitted.append(record)
            if isinstance(record, ar.Adr):
                known.add(record.id)
    return Admission(tuple(admitted), tuple(refused))
