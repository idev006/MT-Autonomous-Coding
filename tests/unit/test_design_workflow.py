"""WP-P05-07a design workflow (INT-06..08, MAC-005; HG-02, HG-03, HG-08): recording, approving and gating the design
records of a project through the core, the facade topics `design.record`, `design.approve`, `project.transition`,
`design.trace` and `design.view`, the Markdown views, and the CLI. Synthetic, offline; both stores."""
import io
import json
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import contract_fixtures as cf                                                            # noqa: E402
import test_acceptance as tac                                                             # noqa: E402
import test_architecture as ta                                                            # noqa: E402
import test_plan as tp                                                                    # noqa: E402
from test_sqlite_store import temp_db                                                     # noqa: E402
from mtac.communication.topics import core_registry                                       # noqa: E402
from mtac.core import design_views as dv                                                  # noqa: E402
from mtac.core import design_workflow as dw                                               # noqa: E402
from mtac.domain import acceptance as ac                                                  # noqa: E402
from mtac.domain import architecture as ar                                                # noqa: E402
from mtac.domain import baseline as bl                                                    # noqa: E402
from mtac.domain import business as ba                                                    # noqa: E402
from mtac.domain import plan as pl                                                        # noqa: E402
from mtac.domain import product as pd                                                     # noqa: E402
from mtac.domain.architecture import AdrStatus                                            # noqa: E402
from mtac.domain.common import Actor, ActorKind, DomainError                              # noqa: E402
from mtac.domain.project import ProjectState as PS                                        # noqa: E402
from mtac.core.facade import CoreFacade, _refusal as facade_refusal                       # noqa: E402
from mtac.infrastructure.memory_store import MemoryStore                                  # noqa: E402
from mtac.infrastructure.sqlite_store import SQLiteStore                                  # noqa: E402
from mtac.ports.messages import (MAX_DETAILS, Caller, Command, ContractError, ErrorClass, ErrorInfo,  # noqa: E402
                                 Query, ResultStatus as RS, Role, thaw_json)
from mtac.shells import cli                                                               # noqa: E402

WINDOWS = os.name == 'nt'
P, NOW = tp.P, datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
OWNER = Actor(ActorKind.OWNER, 'owner')
AGENT = Actor(ActorKind.AGENT, 'dev-agent')
SYSTEM = Actor(ActorKind.SYSTEM, 'core')
C_OWNER = Caller('owner', frozenset({Role.APPROVER, Role.SCOPED_READER}), frozenset({P}))
C_READER = Caller('reader', frozenset({Role.SCOPED_READER}), frozenset({P}))
C_AGENT = Caller('dev-agent', frozenset({Role.AGENT}), frozenset({P}))
C_OTHER = Caller('owner-b', frozenset({Role.APPROVER, Role.SCOPED_READER}), frozenset({'other'}))
C_STATE = Caller('core.state', frozenset({Role.STATE_MANAGER}), frozenset({P, 'other'}))
ADR = 'adr-storage'


def draft_brd(model):
    """The demo BRD before the owner's approval."""
    return ba.BusinessAnalysis(
        P, 'brd-main', model.content_hash,
        (ba.Stakeholder('s-staff', 'Front-desk staff', 'Book rooms without conflicts', ba.Influence.HIGH,
                        ('i-staff',)),),
        (ba.Objective('o-no-double', 'No room is booked twice for the same slot',
                      'Overlapping bookings per quarter', '0', ('s-staff',), ('i-booking',)),))


def draft_prd(brd):
    return pd.ProductDefinition(P, 'prd-main', pd.DocRef(brd.id, brd.version, brd.content_hash),
                                (pd.ScopeItem('sc-booking', 'Book a room for a slot; refuse an overlapping booking',
                                              ('o-no-double',), ('r-booking',)),),
                                (pd.Exclusion('x-billing', 'No billing or payments', 'Not asked for in the brief'),))


def bodies(c=None):
    """Canonical bodies of the design records, as a client would send them."""
    c = c or tac.AccChain()
    return {'adr': ar.adr_canonical(ta.adr()), 'design': ar.design_canonical(ta.design(c.base)),
            'plan': pl.plan_canonical(c.plan()), 'acceptance': ac.acceptance_canonical(c.acc())}


def fresh_store(make):
    s = make()
    for p in (P, 'other'):
        s.register_project(p)
    return s


def frozen_store(make):
    """A project with the HG-02 baseline frozen and the acceptance manifest approved, still in DISCOVERY."""
    s = fresh_store(make)
    cf.register_baseline(s, P)
    s.register_manifest(cf.acceptance_manifest(P))
    return s


def memory():
    return MemoryStore()


