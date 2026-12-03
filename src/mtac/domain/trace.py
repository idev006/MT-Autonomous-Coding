"""INT-08 / TRACE-01 trace graph and orphan check (blueprint §6 S08-S18; G05 "bidirectional trace, no orphans";
§9 "mandatory requirement traceability 100 %", "unapproved business assumptions 0"; WP-P05-06).

The design records of one project (intent model, BRD, PRD, HG-02 baseline, ADRs, design, plan, acceptance design and
the protected ACCEPTANCE manifest) form a typed graph. Edges have fixed kinds and point downstream:

    brief span -CITES-> intent item -GROUNDS-> requirement | stakeholder | objective | constraint | assumption
    stakeholder -HOLDS_STAKE-> objective -MOTIVATES-> scope item <-SCOPES- requirement
    requirement -EXCLUDED_BY-> exclusion
    requirement -DECIDES-> ADR -INFORMS-> design element <-REALIZES- requirement
    design element -IMPLEMENTED_BY-> task <-PLANS- requirement
    task -ACCEPTED_BY-> criterion <-SPECIFIES- requirement;  criterion -CHECKED_BY-> test

Each edge names the record version that asserts it. Forward and backward closure are computed, never stored.
`check` returns findings in four groups, each a (subject, reason) pair:

- **records:** `missing_record`, `cross_project`;
- **stale edges** (`stale_edge`): a reference to a version that is no longer current — the BRD or baseline to the
  intent model, the PRD or baseline to the BRD, the baseline to the PRD or to a requirement version, the design or
  plan or acceptance design to the baseline, the plan to the design, the acceptance design to the plan or manifest,
  an element to an ADR that is not ACCEPTED, an oracle to a test file whose hash changed;
- **references:** `unknown_reference` (a cited node that does not exist), `excluded_requirement` and
  `outside_baseline` (scope);
- **orphans**, defined per node kind:
  - requirement (baselined): `requirement_without_intent`, `requirement_without_scope`, `requirement_without_element`,
    `requirement_without_task`, `requirement_without_criterion`;
  - stakeholder: `stakeholder_without_objective`; objective: `objective_without_stakeholder`,
    `objective_without_scope`; assumption: `undecided_assumption`;
  - scope item: `scope_without_requirement`; ADR (accepted): `adr_without_requirement`;
  - design element: `element_without_requirement`, `element_without_task`;
  - task: `task_without_requirement`, `task_without_criterion`;
  - criterion: `criterion_without_requirement`, `criterion_without_test`.

Coverage is the fixed denominator of baselined requirements and the number with no finding about them. An objective
without a measure cannot be constructed (BA-01, WP-P05-01), so it has no finding here.
"""
from collections import defaultdict
from dataclasses import dataclass
from enum import Enum

from mtac.domain.architecture import AdrStatus
from mtac.domain.common import DomainError, check_id


class NodeKind(Enum):
    SPAN = 'SPAN'
    INTENT = 'INTENT'
    STAKEHOLDER = 'STAKEHOLDER'
    OBJECTIVE = 'OBJECTIVE'
    CONSTRAINT = 'CONSTRAINT'
    ASSUMPTION = 'ASSUMPTION'
    REQUIREMENT = 'REQUIREMENT'
    SCOPE_ITEM = 'SCOPE_ITEM'
    EXCLUSION = 'EXCLUSION'
    ADR = 'ADR'
    ELEMENT = 'ELEMENT'
    TASK = 'TASK'
    CRITERION = 'CRITERION'
    TEST = 'TEST'

    def __lt__(self, other):         # nodes and edges sort deterministically by kind name
        return self.value < other.value


