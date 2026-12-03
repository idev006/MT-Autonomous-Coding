"""Markdown views of design records (WP-P05-07a; P05 plan: "rendering a Markdown document from the records is a view,
never the source").

Each view is a pure function of one record (and, for the backlog, the acceptance design that accepts it). Nothing is
parsed back. Text from records is escaped so that it cannot open a table cell, a heading or a link of its own. Every
view starts with the record's identity: id, version, state and content hash.
"""
from mtac.domain import acceptance as ac
from mtac.domain import architecture as ar
from mtac.domain import business as ba
from mtac.domain import plan as pl
from mtac.domain import product as pd
from mtac.domain.common import DomainError

_ESCAPE = str.maketrans({c: '\\' + c for c in '\\`*_[]<>|#'})


def esc(text):
    """Record text as inline Markdown: special characters escaped, line breaks folded to spaces."""
    return ' '.join(str(text).split()).translate(_ESCAPE)


def _ids(values):
    return ', '.join(esc(v) for v in values) if values else '-'


def _head(title, rec, state):
    return ['# %s %s' % (title, esc(rec.id)), '',
            '- **Project:** %s' % esc(rec.project_id),
            '- **Version:** %d (revision %d)' % (rec.version, rec.revision),
            '- **State:** %s' % state.value,
            '- **Content hash:** `%s`' % rec.content_hash,
            '- **Approval:** %s' % ('none' if rec.approval is None else
                                     '%s by %s' % (esc(rec.approval.ref), esc(rec.approval.approver_id))), '']


def _table(header, rows):
    out = ['| ' + ' | '.join(header) + ' |', '|' + '---|' * len(header)]
    out += ['| ' + ' | '.join(row) + ' |' for row in rows]
    return out + ['']


def render_brd(brd):
    out = _head('BRD', brd, brd.state)
    out += ['## Stakeholders', ''] + _table(
        ('Id', 'Role', 'Interest', 'Influence', 'Intent'),
        [(esc(s.id), esc(s.role), esc(s.interest), s.influence.value, _ids(s.intent_ids)) for s in brd.stakeholders])
    out += ['## Objectives', ''] + _table(
        ('Id', 'Objective', 'Measure', 'Target', 'Stakeholders', 'Intent'),
        [(esc(o.id), esc(o.statement), esc(o.measure), esc(o.target), _ids(o.stakeholder_ids), _ids(o.intent_ids))
         for o in brd.objectives])
    if brd.constraints:
        out += ['## Constraints', ''] + _table(('Id', 'Constraint', 'Intent'),
                                               [(esc(c.id), esc(c.statement), _ids(c.intent_ids))
                                                for c in brd.constraints])
    if brd.assumptions:
        out += ['## Assumptions', ''] + _table(
            ('Id', 'Assumption', 'Rationale', 'Owner decision'),
            [(esc(a.id), esc(a.statement), esc(a.rationale), a.decision.value if a.decision else 'UNDECIDED')
             for a in brd.assumptions])
    return '\n'.join(out)


def render_prd(prd):
    out = _head('PRD', prd, prd.state)
    out += ['- **BRD:** %s version %d' % (esc(prd.brd.id), prd.brd.version), '']
    out += ['## Scope', ''] + _table(('Id', 'Scope item', 'Objectives', 'Requirements'),
                                     [(esc(s.id), esc(s.statement), _ids(s.objective_ids), _ids(s.requirement_ids))
                                      for s in prd.scope])
    out += ['## Exclusions (binding)', ''] + _table(
        ('Id', 'Excluded', 'Rationale', 'Requirements'),
        [(esc(x.id), esc(x.statement), esc(x.rationale), _ids(x.requirement_ids)) for x in prd.exclusions])
    return '\n'.join(out)