# --- the workflow service -----------------------------------------------------------------------------------------
class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.s = frozen_store(memory)
        self.b = bodies()

    def tx(self, fn, *args, **kw):
        with self.s.transaction() as tx:
            return fn(*args, tx=tx, **kw)

    def state(self, to):
        with self.s.transaction() as tx:
            tx.set_project_state(P, to)

    def record(self, kind, body=None, actor=OWNER, project=P):
        return self.tx(dw.record, actor, project, kind, self.b[kind] if body is None else body)

    def approve(self, kind, rid, rev=0, actor=OWNER, **kw):
        kw.setdefault('ref', 'TEST-DECIDE')
        return self.tx(dw.approve, actor, P, kind, rid, expected_revision=rev, now=NOW, **kw)

    def reason(self, fn, *args, **kw):
        with self.assertRaises(DomainError) as cm:
            fn(*args, **kw)
        return cm.exception.reason

    def design_chain(self, upto='acceptance'):
        self.state(PS.DESIGN)
        self.record('adr')
        self.approve('adr', ADR, decision='ACCEPT')
        for kind, rid in (('design', 'design-main'), ('plan', 'plan-main'), ('acceptance', 'acc-main')):
            self.record(kind)
            self.approve(kind, rid)
            if kind == upto:
                return

    def test_discovery_brd_and_prd_are_recorded_and_approved(self):
        s = fresh_store(memory)
        model, req = cf.demo_model(P), cf.demo_requirement(P)
        s.register_intent_model(model)
        s.register_requirement(req)
        self.s = s
        brd = self.record('brd', ba.brd_canonical(draft_brd(model)))
        self.assertEqual((brd.state, brd.version, brd.revision), (ba.BrdState.DRAFT, 1, 0))
        (brd,) = self.approve('brd', 'brd-main')
        self.assertEqual(brd.content_hash, cf.demo_brd(P).content_hash)
        self.assertIs(brd.state, ba.BrdState.APPROVED)
        self.record('prd', pd.prd_canonical(draft_prd(brd)))
        (prd,) = self.approve('prd', 'prd-main')
        self.assertIs(prd.state, pd.PrdState.APPROVED)
        self.assertEqual(prd.content_hash, cf.demo_prd(P).content_hash)
        with s.read() as r:
            self.assertEqual(r.product_definitions(P), (prd,))

    def test_brd_and_prd_need_their_inputs(self):
        s = fresh_store(memory)
        self.s = s
        model = cf.demo_model(P)
        self.record('brd', ba.brd_canonical(draft_brd(model)))
        self.assertEqual(self.reason(self.approve, 'brd', 'brd-main'), 'intent_model_missing')
        self.record('prd', pd.prd_canonical(draft_prd(draft_brd(model))))
        self.assertEqual(self.reason(self.approve, 'prd', 'prd-main'), 'brd_missing')
        self.record('prd', pd.prd_canonical(replace(draft_prd(draft_brd(model)), id='prd-two',
                                                    brd=pd.DocRef('brd-none', 1, 'a' * 64))))
        self.assertEqual(self.reason(self.approve, 'prd', 'prd-two'), 'brd_missing')

    def test_record_refusals(self):
        self.state(PS.DESIGN)
        self.assertEqual(self.reason(self.record, 'risk', {}), 'unknown_kind')
        self.assertEqual(self.reason(self.record, 'adr', ['not', 'a', 'record']), 'malformed_adr')
        self.assertEqual(self.reason(self.record, 'adr', actor=SYSTEM), 'owner_or_agent_required')
        self.assertEqual(self.reason(self.record, 'adr', actor='owner'), 'owner_or_agent_required')
        with self.s.transaction() as tx:
            tx.set_project_state('other', PS.DESIGN)
        self.assertEqual(self.reason(self.record, 'adr', project='other'), 'cross_project')
        approved = ar.adr_canonical(ta.accepted())
        self.assertEqual(self.reason(self.record, 'adr', approved), 'claims_authority')
        for forged in (replace(ta.accepted(), revision=0), replace(ta.adr(), version=2),
                       replace(ta.adr(), revision=1)):                 # a decided state, or a history, at birth
            self.assertEqual(self.reason(self.record, 'adr', ar.adr_canonical(forged)), 'claims_authority')
        later = ar.adr_canonical(ar.revise_adr(ta.adr(), actor=AGENT, expected_revision=0, title='Changed'))
        self.assertEqual(self.reason(self.record, 'adr', later), 'claims_authority')
        body = dict(self.b['design'])
        body['state'] = 'APPROVED'
        self.assertEqual(self.reason(self.record, 'design', body), 'approval_only_when_approved')  # its own check
        with self.s.read() as r:
            self.assertEqual((r.adrs(P), r.designs(P)), ((), ()))

    def test_no_record_carries_an_approval_outside_its_approved_state(self):
        # why `record` checks the state only: each record type refuses the combination at construction
        with self.assertRaises(DomainError):
            replace(ta.accepted(), status=AdrStatus.PROPOSED)
        with self.assertRaises(DomainError):
            replace(tac.AccChain().p, state=pl.PlanState.DRAFT)

    def test_each_kind_changes_only_in_its_phase(self):
        self.assertEqual(self.reason(self.record, 'adr'), 'phase_closed')                       # DISCOVERY
        self.assertEqual(self.reason(self.approve, 'adr', ADR, decision='ACCEPT'), 'phase_closed')
        self.state(PS.DESIGN)
        model = cf.demo_model(P)
        self.assertEqual(self.reason(self.record, 'brd', ba.brd_canonical(draft_brd(model))), 'phase_closed')
        self.assertEqual(self.reason(self.approve, 'prd', 'prd-main'), 'phase_closed')
        self.record('adr')
        self.state(PS.APPROVED)
        for kind in ('adr', 'design', 'plan', 'acceptance'):
            self.assertEqual(self.reason(self.record, kind), 'phase_closed', kind)
        self.assertEqual(self.reason(self.approve, 'adr', ADR, decision='ACCEPT'), 'phase_closed')
        self.assertEqual(dw.PHASE, {'brd': PS.DISCOVERY, 'prd': PS.DISCOVERY, 'adr': PS.DESIGN,
                                    'design': PS.DESIGN, 'plan': PS.DESIGN, 'acceptance': PS.DESIGN})

    def test_a_recorded_record_changes_only_by_revision(self):
        self.state(PS.DESIGN)
        first = self.record('adr', actor=AGENT)                              # an agent may record a proposal
        self.assertEqual((first.status, first.version, first.revision), (AdrStatus.PROPOSED, 1, 0))
        changed = ar.adr_canonical(replace(ta.adr(), title='Where bookings live'))
        second = self.record('adr', changed)
        self.assertEqual((second.version, second.status, second.title), (2, AdrStatus.PROPOSED,
                                                                         'Where bookings live'))
        self.assertIsNone(second.approval)
        self.record('design')
        self.approve('adr', ADR, rev=second.revision, decision='ACCEPT')
        (d,) = self.approve('design', 'design-main')
        self.assertIs(d.state, ar.DesignState.APPROVED)
        self.assertEqual(self.reason(self.record, 'design'), 'no_change')      # an identical body changes nothing
        changed = ar.design_canonical(ta.design(tac.AccChain().base, elements=ta.elements()[:2]))
        again = self.record('design', changed)                  # a change drops the approval: a new DRAFT version
        self.assertEqual((again.version, again.state, again.approval), (2, ar.DesignState.DRAFT, None))
        with self.s.read() as r:
            self.assertEqual(r.designs(P), (again,))

    def test_approve_refusals(self):
        self.state(PS.DESIGN)
        self.record('adr')
        self.assertEqual(self.reason(self.approve, 'adr', ADR, actor=AGENT, decision='ACCEPT'), 'owner_required')
        self.assertEqual(self.reason(self.approve, 'adr', ADR, actor=AGENT, decision='REJECT'), 'owner_required')
        self.assertEqual(self.reason(self.approve, 'adr', ADR, actor='owner', decision='ACCEPT'), 'actor_required')
        self.assertEqual(self.reason(self.approve, 'adr', 'adr-none', decision='ACCEPT'), 'unknown_record')
        self.assertEqual(self.reason(self.approve, 'adr', ADR, rev=3, decision='ACCEPT'), 'stale_revision')
        self.assertEqual(self.reason(self.approve, 'adr', ADR), 'decision_required')
        self.assertEqual(self.reason(self.approve, 'adr', ADR, ref=' '), 'decision_required')
        self.assertEqual(self.reason(self.approve, 'adr', ADR, decision='ACCEPT', ref=''), 'invalid_ref')
        self.assertEqual(self.reason(self.approve, 'adr', ADR, decision='SUPERSEDE'), 'unknown_record')
        self.assertEqual(self.reason(self.approve, 'adr', ADR, decision='SUPERSEDE', by='adr-none'),
                         'unknown_record')
        self.record('plan')
        self.assertEqual(self.reason(self.approve, 'plan', 'plan-main'), 'design_missing')
        self.record('acceptance')
        self.assertEqual(self.reason(self.approve, 'acceptance', 'acc-main'), 'plan_missing')
        self.record('design')
        self.assertEqual(self.reason(self.approve, 'acceptance', 'acc-main'), 'acceptance_blocked')
        with self.s.read() as r:
            self.assertIs(r.adrs(P)[0].status, AdrStatus.PROPOSED)

    def test_the_acceptance_plan_must_name_a_design_that_exists(self):
        self.design_chain('plan')
        body = ac.acceptance_canonical(tac.AccChain().acc())
        self.record('acceptance', body)
        with self.s.transaction() as tx:
            plan = tx.plans(P)[0]
            tx.put_plan(pl.revise(plan, actor=OWNER, expected_revision=plan.revision,
                                  design=pd.DocRef('design-none', 1, 'a' * 64)))
        self.assertEqual(self.reason(self.approve, 'acceptance', 'acc-main'), 'plan_missing')

    def test_adr_decisions(self):
        self.state(PS.DESIGN)
        self.record('adr')
        (acc,) = self.approve('adr', ADR, decision='ACCEPT')
        self.assertIs(acc.status, AdrStatus.ACCEPTED)
        self.record('adr', ar.adr_canonical(ta.adr(id='adr-new', supersedes=ADR)))
        self.approve('adr', 'adr-new', decision='ACCEPT')
        (old,) = self.approve('adr', ADR, rev=acc.revision, decision='SUPERSEDE', by='adr-new')
        self.assertIs(old.status, AdrStatus.SUPERSEDED)
        self.record('adr', ar.adr_canonical(ta.adr(id='adr-drop')))
        (rej,) = self.approve('adr', 'adr-drop', decision='REJECT')
        self.assertIs(rej.status, AdrStatus.REJECTED)
        with self.s.read() as r:
            self.assertEqual({a.id: a.status for a in r.adrs(P)},
                             {ADR: AdrStatus.SUPERSEDED, 'adr-new': AdrStatus.ACCEPTED,
                              'adr-drop': AdrStatus.REJECTED})

    def test_the_full_chain_approves_in_order(self):
        self.design_chain()
        with self.s.read() as r:
            self.assertIs(r.designs(P)[0].state, ar.DesignState.APPROVED)
            self.assertIs(r.plans(P)[0].state, pl.PlanState.APPROVED)
            self.assertIs(r.acceptance_designs(P)[0].state, ac.AcceptanceState.APPROVED)
            self.assertEqual(dw.design_gate(r, P), ())

    def test_the_design_gate_names_what_is_not_approved_now(self):
        self.design_chain()
        with self.s.transaction() as tx:
            plan = tx.plans(P)[0]
            tx.put_plan(pl.revise(plan, actor=OWNER, expected_revision=plan.revision,
                                  tasks=plan.tasks[:2] + (replace(plan.tasks[2], title='Changed'),)))
        with self.s.read() as r:
            found = dw.design_gate(r, P)
        self.assertIn(('plan', 'not_approved'), found)
        self.assertIn(('acceptance', 'not_approved'), found)
        self.assertNotIn(('design', 'not_approved'), found)
        with self.s.transaction() as tx:
            d = tx.designs(P)[0]
            tx.put_design(ar.revise_design(d, actor=OWNER, expected_revision=d.revision,
                                           elements=d.elements[:2] + (replace(d.elements[2], name='Changed'),)))
        with self.s.read() as r:
            found = dw.design_gate(r, P)
        self.assertIn(('design', 'not_approved'), found)
        self.assertIn(('acceptance', 'not_approved'), found)
        self.assertEqual(found, tuple(sorted(set(found))))              # sorted across trace and approval findings

    def test_a_design_gate_with_nothing_recorded(self):
        with self.s.read() as r:
            found = dw.design_gate(r, P)
        self.assertIn(('design', 'missing_record'), found)
        self.assertEqual(found, tuple(sorted(set(found))))
        self.assertNotIn(('design', 'not_approved'), found)

    def test_a_trace_that_is_not_ok_without_a_finding_is_still_blocked(self):
        with self.s.read() as r:
            from mtac.core import trace as ct
            real = ct.report

            class Rep:
                ok, findings = False, ()
            ct.report = lambda *_: Rep()
            try:
                found = dw.design_gate(r, P)
            finally:
                ct.report = real
        self.assertIn(('trace', 'not_traced'), found)

    def test_transitions(self):
        tr = self.tx
        self.assertEqual(self.reason(tr, dw.transition, OWNER, P, PS.APPROVED, ref='TEST-HG03'),
                         'undeclared_transition')
        self.assertEqual(self.reason(tr, dw.transition, AGENT, P, PS.DESIGN, ref='TEST-HG02'), 'owner_required')
        self.assertEqual(self.reason(tr, dw.transition, 'owner', P, PS.DESIGN, ref='TEST-HG02'), 'actor_required')
        self.assertEqual(self.reason(tr, dw.transition, OWNER, P, 'DESIGN', ref='TEST-HG02'), 'invalid_state')
        self.assertEqual(self.reason(tr, dw.transition, OWNER, P, PS.DESIGN, ref=''), 'invalid_ref')
        self.assertEqual(self.reason(tr, dw.transition, OWNER, 'other', PS.DESIGN, ref='TEST-HG02'),
                         'baseline_not_ready')
        self.assertEqual(tr(dw.transition, OWNER, P, PS.DESIGN, ref='TEST-HG02'),
                         (PS.DISCOVERY, PS.DESIGN, 'HG-02'))
        self.assertEqual(self.reason(tr, dw.transition, OWNER, P, PS.APPROVED, ref='TEST-HG03'),
                         'design_gate_blocked')
        self.assertEqual(self.reason(tr, dw.transition, OWNER, P, PS.DISCOVERY, ref='TEST-HG08'),
                         'baseline_active')
        self.record('adr')
        self.approve('adr', ADR, decision='ACCEPT')
        for kind, rid in (('design', 'design-main'), ('plan', 'plan-main'), ('acceptance', 'acc-main')):
            self.record(kind)
            self.approve(kind, rid)
        self.assertEqual(tr(dw.transition, OWNER, P, PS.APPROVED, ref='TEST-HG03'),
                         (PS.DESIGN, PS.APPROVED, 'HG-03'))
        self.assertEqual(self.reason(tr, dw.transition, OWNER, P, PS.DEVELOPMENT, ref='TEST-HG05'),
                         'gate_not_in_phase')
        self.assertEqual(self.reason(tr, dw.transition, AGENT, P, PS.DEVELOPMENT, ref='TEST-HG05'),
                         'owner_required')
        self.assertEqual(tr(dw.transition, OWNER, P, PS.DESIGN, ref='TEST-HG08'), (PS.APPROVED, PS.DESIGN, 'HG-08'))
        with self.s.read() as r:
            history = r.baselines(P)
        self.s.register_baseline(bl.reopen(history, NOW, actor=OWNER, change_ref='CR-1', reason='change'))
        self.assertEqual(tr(dw.transition, OWNER, P, PS.DISCOVERY, ref='TEST-HG08'),
                         (PS.DESIGN, PS.DISCOVERY, 'HG-08'))
        with self.s.read() as r:
            self.assertIs(r.project_state(P), PS.DISCOVERY)
        self.assertEqual(dw.OWNER_GATES, {'HG-02', 'HG-03', 'HG-08'})

    def test_a_refused_transition_changes_nothing(self):
        self.state(PS.DESIGN)
        with self.assertRaises(DomainError):
            self.tx(dw.transition, OWNER, P, PS.APPROVED, ref='TEST-HG03')
        with self.s.read() as r:
            self.assertIs(r.project_state(P), PS.DESIGN)

    def test_current_reads_the_latest_version_of_one_record(self):
        self.state(PS.DESIGN)
        self.record('adr')
        self.record('adr', ar.adr_canonical(replace(ta.adr(), title='Changed')))
        with self.s.read() as r:
            self.assertEqual(dw.current(r, 'adr', P, ADR).version, 2)
            self.assertIsNone(dw.current(r, 'adr', P, 'adr-none'))
            self.assertIsNone(dw.current(r, 'adr', 'other', ADR))
            with self.assertRaises(DomainError):
                dw.current(r, 'risk', P, ADR)


