"""TRACE-01 `trace.check` over the trusted store (INT-08; WP-P05-06): the deterministic check the G05 gate reads.

The snapshot is taken in one read transaction:
- the active HG-02 baseline, the intent model snapshot it froze, and the current BRD and PRD versions it names (by id;
  a newer version shows as a stale edge);
- the current requirement and ADR versions;
- the current design, plan and acceptance design of the project. Exactly one of each is expected: none is
  `missing_record`, more than one is `ambiguous_record` (each is reported, none is guessed);
- the approved ACCEPTANCE manifest.

No provider, no clock and no network take part; the same store state gives the same report.
"""
from dataclasses import replace

from mtac.domain import trace as tr
from mtac.domain.manifest import ManifestKind


def _one(name, recs, found):
    if len(recs) > 1:
        found.append((name, 'ambiguous_record'))
        return None, True
    return (recs[0] if recs else None), False


def snapshot(reader, project_id):
    """(TraceSnapshot, extra findings, kinds with more than one record) read in one store transaction."""
    found = []
    base = reader.active_baseline(project_id)
    model = reader.intent_model(project_id, base.intent_hash) if base else None
    brd = next((b for b in reader.business_analyses(project_id) if base and b.id == base.brd.id), None)
    prd = next((p for p in reader.product_definitions(project_id) if base and p.id == base.prd.id), None)
    picked, ambiguous = {}, set()
    for name, recs in (('design', reader.designs(project_id)), ('plan', reader.plans(project_id)),
                       ('acceptance', reader.acceptance_designs(project_id))):
        picked[name], many = _one(name, recs, found)
        if many:
            ambiguous.add(name)
    snap = tr.TraceSnapshot(project_id, model, reader.requirements(project_id), brd, prd, base,
                            reader.adrs(project_id), picked['design'], picked['plan'], picked['acceptance'],
                            reader.active_manifest(project_id, ManifestKind.ACCEPTANCE))
    return snap, found, ambiguous


def report(reader, project_id):
    """The TraceReport of a project as an open read (or write) transaction sees it."""
    snap, found, ambiguous = snapshot(reader, project_id)
    rep = tr.check(snap)
    kept = tuple(f for f in rep.findings if not (f[1] == 'missing_record' and f[0] in ambiguous))
    return replace(rep, findings=tuple(sorted(set(kept) | set(found))))


def trace_check(store, project_id):
    """The TraceReport of a project as the store holds it now."""
    with store.read() as r:
        return report(r, project_id)