class EdgeKind(Enum):
    CITES = 'CITES'                  # span -> intent item
    GROUNDS = 'GROUNDS'              # intent item -> requirement or BRD element
    HOLDS_STAKE = 'HOLDS_STAKE'      # stakeholder -> objective
    MOTIVATES = 'MOTIVATES'          # objective -> scope item
    SCOPES = 'SCOPES'                # requirement -> scope item
    EXCLUDED_BY = 'EXCLUDED_BY'      # requirement -> exclusion
    DECIDES = 'DECIDES'              # requirement -> ADR
    INFORMS = 'INFORMS'              # ADR -> design element
    REALIZES = 'REALIZES'            # requirement -> design element
    IMPLEMENTED_BY = 'IMPLEMENTED_BY'  # design element -> task
    PLANS = 'PLANS'                  # requirement -> task
    ACCEPTED_BY = 'ACCEPTED_BY'      # task -> criterion
    SPECIFIES = 'SPECIFIES'          # requirement -> criterion
    CHECKED_BY = 'CHECKED_BY'        # criterion -> test

    def __lt__(self, other):
        return self.value < other.value


@dataclass(frozen=True, order=True)
class Node:
    kind: NodeKind
    id: str

    def __str__(self):
        return '%s:%s' % (self.kind.value.lower(), self.id)


@dataclass(frozen=True, order=True)
class Edge:
    source: Node
    target: Node
    kind: EdgeKind
    record: str                      # the asserting record version, e.g. 'plan:plan-main@2'


@dataclass(frozen=True)
class TraceSnapshot:
    """The records one trace check reads; any may be None (reported as `missing_record`)."""
    project_id: str
    model: object = None             # IntentModel
    requirements: tuple = ()         # current Requirement versions
    brd: object = None
    prd: object = None
    baseline: object = None          # the active RequirementBaseline
    adrs: tuple = ()
    design: object = None
    plan: object = None
    acceptance: object = None
    manifest: object = None          # the approved ACCEPTANCE Manifest

    def __post_init__(self):
        check_id(self.project_id, 'trace.project_id')
        for name in ('requirements', 'adrs'):
            if not isinstance(getattr(self, name), tuple):
                raise DomainError('invalid_section', 'trace.' + name)


@dataclass(frozen=True)
class Graph:
    nodes: frozenset
    edges: tuple
    baselined: frozenset = frozenset()   # requirement ids in the active baseline (excluded ones are nodes too)

    def forward(self, node):
        """Every node reachable downstream of `node` (not itself), sorted."""
        return _closure(node, self._adjacent(lambda e: (e.source, e.target)))

    def backward(self, node):
        """Every node `node` derives from, upstream (not itself), sorted."""
        return _closure(node, self._adjacent(lambda e: (e.target, e.source)))

    def _adjacent(self, ends):
        out = defaultdict(set)
        for e in self.edges:
            a, b = ends(e)
            out[a].add(b)
        return out

    def inbound(self, node, kind):
        return {e.source for e in self.edges if e.target == node and e.source.kind is kind}

    def outbound(self, node, kind):
        return {e.target for e in self.edges if e.source == node and e.target.kind is kind}


def _closure(start, adjacent):
    seen, todo = set(), [start]
    while todo:
        for nxt in adjacent.get(todo.pop(), ()):
            if nxt not in seen:              # the graph is acyclic: start is never reached again
                seen.add(nxt)
                todo.append(nxt)
    return tuple(sorted(seen))


@dataclass(frozen=True)
class TraceReport:
    project_id: str
    findings: tuple                  # sorted (subject, reason)
    traced: int                      # baselined requirements with no finding about them
    total: int                       # the fixed denominator: requirements in the active baseline
    node_counts: tuple               # sorted (kind, count)
    edge_count: int

    @property
    def ok(self):
        return not self.findings and self.traced == self.total and self.total > 0


def _rec(name, rec):
    return '%s:%s@%d' % (name, rec.id, rec.version)


def _same(ref, rec):
    return rec is not None and (ref.id, ref.version, ref.content_hash) == (rec.id, rec.version, rec.content_hash)