# --- the facade topics (both stores) --------------------------------------------------------------------------------
class FacadeTests:
    def make_store(self):
        return MemoryStore()

    def setUp(self):
        self.s = frozen_store(self.make_store)
        self.n = 0
        self.core = CoreFacade(core_registry(), self.s, lambda: NOW, self.uuid, C_STATE, lambda: 'c' * 64)
        self.b = bodies()

    def uuid(self):
        self.n += 1
        return '00000000-0000-4000-8000-%012d' % self.n

    def rev(self, project=P):
        with self.s.read() as r:
            return r.project_revision(project)

    def cmd(self, topic, caller=C_OWNER, project=P, key=None, **payload):
        key = key or 'k-%d' % self.n
        payload.update({'expected_revision': self.rev(project), 'idempotency_key': key})
        return self.core.dispatch(Command(topic, 1, self.uuid(), self.uuid(), caller, project, payload,
                                          self.rev(project), key))

    def ok(self, topic, caller=C_OWNER, **payload):
        res = self.cmd(topic, caller, **payload)
        self.assertEqual(res.status, RS.SUCCEEDED, (topic, res.error))
        return thaw_json(res.result)

    def refused(self, topic, caller=C_OWNER, **payload):
        res = self.cmd(topic, caller, **payload)
        self.assertEqual(res.status, RS.REJECTED, topic)
        return res.error.code

    def query(self, topic, caller=C_OWNER, project=P, **payload):
        return self.core.query(Query(topic, 1, self.uuid(), self.uuid(), caller, project, payload))

    def events(self, topic):
        return [thaw_json(e.payload) for e in self.core.events(C_READER, 'project:' + P, 0, 1000)
                if e.topic == topic]

    def chain(self):
        self.ok('project.transition', to='DESIGN', approval_ref='TEST-HG02')
        self.ok('design.record', kind='adr', record=self.b['adr'])
        self.ok('design.approve', kind='adr', record_id=ADR, record_revision=0, approval_ref='TEST-DECIDE',
                decision='ACCEPT')
        for kind, rid in (('design', 'design-main'), ('plan', 'plan-main'), ('acceptance', 'acc-main')):
            self.ok('design.record', kind=kind, record=self.b[kind])
            self.ok('design.approve', kind=kind, record_id=rid, record_revision=0, approval_ref='TEST-DECIDE')

    def test_the_design_chain_end_to_end(self):
        self.chain()
        res = self.query('design.trace', C_READER)
        self.assertEqual(res.status, RS.SUCCEEDED, res.error)
        t = thaw_json(res.result)
        self.assertEqual((t['ok'], t['traced'], t['total'], t['findings'], t['project_state']),
                         (True, 1, 1, [], 'DESIGN'))
        self.assertEqual(t['edge_count'], 24)
        self.assertIn(['TASK', 3], t['node_counts'])
        self.assertEqual(res.as_of_sequence, len(self.core.events(C_READER, 'project:' + P, 0, 1000)))
        out = self.ok('project.transition', to='APPROVED', approval_ref='TEST-HG03')
        self.assertEqual(out, {'from_state': 'DESIGN', 'to_state': 'APPROVED', 'gate': 'HG-03'})
        self.assertEqual(self.events('project.state_changed'),
                         [{'from_state': 'DISCOVERY', 'to_state': 'DESIGN', 'gate': 'HG-02',
                           'approval_ref': 'TEST-HG02'},
                          {'from_state': 'DESIGN', 'to_state': 'APPROVED', 'gate': 'HG-03',
                           'approval_ref': 'TEST-HG03'}])
        changed = self.events('design.changed')
        self.assertEqual([(e['kind'], e['state']) for e in changed],
                         [('adr', 'PROPOSED'), ('adr', 'ACCEPTED'), ('design', 'DRAFT'), ('design', 'APPROVED'),
                          ('plan', 'DRAFT'), ('plan', 'APPROVED'), ('acceptance', 'DRAFT'),
                          ('acceptance', 'APPROVED')])
        with self.s.read() as r:
            acc = r.acceptance_designs(P)[0]
            self.assertIs(r.project_state(P), PS.APPROVED)
        self.assertEqual(changed[-1], {'kind': 'acceptance', 'record_id': 'acc-main', 'version': acc.version,
                                       'revision': acc.revision, 'state': 'APPROVED',
                                       'content_hash': acc.content_hash})
        self.assertEqual(self.refused('design.record', kind='plan', record=self.b['plan']), 'contract.phase_closed')

    def test_record_and_approve_results(self):
        self.ok('project.transition', to='DESIGN', approval_ref='TEST-HG02')
        out = self.ok('design.record', kind='adr', record=self.b['adr'])
        with self.s.read() as r:
            adr = r.adrs(P)[0]
        self.assertEqual(out, {'kind': 'adr', 'record_id': ADR, 'version': 1, 'revision': 0,
                               'content_hash': adr.content_hash})
        out = self.ok('design.approve', kind='adr', record_id=ADR, record_revision=0, approval_ref='TEST-DECIDE',
                      decision='ACCEPT')
        with self.s.read() as r:
            adr = r.adrs(P)[0]
        self.assertEqual(out, {'kind': 'adr', 'records': [{'record_id': ADR, 'version': adr.version,
                                                           'revision': adr.revision,
                                                           'content_hash': adr.content_hash}]})

    def test_a_retry_with_the_same_key_replays_the_receipt(self):
        self.ok('project.transition', to='DESIGN', approval_ref='TEST-HG02')
        first = self.cmd('design.record', key='same', kind='adr', record=self.b['adr'])
        again = self.core.dispatch(Command('design.record', 1, self.uuid(), self.uuid(), C_OWNER, P,
                                           {'kind': 'adr', 'record': self.b['adr'], 'expected_revision': 1,
                                            'idempotency_key': 'same'}, 1, 'same'))
        self.assertEqual((again.status, again.receipt_id), (first.status, first.receipt_id))
        with self.s.read() as r:
            self.assertEqual(len(r.adrs(P)), 1)
        self.assertEqual(len(self.events('design.changed')), 1)

    def test_refusals_reach_the_caller_as_contract_codes(self):
        self.assertEqual(self.refused('project.transition', to='APPROVED', approval_ref='TEST-HG03'),
                         'contract.undeclared_transition')
        self.assertEqual(self.refused('design.record', kind='adr', record=self.b['adr']), 'contract.phase_closed')
        self.ok('project.transition', to='DESIGN', approval_ref='TEST-HG02')
        self.assertEqual(self.refused('project.transition', to='APPROVED', approval_ref='TEST-HG03'),
                         'contract.design_gate_blocked')
        self.assertEqual(self.refused('design.approve', kind='adr', record_id=ADR, record_revision=0,
                                      approval_ref='TEST-DECIDE', decision='ACCEPT'), 'contract.unknown_record')
        self.assertEqual(self.refused('design.record', kind='adr', record={'id': ADR}), 'contract.malformed_adr')
        self.assertEqual(self.refused('design.record', kind='risk', record=self.b['adr']),
                         'payload.payload_enum')
        self.assertEqual(self.events('design.changed'), [])
        self.assertEqual(len(self.events('project.state_changed')), 1)

    def test_who_may_call_each_topic(self):
        for caller in (C_READER, C_AGENT, C_OTHER):
            self.assertEqual(self.refused('design.record', caller, kind='adr', record=self.b['adr']), 'auth.denied')
            self.assertEqual(self.refused('project.transition', caller, to='DESIGN', approval_ref='TEST-HG02'),
                             'auth.denied')
            self.assertEqual(self.refused('design.approve', caller, kind='adr', record_id=ADR, record_revision=0,
                                          approval_ref='TEST-DECIDE'), 'auth.denied')
        for caller in (C_AGENT, C_OTHER):
            self.assertEqual(self.query('design.trace', caller).error.code, 'auth.denied')
            self.assertEqual(self.query('design.view', caller, kind='adr', record_id=ADR).error.code,
                             'auth.denied')
        self.assertEqual(self.query('design.trace', C_READER).status, RS.SUCCEEDED)
        with self.s.read() as r:
            self.assertIs(r.project_state(P), PS.DISCOVERY)

    def test_views(self):
        self.chain()
        for kind, rid, head in (('brd', 'brd-main', '# BRD brd-main'), ('prd', 'prd-main', '# PRD prd-main'),
                                ('adr', ADR, '# ADR adr-storage'), ('design', 'design-main', '# Design design-main'),
                                ('backlog', 'plan-main', '# Backlog plan-main')):
            res = self.query('design.view', C_READER, kind=kind, record_id=rid)
            self.assertEqual(res.status, RS.SUCCEEDED, (kind, res.error))
            v = thaw_json(res.result)
            self.assertEqual((v['kind'], v['record_id'], v['version']), (kind, rid, v['version']))
            self.assertTrue(v['markdown'].startswith(head), kind)
        backlog = thaw_json(self.query('design.view', kind='backlog', record_id='plan-main').result)['markdown']
        self.assertIn('## Acceptance (acc-main version 1, APPROVED)', backlog)
        self.assertIn('ac-overlap', backlog)
        res = self.query('design.view', kind='adr', record_id='adr-none')
        self.assertEqual((res.status, res.error.code), (RS.REJECTED, 'design.not_found'))
        self.assertEqual(self.query('design.view', kind='plan', record_id='plan-main').error.code,
                         'payload.payload_enum')

    def test_a_backlog_without_a_single_acceptance_design(self):
        self.ok('project.transition', to='DESIGN', approval_ref='TEST-HG02')
        self.ok('design.record', kind='plan', record=self.b['plan'])
        md = thaw_json(self.query('design.view', kind='backlog', record_id='plan-main').result)['markdown']
        self.assertNotIn('## Acceptance', md)
        other = tac.AccChain().acc(id='acc-other', plan=pd.DocRef('plan-other', 1, 'a' * 64))
        self.ok('design.record', kind='acceptance', record=ac.acceptance_canonical(other))
        md = thaw_json(self.query('design.view', kind='backlog', record_id='plan-main').result)['markdown']
        self.assertNotIn('## Acceptance', md)                          # an acceptance of another plan is not shown
        self.ok('design.record', kind='acceptance', record=self.b['acceptance'])
        md = thaw_json(self.query('design.view', kind='backlog', record_id='plan-main').result)['markdown']
        self.assertIn('## Acceptance (acc-main', md)
        self.ok('design.record', kind='acceptance',
                record=ac.acceptance_canonical(tac.AccChain().acc(id='acc-two')))
        md = thaw_json(self.query('design.view', kind='backlog', record_id='plan-main').result)['markdown']
        self.assertNotIn('## Acceptance', md)                          # two candidates: none is guessed

    def test_a_foreign_project_sees_nothing(self):
        self.chain()
        res = self.query('design.view', C_OTHER, 'other', kind='adr', record_id=ADR)
        self.assertEqual(res.error.code, 'design.not_found')
        t = thaw_json(self.query('design.trace', C_OTHER, 'other').result)
        self.assertEqual((t['ok'], t['total'], t['project_state']), (False, 0, 'DISCOVERY'))

    def test_hg08_reopens_design_for_change(self):
        self.chain()
        self.ok('project.transition', to='APPROVED', approval_ref='TEST-HG03')
        self.ok('project.transition', to='DESIGN', approval_ref='TEST-HG08')
        changed = ar.design_canonical(replace(ta.design(tac.AccChain().base), elements=ta.elements()[:2]))
        out = self.ok('design.record', kind='design', record=changed)
        self.assertEqual(out['version'], 2)
        t = thaw_json(self.query('design.trace').result)
        self.assertFalse(t['ok'])
        self.assertIn({'subject': 'plan->design', 'reason': 'stale_edge'}, t['findings'])
        self.assertEqual(self.refused('project.transition', to='APPROVED', approval_ref='TEST-HG03'),
                         'contract.design_gate_blocked')