def render_adr(adr):
    out = _head('ADR', adr, adr.status)
    out += ['## %s' % esc(adr.title), '', '**Context.** %s' % esc(adr.context), '',
            '- **Serves:** %s' % _ids(adr.requirement_ids),
            '- **Supersedes:** %s' % (esc(adr.supersedes) if adr.supersedes else '-'), '']
    out += ['## Options', '']
    for o in adr.options:
        out += ['### %s — %s' % (esc(o.id), esc(o.title)), '', esc(o.summary), '',
                '- **Pros:** ' + '; '.join(esc(p) for p in o.pros),
                '- **Cons:** ' + '; '.join(esc(c) for c in o.cons), '']
    crit = [c.id for c in adr.criteria]
    cell = {(c.option_id, c.criterion_id): c for c in adr.matrix}
    out += ['## Decision matrix', ''] + _table(
        ['Option'] + [esc(c) for c in crit],
        [[esc(o.id)] + ['%s: %s' % (cell[(o.id, c)].rating.value, esc(cell[(o.id, c)].note)) for c in crit]
         for o in adr.options])
    out += ['## Decision', '', '- **Chosen:** %s' % (esc(adr.decision) if adr.decision else '-'),
            '- **Rationale:** %s' % (esc(adr.rationale) if adr.rationale else '-'), '', '## Consequences', '']
    out += ['- ' + esc(c) for c in adr.consequences] or ['-']
    return '\n'.join(out + [''])


def render_design(design):
    out = _head('Design', design, design.state)
    out += ['- **Baseline:** seq %d, `%s`' % (design.baseline.seq, design.baseline.content_hash), '']
    out += ['## Elements', ''] + _table(
        ('Id', 'Kind', 'Name', 'Responsibility', 'Requirements', 'ADRs'),
        [(esc(e.id), e.kind.value, esc(e.name), esc(e.responsibility), _ids(e.requirement_ids), _ids(e.adr_ids))
         for e in design.elements])
    return '\n'.join(out)


def render_backlog(plan, acceptance=None):
    """The plan in dependency order, with the acceptance criteria and oracles that accept each task."""
    out = _head('Backlog', plan, plan.state)
    out += ['- **Design:** %s version %d' % (esc(plan.design.id), plan.design.version), '']
    out += ['## Work breakdown', ''] + _table(('Id', 'Work package', 'Parent'),
                                              [(esc(w.id), esc(w.title), esc(w.parent_id) if w.parent_id else '-')
                                               for w in plan.work_packages])
    try:
        order = pl.topological_order(plan)
    except DomainError:
        order = tuple(t.id for t in plan.tasks)                 # a draft with a cycle is shown, never ordered
    oracles = ac.task_oracles(acceptance) if acceptance is not None else {}
    criteria = {}
    for c in (acceptance.criteria if acceptance is not None else ()):
        for t in c.task_ids:
            criteria.setdefault(t, []).append(c.id)
    rows = []
    for tid in order:
        t = plan.task(tid)
        rows.append((esc(t.id), esc(t.title), esc(t.work_package_id), _ids(t.requirement_ids), _ids(t.element_ids),
                     _ids(t.depends_on), '%d-%d min' % (t.estimate.low_minutes, t.estimate.high_minutes),
                     _ids(criteria.get(tid, ())), _ids(['%s::%s' % (o.path, o.test_id) for o in oracles.get(tid, ())])))
    out += ['## Tasks (dependency order)', ''] + _table(
        ('Id', 'Task', 'Work package', 'Requirements', 'Elements', 'Depends on', 'Estimate', 'Criteria', 'Oracles'),
        rows)
    if acceptance is not None:
        out += ['## Acceptance (%s version %d, %s)' % (esc(acceptance.id), acceptance.version,
                                                       acceptance.state.value), '']
        for c in acceptance.criteria:
            out += ['- **%s** (%s): given %s; when %s; then %s.' % (esc(c.id), esc(c.requirement_id), esc(c.given),
                                                                     esc(c.when), esc(c.then))]
        out += ['']
    return '\n'.join(out)


RENDERERS = {ba.BusinessAnalysis: render_brd, pd.ProductDefinition: render_prd, ar.Adr: render_adr,
             ar.Design: render_design}


def render(rec):
    """The Markdown view of a BRD, PRD, ADR or design record."""
    fn = RENDERERS.get(type(rec))
    if fn is None:
        raise DomainError('no_view', type(rec).__name__)
    return fn(rec)