def _usable(snap, found):
    """The records of this project; a missing or foreign record is reported and left out."""
    names = ('model', 'brd', 'prd', 'baseline', 'design', 'plan', 'acceptance', 'manifest')
    recs = {}
    for name in names:
        rec = getattr(snap, name)
        if rec is None:
            found.append((name, 'missing_record'))
        elif rec.project_id != snap.project_id:
            found.append((name, 'cross_project'))
            rec = None
        recs[name] = rec
    for name in ('requirements', 'adrs'):
        own = []
        for rec in getattr(snap, name):
            if rec.project_id != snap.project_id:
                found.append(('%s:%s' % (name[:-1], rec.id), 'cross_project'))
            else:
                own.append(rec)
        recs[name] = {r.id: r for r in own}
    return recs


def _stale(r, found):
    model, brd, prd, base = r['model'], r['brd'], r['prd'], r['baseline']
    design, plan, acc, manifest = r['design'], r['plan'], r['acceptance'], r['manifest']

    def stale(subject, current):
        if not current:
            found.append((subject, 'stale_edge'))

    if brd and model:
        stale('brd->intent', brd.intent_hash == model.content_hash)
    if prd and brd:
        stale('prd->brd', _same(prd.brd, brd))
    if base:
        if model:
            stale('baseline->intent', base.intent_hash == model.content_hash)
        if brd:
            stale('baseline->brd', _same(base.brd, brd))
        if prd:
            stale('baseline->prd', _same(base.prd, prd))
        for ref in base.requirements:
            req = r['requirements'].get(ref.requirement_id)
            stale('baseline->requirement:' + ref.requirement_id,
                  req is not None and (req.version, req.content_hash) == (ref.version, ref.content_hash))
        freeze = (base.seq, base.content_hash)
        for name, rec in (('design', design), ('plan', plan), ('acceptance', acc)):
            if rec:
                stale(name + '->baseline', (rec.baseline.seq, rec.baseline.content_hash) == freeze)
    if plan and design:
        stale('plan->design', _same(plan.design, design))
    if acc and plan:
        stale('acceptance->plan', _same(acc.plan, plan))
    if acc and manifest:
        stale('acceptance->manifest', acc.manifest_hash == manifest.hash)
    if design:
        for e in design.elements:
            for a in e.adr_ids:
                adr = r['adrs'].get(a)
                if adr is not None:
                    stale('element:%s->adr:%s' % (e.id, a), adr.status is AdrStatus.ACCEPTED)
    if acc and manifest:
        files = dict(manifest.entries)
        for c in acc.criteria:
            for o in c.oracles:
                if o.path in files:
                    stale('criterion:%s->test:%s' % (c.id, o.path), files[o.path] == o.sha256)