class MemoryFacade(FacadeTests, unittest.TestCase):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteFacade(FacadeTests, unittest.TestCase):
    def make_store(self):
        s = SQLiteStore(temp_db(self))
        self.addCleanup(s.close)
        return s

    def test_project_state_survives_a_restart(self):
        path = temp_db(self)
        s = SQLiteStore(path)
        s.register_project(P)
        with s.transaction() as tx:
            self.assertIs(tx.project_state(P), PS.DISCOVERY)
            tx.set_project_state(P, PS.DESIGN)
        s.close()
        s = SQLiteStore(path)
        self.addCleanup(s.close)
        with s.read() as r:
            self.assertIs(r.project_state(P), PS.DESIGN)


class ProjectStateStoreTests:
    def make_store(self):
        return MemoryStore()

    def test_state_defaults_to_discovery_and_is_per_project(self):
        s = fresh_store(self.make_store)
        with s.transaction() as tx:
            self.assertIs(tx.project_state(P), PS.DISCOVERY)
            tx.set_project_state(P, PS.APPROVED)
        with s.read() as r:
            self.assertIs(r.project_state(P), PS.APPROVED)
            self.assertIs(r.project_state('other'), PS.DISCOVERY)

    def test_refusals(self):
        s = fresh_store(self.make_store)
        with s.transaction() as tx:
            for fn, args, why in ((tx.project_state, ('none',), 'unknown_project'),
                                  (tx.set_project_state, ('none', PS.DESIGN), 'unknown_project'),
                                  (tx.set_project_state, (P, 'DESIGN'), 'invalid_state')):
                with self.assertRaises(ContractError) as cm:
                    fn(*args)
                self.assertEqual(cm.exception.reason, why)
        with s.read() as r:
            self.assertIs(r.project_state(P), PS.DISCOVERY)
            with self.assertRaises(ContractError):
                r.set_project_state(P, PS.DESIGN)                 # a read transaction cannot write


