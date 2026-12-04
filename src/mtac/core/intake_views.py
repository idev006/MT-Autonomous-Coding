"""Markdown views of the intake records (WP-P05-07b): the intent model, the requirements, the interview and the
baseline history. Each view is a pure function of stored records; nothing is parsed back. Record text is escaped as in
the design views, so it cannot open a table cell, a heading or a link of its own.
"""
from mtac.core.design_views import _ids, _table, esc
from mtac.domain import baseline as bl


def render_intent(model, conflicts=()):
    """The intent model: its sources (by id and hash, not text), its items with their kind, and detected conflicts."""
    out = ['# Intent model', '', '- **Project:** %s' % esc(model.project_id),
           '- **Content hash:** `%s`' % model.content_hash, '- **Facts:** %d' % len(model.facts()),
           '- **Hypotheses:** %d' % len(model.hypotheses()), '']
    out += ['## Sources', ''] + _table(('Id', 'Kind', 'Title', 'Content hash'),
                                       [(esc(s.id), s.kind.value, esc(s.title), '`%s`' % s.content_hash)
                                        for s in model.brief.sources])
    out += ['## Items', ''] + _table(
        ('Id', 'Dimension', 'Kind', 'Statement', 'Uncertainty', 'Alternatives'),
        [(esc(i.id), i.dimension.value, i.kind.value, esc(i.statement),
          i.uncertainty.value if i.uncertainty else '-', str(len(i.alternatives))) for i in model.items])
    if conflicts:
        out += ['## Conflicts', ''] + _table(('Id', 'Key', 'Kind', 'Members'),
                                             [(esc(c.id), esc(c.key), c.kind.value,
                                               _ids('%s=%s' % (s, v) for s, v, _ in c.members)) for c in conflicts])
    return '\n'.join(out)


def render_requirements(project_id, requirements):
    out = ['# Requirements', '', '- **Project:** %s' % esc(project_id), '- **Count:** %d' % len(requirements), '']
    out += _table(('Id', 'Version', 'State', 'Statement', 'Intent', 'Approval'),
                  [(esc(r.id), '%d (rev %d)' % (r.version, r.revision), r.state.value, esc(r.statement),
                    _ids(r.intent_ids), '-' if r.approval is None else esc(r.approval.ref)) for r in requirements])
    return '\n'.join(out)


def render_interview(project_id, questions, answers, plan, report):
    """Questions with their tier and answer, what the plan asks next, and the HG-02 readiness report."""
    by_q = {a.question_id: a for a in answers}
    out = ['# Interview', '', '- **Project:** %s' % esc(project_id),
           '- **Baseline ready:** %s' % ('yes' if report.ready else 'no'), '']
    out += ['## Questions', ''] + _table(
        ('Id', 'Tier', 'Topic', 'Question', 'Answer', 'Requirements'),
        [(esc(q.id), q.tier.name, esc(q.topic), esc(q.text),
          esc(by_q[q.id].value) if q.id in by_q else '-', _ids(q.requirement_ids)) for q in questions])
    out += ['## Asked next', '', ('- ' + _ids(q.id for q in plan.ask)) if plan.ask else '- none', '']
    if plan.research:
        out += ['## Research, not asked', '', '- ' + _ids(q.id for q in plan.research), '']
    out += ['## Readiness', '']
    out += ['- %s' % esc(r) for r in report.reasons] if report.reasons else ['- ready']
    return '\n'.join(out + [''])


def render_baseline(project_id, history):
    current = bl.active(history)
    out = ['# Baseline', '', '- **Project:** %s' % esc(project_id),
           '- **Active:** %s' % ('seq %d' % current.seq if current else 'none'), '']
    rows = []
    for e in history:
        if isinstance(e, bl.RequirementBaseline):
            rows.append((str(e.seq), 'FREEZE', esc(e.approval_ref),
                         'BRD %s v%d, PRD %s v%d; %s' % (esc(e.brd.id), e.brd.version, esc(e.prd.id), e.prd.version,
                                                        _ids('%s v%d' % (r.requirement_id, r.version)
                                                             for r in e.requirements)), '`%s`' % e.content_hash))
        else:
            rows.append((str(e.seq), 'REOPEN', esc(e.change_ref), 'ends seq %d: %s' % (e.reopens, esc(e.reason)),
                         '`%s`' % e.content_hash))
    out += _table(('Seq', 'Kind', 'Ref', 'Binds', 'Content hash'), rows)
    return '\n'.join(out)