def build(snap, found=None):
    """The trace graph of a snapshot; findings about records, references and scope go to `found`."""
    found = [] if found is None else found
    r = _usable(snap, found)
    nodes, edges = set(), set()
    N = Node

    def edge(src, dst, kind, record):
        nodes.update((src, dst))
        edges.add(Edge(src, dst, kind, record))

    base, prd = r['baseline'], r['prd']
    frozen = {ref.requirement_id for ref in base.requirements} if base else set()
    excluded = prd.excluded_requirements if prd else frozenset()
    reqs = {N(NodeKind.REQUIREMENT, i) for i in frozen}
    nodes.update(reqs)

    def scoped(subject, rid):
        """The requirement node if `rid` is baselined; otherwise the scope finding and None."""
        if rid in excluded:
            found.append((subject, 'excluded_requirement'))
        elif rid not in frozen:
            found.append((subject, 'outside_baseline'))
        else:
            return N(NodeKind.REQUIREMENT, rid)
        return None

    model, intents = r['model'], {}
    if model:
        for item in model.items:
            node = intents[item.id] = N(NodeKind.INTENT, item.id)
            nodes.add(node)
            for s in item.spans:
                edge(N(NodeKind.SPAN, '%s:%d-%d' % (s.source_id, s.start, s.end)), node, EdgeKind.CITES,
                     'intent:%s' % model.content_hash[:12])

    def ground(subject, intent_ids, target, record):
        for i in intent_ids:
            if i in intents:
                edge(intents[i], target, EdgeKind.GROUNDS, record)
            elif model:
                found.append((subject, 'unknown_reference'))

    for rid in sorted(frozen):
        req = r['requirements'].get(rid)
        if req is not None:
            ground(str(N(NodeKind.REQUIREMENT, rid)), req.intent_ids, N(NodeKind.REQUIREMENT, rid),
                   'requirement:%s@%d' % (rid, req.version))

    brd = r['brd']
    if brd:
        rec = _rec('brd', brd)
        for kind, section in ((NodeKind.STAKEHOLDER, brd.stakeholders), (NodeKind.OBJECTIVE, brd.objectives),
                              (NodeKind.CONSTRAINT, brd.constraints), (NodeKind.ASSUMPTION, brd.assumptions)):
            for el in section:
                node = N(kind, el.id)
                nodes.add(node)
                ground(str(node), el.intent_ids, node, rec)
        for o in brd.objectives:            # a BRD cannot name an unknown stakeholder (BA-01 construction)
            for s in o.stakeholder_ids:
                edge(N(NodeKind.STAKEHOLDER, s), N(NodeKind.OBJECTIVE, o.id), EdgeKind.HOLDS_STAKE, rec)

    if prd:
        rec = _rec('prd', prd)
        objectives = {o.id for o in brd.objectives} if brd else set()
        for s in prd.scope:
            node = N(NodeKind.SCOPE_ITEM, s.id)
            nodes.add(node)
            for o in s.objective_ids:
                if o in objectives:
                    edge(N(NodeKind.OBJECTIVE, o), node, EdgeKind.MOTIVATES, rec)
                elif brd:
                    found.append((str(node), 'unknown_reference'))
            for rid in s.requirement_ids:
                req = scoped(str(node), rid)
                if req:
                    edge(req, node, EdgeKind.SCOPES, rec)
        for x in prd.exclusions:
            node = N(NodeKind.EXCLUSION, x.id)
            nodes.add(node)
            for rid in x.requirement_ids:
                edge(N(NodeKind.REQUIREMENT, rid), node, EdgeKind.EXCLUDED_BY, rec)

    accepted = {a.id: a for a in r['adrs'].values() if a.status is AdrStatus.ACCEPTED}
    for a in accepted.values():
        node = N(NodeKind.ADR, a.id)
        nodes.add(node)
        for rid in a.requirement_ids:
            req = scoped(str(node), rid)
            if req:
                edge(req, node, EdgeKind.DECIDES, _rec('adr', a))

    design, elements = r['design'], set()
    if design:
        rec = _rec('design', design)
        for e in design.elements:
            node = N(NodeKind.ELEMENT, e.id)
            elements.add(e.id)
            nodes.add(node)
            for rid in e.requirement_ids:
                req = scoped(str(node), rid)
                if req:
                    edge(req, node, EdgeKind.REALIZES, rec)
            for a in e.adr_ids:
                if a in accepted:
                    edge(N(NodeKind.ADR, a), node, EdgeKind.INFORMS, rec)
                elif a not in r['adrs']:
                    found.append((str(node), 'unknown_reference'))

    plan, tasks = r['plan'], set()
    if plan:
        rec = _rec('plan', plan)
        for t in plan.tasks:
            node = N(NodeKind.TASK, t.id)
            tasks.add(t.id)
            nodes.add(node)
            for rid in t.requirement_ids:
                req = scoped(str(node), rid)
                if req:
                    edge(req, node, EdgeKind.PLANS, rec)
            for e in t.element_ids:
                if e in elements:
                    edge(N(NodeKind.ELEMENT, e), node, EdgeKind.IMPLEMENTED_BY, rec)
                elif design:
                    found.append((str(node), 'unknown_reference'))

    acc, manifest = r['acceptance'], r['manifest']
    if acc:
        rec = _rec('acceptance', acc)
        files = dict(manifest.entries) if manifest else {}
        for c in acc.criteria:
            node = N(NodeKind.CRITERION, c.id)
            nodes.add(node)
            req = scoped(str(node), c.requirement_id)
            if req:
                edge(req, node, EdgeKind.SPECIFIES, rec)
            for t in c.task_ids:
                if t in tasks:
                    edge(N(NodeKind.TASK, t), node, EdgeKind.ACCEPTED_BY, rec)
                elif plan:
                    found.append((str(node), 'unknown_reference'))
            for o in c.oracles:
                if o.path in files:
                    edge(node, N(NodeKind.TEST, '%s::%s' % (o.path, o.test_id)), EdgeKind.CHECKED_BY, rec)
                elif manifest:
                    found.append((str(node), 'unknown_reference'))
    _stale(r, found)
    return Graph(frozenset(nodes), tuple(sorted(edges)), frozenset(frozen))