class MemoryProjectState(ProjectStateStoreTests, unittest.TestCase):
    pass


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class SQLiteProjectState(ProjectStateStoreTests, unittest.TestCase):
    def make_store(self):
        s = SQLiteStore(temp_db(self))
        self.addCleanup(s.close)
        return s


# --- refusal details (blocked records and gates list every finding) -------------------------------------------------
class RefusalDetailTests(unittest.TestCase):
    def setUp(self):
        self.c = tac.AccChain()

    def findings(self, fn, *args, **kw):
        with self.assertRaises(DomainError) as cm:
            fn(*args, actor=OWNER, expected_revision=0, ref='TEST-DECIDE', **kw)
        self.assertTrue(cm.exception.reason.endswith('_blocked'), cm.exception.reason)
        return cm.exception.findings

    def test_each_blocked_approval_carries_every_finding(self):
        c, model = self.c, cf.demo_model(P)
        b = draft_brd(model)
        b = replace(b, stakeholders=(replace(b.stakeholders[0], intent_ids=('i-booking',)),))
        self.assertEqual(self.findings(ba.approve, b, model), tuple(ba.blockers(b, model)))
        prd = draft_prd(cf.demo_brd(P))
        args = (cf.demo_brd(P), model, (), NOW)
        self.assertEqual(self.findings(pd.approve, prd, *args), tuple(pd.blockers(prd, *args)))
        adr = ta.adr(requirement_ids=('r-none',))
        self.assertEqual(self.findings(ar.accept_adr, adr, c.base, ()), tuple(ar.adr_blockers(adr, c.base)))
        d = ta.design(c.base)
        self.assertEqual(self.findings(ar.approve_design, d, (), c.base), tuple(ar.design_blockers(d, (), c.base)))
        gap = c.plan(tasks=tp.tasks()[:1])
        self.assertEqual(self.findings(pl.approve, gap, c.design, c.adrs, c.base, c.prd),
                         tuple(pl.blockers(gap, c.design, c.adrs, c.base, c.prd)))
        acc = c.acc(criteria=(tac.crit(tasks=('t-model',)),))
        self.assertEqual(self.findings(ac.approve, acc, *c.args()), tuple(ac.blockers(acc, *c.args())))
        self.assertGreater(len(pl.blockers(gap, c.design, c.adrs, c.base, c.prd)), 1)   # more than the first one

    def test_a_domain_error_has_no_findings_by_default(self):
        self.assertEqual(DomainError('x').findings, ())
        self.assertEqual(DomainError('x', 's', findings=[('a', 'b')]).findings, (('a', 'b'),))

    def test_error_details_are_validated(self):
        ok = ErrorInfo('contract.plan_blocked', ErrorClass.BLOCKED, 'Blocked.',
                       (('requirement:r-return', 'requirement_not_planned'), ('test:tests/t.py::test_A', 'x_y')))
        self.assertEqual(len(ok.details), 2)
        self.assertEqual(ErrorInfo('a.b', ErrorClass.FATAL, 'm').details, ())
        for bad in ([('a', 'b')], (('a', 'b', 'c'),), (('a',),), (('has space', 'b'),), (('ห้อง', 'b'),),
                    (('a', 'Bad'),), (('a', 1),), ((1, 'b'),), (['a', 'b'],), (('', 'b'),),
                    tuple(('s%d' % i, 'r') for i in range(MAX_DETAILS + 1))):
            with self.assertRaises(ContractError) as cm:
                ErrorInfo('a.b', ErrorClass.BLOCKED, 'm', bad)
            self.assertEqual(cm.exception.reason, 'invalid_error_details', bad)
        self.assertEqual(len(ErrorInfo('a.b', ErrorClass.BLOCKED, 'm',
                                       tuple(('s%d' % i, 'r') for i in range(MAX_DETAILS))).details), MAX_DETAILS)

    def test_the_refusal_reply(self):
        plain = facade_refusal(DomainError('phase_closed', 'adr'))
        self.assertEqual((plain.code, plain.error_class, plain.safe_message, plain.details),
                         ('contract.phase_closed', ErrorClass.FATAL, 'Invalid request.', (('adr', 'phase_closed'),)))
        self.assertEqual(facade_refusal(DomainError('actor_required')).details, ())          # no field named
        self.assertEqual(facade_refusal(DomainError('invalid_text', 'a field')).details, ())  # not a field name
        r = facade_refusal(DomainError('plan_blocked', 'x', findings=[('t-a', 'unknown_element'), ('r-b', 'y')]))
        self.assertEqual((r.code, r.error_class, r.details), ('contract.plan_blocked', ErrorClass.BLOCKED,
                                                             (('t-a', 'unknown_element'), ('r-b', 'y'))))
        self.assertEqual(r.safe_message, 'Blocked by 2 finding(s); each is listed in details.')
        many = facade_refusal(DomainError('plan_blocked', findings=[('t-%d' % i, 'r') for i in range(150)]))
        self.assertEqual(len(many.details), MAX_DETAILS)
        self.assertEqual(many.details[-1], ('details', 'incomplete'))
        self.assertEqual(many.details[:3], (('t-0', 'r'), ('t-1', 'r'), ('t-2', 'r')))
        self.assertIn('150 finding(s)', many.safe_message)
        exact = facade_refusal(DomainError('plan_blocked', findings=[('t-%d' % i, 'r') for i in range(MAX_DETAILS)]))
        self.assertEqual((len(exact.details), exact.details[-1]), (MAX_DETAILS, ('t-99', 'r')))
        odd = facade_refusal(DomainError('plan_blocked', findings=[('t-a', 'r'), ('a b', 'r'), ('t-c', 'r')]))
        self.assertEqual(odd.details, (('t-a', 'r'), ('t-c', 'r'), ('details', 'incomplete')))
        self.assertEqual(facade_refusal(ContractError('unknown_project', 'p')).details, (('p', 'unknown_project'),))


class RefusalFacadeTests(unittest.TestCase):
    def setUp(self):
        FacadeTests.setUp(self)

    make_store, uuid, rev, cmd, ok, refused = (FacadeTests.make_store, FacadeTests.uuid, FacadeTests.rev,
                                               FacadeTests.cmd, FacadeTests.ok, FacadeTests.refused)

    def test_a_blocked_approval_and_gate_list_their_findings(self):
        self.ok('project.transition', to='DESIGN', approval_ref='TEST-HG02')
        res = self.cmd('project.transition', to='APPROVED', approval_ref='TEST-HG03')
        with self.s.read() as r:
            gate = dw.design_gate(r, P)
        self.assertEqual((res.error.code, res.error.error_class, res.error.details),
                         ('contract.design_gate_blocked', ErrorClass.BLOCKED, gate))
        self.ok('design.record', kind='adr', record=self.b['adr'])
        self.ok('design.approve', kind='adr', record_id=ADR, record_revision=0, approval_ref='TEST-DECIDE',
                decision='ACCEPT')
        self.ok('design.record', kind='design', record=self.b['design'])
        self.ok('design.approve', kind='design', record_id='design-main', record_revision=0,
                approval_ref='TEST-DECIDE')
        gap = tac.AccChain().plan(tasks=tp.tasks()[:1])
        self.ok('design.record', kind='plan', record=pl.plan_canonical(gap))
        res = self.cmd('design.approve', kind='plan', record_id='plan-main', record_revision=0,
                       approval_ref='TEST-DECIDE')
        with self.s.read() as r:
            want = tuple(pl.blockers(r.plans(P)[0], r.designs(P)[0], r.adrs(P), r.active_baseline(P),
                                     r.product_definitions(P)[0]))
        self.assertEqual(res.error.details, want)
        self.assertGreater(len(want), 1)
        self.assertEqual(res.error.safe_message, 'Blocked by %d finding(s); each is listed in details.' % len(want))
        out = io.StringIO()
        code = cli.main(['design', 'approve', '--kind', 'plan', '--record-id', 'plan-main', '--record-revision',
                         '0', '--approval-ref', 'TEST-DECIDE', '--project', P, '--expected-revision',
                         str(self.rev()), '--key', 'k-cli'], lambda: (self.core, C_OWNER, self.uuid, lambda: None),
                        out)
        err = json.loads(out.getvalue())['error']
        self.assertEqual((code, err['class']), (3, 'BLOCKED'))
        self.assertEqual(err['details'], [{'subject': a, 'reason': b} for a, b in want])
        out = io.StringIO()
        cli.main(['design', 'view', '--project', P, '--kind', 'adr', '--record-id', 'adr-none'],
                 lambda: (self.core, C_OWNER, self.uuid, lambda: None), out)
        self.assertNotIn('details', json.loads(out.getvalue())['error'])