ORPHANS = {   # node kind -> ((reason, edge direction, neighbour kind), ...): the node needs such a neighbour
    NodeKind.REQUIREMENT: (('requirement_without_intent', 'in', NodeKind.INTENT),
                           ('requirement_without_scope', 'out', NodeKind.SCOPE_ITEM),
                           ('requirement_without_element', 'out', NodeKind.ELEMENT),
                           ('requirement_without_task', 'out', NodeKind.TASK),
                           ('requirement_without_criterion', 'out', NodeKind.CRITERION)),
    NodeKind.STAKEHOLDER: (('stakeholder_without_objective', 'out', NodeKind.OBJECTIVE),),
    NodeKind.OBJECTIVE: (('objective_without_stakeholder', 'in', NodeKind.STAKEHOLDER),
                         ('objective_without_scope', 'out', NodeKind.SCOPE_ITEM)),
    NodeKind.SCOPE_ITEM: (('scope_without_requirement', 'in', NodeKind.REQUIREMENT),),
    NodeKind.ADR: (('adr_without_requirement', 'in', NodeKind.REQUIREMENT),),
    NodeKind.ELEMENT: (('element_without_requirement', 'in', NodeKind.REQUIREMENT),
                       ('element_without_task', 'out', NodeKind.TASK)),
    NodeKind.TASK: (('task_without_requirement', 'in', NodeKind.REQUIREMENT),
                    ('task_without_criterion', 'out', NodeKind.CRITERION)),
    NodeKind.CRITERION: (('criterion_without_requirement', 'in', NodeKind.REQUIREMENT),
                         ('criterion_without_test', 'out', NodeKind.TEST)),
}


def orphans(graph):
    """Sorted (node, reason) for each node kind's written orphan rule; a requirement counts only if baselined."""
    out = []
    for node in graph.nodes:
        if node.kind is NodeKind.REQUIREMENT and node.id not in graph.baselined:
            continue
        for why, direction, kind in ORPHANS.get(node.kind, ()):
            near = graph.inbound(node, kind) if direction == 'in' else graph.outbound(node, kind)
            if not near:
                out.append((str(node), why))
    return sorted(out)


def check(snap):
    """TRACE-01: the deterministic trace check the G05 gate reads (no provider, no clock)."""
    found = []
    graph = build(snap, found)
    found += orphans(graph)
    brd = snap.brd if snap.brd is not None and snap.brd.project_id == snap.project_id else None
    for a in (brd.assumptions if brd else ()):
        if a.decision is None:
            found.append((str(Node(NodeKind.ASSUMPTION, a.id)), 'undecided_assumption'))
    findings = tuple(sorted(set(found)))
    about = {s for s, _ in findings}
    traced = sum(1 for rid in graph.baselined
                 if str(Node(NodeKind.REQUIREMENT, rid)) not in about and 'baseline->requirement:' + rid not in about)
    counts = defaultdict(int)
    for n in graph.nodes:
        counts[n.kind.value] += 1
    return TraceReport(snap.project_id, findings, traced, len(graph.baselined), tuple(sorted(counts.items())),
                       len(graph.edges))