# --- the Markdown views --------------------------------------------------------------------------------------------
class ViewTests(unittest.TestCase):
    def setUp(self):
        self.c = tac.AccChain()

    def test_escape(self):
        self.assertEqual(dv.esc('a | b\n# c [x](y) *z* _w_ `v` <h> \\'),
                         'a \\| b \\# c \\[x\\](y) \\*z\\* \\_w\\_ \\`v\\` \\<h\\> \\\\')
        self.assertEqual(dv.esc(3), '3')

    def test_every_view_starts_with_the_record_identity(self):
        for rec, title in ((cf.demo_brd(P), 'BRD'), (self.c.prd, 'PRD'), (self.c.adrs[0], 'ADR'),
                           (self.c.design, 'Design')):
            md = dv.render(rec)
            self.assertTrue(md.startswith('# %s %s\n' % (title, rec.id)), title)
            self.assertIn('- **Project:** %s' % P, md)
            self.assertIn('- **Version:** %d (revision %d)' % (rec.version, rec.revision), md)
            self.assertIn('- **Content hash:** `%s`' % rec.content_hash, md)
            self.assertIn('- **Approval:** %s by owner' % rec.approval.ref, md)
        self.assertIn('- **Approval:** none', dv.render(ta.adr()))

    def test_view_content(self):
        brd = dv.render(cf.demo_brd(P))
        self.assertIn('| s-staff | Front-desk staff | Book rooms without conflicts | HIGH | i-staff |', brd)
        self.assertIn('| o-no-double |', brd)
        self.assertNotIn('## Constraints', brd)
        self.assertNotIn('## Assumptions', brd)
        prd = dv.render(self.c.prd)
        self.assertIn('- **BRD:** brd-main version 1', prd)
        self.assertIn('| x-billing | No billing or payments | Not asked for in the brief | - |', prd)
        adr = dv.render(self.c.adrs[0])
        self.assertIn('- **State:** ACCEPTED', adr)
        self.assertIn('- **Chosen:** opt-sqlite', adr)
        self.assertIn('- **Supersedes:** -', adr)
        self.assertIn('## Decision matrix', adr)
        design = dv.render(self.c.design)
        self.assertIn('- **Baseline:** seq %d, `%s`' % (self.c.base.seq, self.c.base.content_hash), design)
        self.assertIn('| c-booking | COMPONENT | Booking service | Refuses overlapping bookings | r-booking | '
                      'adr-storage |', design)

    def test_brd_assumptions_and_constraints_are_shown(self):
        brd = cf.demo_brd(P)
        brd = replace(brd, constraints=(ba.Constraint('k-1', 'Runs offline', ('i-booking',)),),
                      assumptions=(ba.Assumption('a-1', 'Staff use one desk', 'Small hotel', ('i-booking',)),))
        md = dv.render_brd(brd)
        self.assertIn('| k-1 | Runs offline | i-booking |', md)
        self.assertIn('| a-1 | Staff use one desk | Small hotel | UNDECIDED |', md)

    def test_backlog(self):
        acc = self.c.approve_acc()
        md = dv.render_backlog(self.c.p, acc)
        rows = [line for line in md.splitlines() if line.startswith('| t-')]
        self.assertEqual([r.split(' | ')[0] for r in rows], ['| t-model', '| t-store', '| t-service'])
        self.assertIn('ac-overlap', rows[0])
        self.assertIn(dv.esc('%s::%s' % (tac.FILE, tac.TEST)), rows[0])
        self.assertIn('30-90 min', rows[0])
        self.assertIn('| wp-core | Booking core | wp-root |', md)
        bare = dv.render_backlog(self.c.p)
        self.assertNotIn('## Acceptance', bare)
        self.assertTrue(all(r.endswith('| - | - |') for r in bare.splitlines() if r.startswith('| t-')))

    def test_a_cyclic_draft_is_shown_unordered(self):
        tasks = (tp.task('t-b', deps=('t-a',)), tp.task('t-a', deps=('t-b',)))
        md = dv.render_backlog(self.c.plan(tasks=tasks))
        rows = [line.split(' | ')[0] for line in md.splitlines() if line.startswith('| t-')]
        self.assertEqual(rows, ['| ' + t.id for t in self.c.plan(tasks=tasks).tasks])   # record order, unordered

    def test_record_text_cannot_open_markdown_of_its_own(self):
        adr = ta.adr(title='Store | # [link](x)', context='line one\n\n# heading')
        md = dv.render(adr)
        self.assertIn('## Store \\| \\# \\[link\\](x)', md)
        self.assertIn('**Context.** line one \\# heading', md)
        self.assertNotIn('\n# heading', md)

    def test_only_known_records_have_a_view(self):
        with self.assertRaises(DomainError) as cm:
            dv.render(self.c.p)
        self.assertEqual(cm.exception.reason, 'no_view')


# --- the CLI --------------------------------------------------------------------------------------------------------
class CliTests(unittest.TestCase):
    def setUp(self):
        self.s = frozen_store(memory)
        self.n = 0
        self.core = CoreFacade(core_registry(), self.s, lambda: NOW, self.uuid, C_STATE, lambda: 'c' * 64)
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def uuid(self):
        self.n += 1
        return '00000000-0000-4000-8000-%012d' % self.n

    def run_cli(self, *argv, caller=C_OWNER):
        out = io.StringIO()
        code = cli.main(list(argv), lambda: (self.core, caller, self.uuid, lambda: None), out)
        return code, json.loads(out.getvalue())

    def rev(self):
        with self.s.read() as r:
            return str(r.project_revision(P))

    def mut(self, *argv):
        return self.run_cli(*argv, '--project', P, '--expected-revision', self.rev(), '--key', 'k-%d' % self.n)

    def file(self, name, data):
        path = os.path.join(self.dir.name, name)
        with open(path, 'wb') as fh:
            fh.write(data)
        return path

    def test_record_approve_transition_trace_and_view(self):
        code, out = self.mut('project', 'transition', '--to', 'DESIGN', '--approval-ref', 'TEST-HG02')
        self.assertEqual((code, out['result']['gate']), (0, 'HG-02'))
        path = self.file('adr.json', json.dumps(bodies()['adr']).encode('utf-8'))
        code, out = self.mut('design', 'record', '--kind', 'adr', '--file', path)
        self.assertEqual((code, out['status'], out['result']['version']), (0, 'SUCCEEDED', 1))
        self.assertIn('receipt_id', out)
        code, out = self.mut('design', 'approve', '--kind', 'adr', '--record-id', ADR, '--record-revision', '0',
                             '--approval-ref', 'TEST-DECIDE', '--decision', 'ACCEPT')
        self.assertEqual(code, 0, out)
        code, out = self.mut('design', 'approve', '--kind', 'adr', '--record-id', ADR, '--record-revision', '1',
                             '--approval-ref', 'TEST-DECIDE', '--decision', 'SUPERSEDE', '--by', 'adr-none')
        self.assertEqual((code, out['error']['code']), (3, 'contract.unknown_record'))
        path = self.file('new.json', json.dumps(ar.adr_canonical(ta.adr(id='adr-new', supersedes=ADR))).encode())
        self.assertEqual(self.mut('design', 'record', '--kind', 'adr', '--file', path)[0], 0)
        self.assertEqual(self.mut('design', 'approve', '--kind', 'adr', '--record-id', 'adr-new',
                                  '--record-revision', '0', '--approval-ref', 'TEST-DECIDE', '--decision',
                                  'ACCEPT')[0], 0)
        code, out = self.mut('design', 'approve', '--kind', 'adr', '--record-id', ADR, '--record-revision', '1',
                             '--approval-ref', 'TEST-DECIDE', '--decision', 'SUPERSEDE', '--by', 'adr-new')
        self.assertEqual(code, 0, out)
        with self.s.read() as r:
            self.assertIs(dw.current(r, 'adr', P, ADR).status, AdrStatus.SUPERSEDED)
        code, out = self.run_cli('design', 'trace', '--project', P, caller=C_READER)
        self.assertEqual((code, out['result']['project_state']), (0, 'DESIGN'))
        self.assertIn('as_of_sequence', out)
        code, out = self.run_cli('design', 'view', '--project', P, '--kind', 'adr', '--record-id', ADR,
                                 caller=C_READER)
        self.assertEqual(code, 0)
        self.assertTrue(out['result']['markdown'].startswith('# ADR adr-storage'))
        code, out = self.mut('project', 'transition', '--to', 'APPROVED', '--approval-ref', 'TEST-HG03')
        self.assertEqual((code, out['error']['code']), (3, 'contract.design_gate_blocked'))

    def test_a_file_that_is_not_utf8_json_is_a_usage_error(self):
        self.mut('project', 'transition', '--to', 'DESIGN', '--approval-ref', 'TEST-HG02')
        for name, data in (('bad.json', b'{not json'), ('bin.json', b'\xff\xfe{}')):
            code, out = self.mut('design', 'record', '--kind', 'adr', '--file', self.file(name, data))
            self.assertEqual((code, out['error']['code']), (2, 'cli.unreadable_document'), name)
        code, out = self.mut('design', 'record', '--kind', 'adr', '--file', os.path.join(self.dir.name, 'none'))
        self.assertEqual(code, 2)
        code, out = self.mut('design', 'record', '--kind', 'adr', '--file', self.file('list.json', b'[1]'))
        self.assertEqual((code, out['error']['code']), (3, 'payload.payload_type'))
        with self.s.read() as r:
            self.assertEqual(r.adrs(P), ())

    def test_usage_errors(self):
        out = io.StringIO()
        for argv in (['design', 'record', '--kind', 'risk', '--file', 'x', '--project', P,
                      '--expected-revision', '0', '--key', 'k'],
                     ['design', 'view', '--project', P, '--kind', 'plan', '--record-id', 'x'],
                     ['project', 'transition', '--to', 'DEVELOPMENT', '--approval-ref', 'r', '--project', P,
                      '--expected-revision', '0', '--key', 'k']):
            with open(os.devnull, 'w') as null:
                stderr, sys.stderr = sys.stderr, null
                try:
                    self.assertEqual(cli.main(argv, lambda: self.fail('opened'), out), 2, argv)
                finally:
                    sys.stderr = stderr


if __name__ == '__main__':
    unittest.main()
