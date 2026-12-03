"""Synthetic frozen-contract, manifest and design-chain fixtures (WP-P03-05, WP-P05-00, WP-P05-02). Hash values are
computed, not invented."""
import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

from mtac.domain import baseline as bl                                                   # noqa: E402
from mtac.domain import business as ba                                                   # noqa: E402
from mtac.domain import interview as iv                                                  # noqa: E402
from mtac.domain import product as pd                                                    # noqa: E402
from mtac.domain.brief import Brief, BriefSource, SourceKind, SourceSpan                 # noqa: E402
from mtac.domain.common import Actor, ActorKind                                          # noqa: E402
from mtac.domain.intent import Dimension, IntentItem, IntentKind, IntentModel            # noqa: E402
from mtac.domain.contract import ProviderRef, RequirementRef, RunContract                # noqa: E402
from mtac.domain.manifest import Manifest, ManifestKind                                  # noqa: E402
from mtac.domain.requirement import Requirement, RequirementState, transition            # noqa: E402

CONFIG_HASH = hashlib.sha256(b'synthetic effective configuration').hexdigest()
DEADLINE = datetime(2999, 1, 1, tzinfo=timezone.utc)
POLICY_FILES = {'policy/security.toml': b'auto_merge = false\n', 'policy/network.toml': b'egress = "deny"\n'}
ACCEPTANCE_FILES = {'tests/test_acceptance.py': b'def test_room_booking():\n    assert True\n'}
SSOT_FILES = {'ssot/requirements.md': b'r-booking: a room cannot be booked twice for the same slot\n'}
OWNER = Actor(ActorKind.OWNER, 'owner')
DESIGN_AT = datetime(2026, 12, 3, 9, 0, tzinfo=timezone.utc)
DESIGN_REF = 'TEST-HG02'                 # synthetic design approvals; not an owner decision
BRIEF_TEXT = 'Front-desk staff book meeting rooms. A room must never be booked twice for the same slot.'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def manifest(project_id, kind, files):
    return Manifest(project_id, kind, tuple((p, sha(b)) for p, b in files.items()))


def policy_manifest(project_id):
    return manifest(project_id, ManifestKind.POLICY, POLICY_FILES)


def acceptance_manifest(project_id):
    return manifest(project_id, ManifestKind.ACCEPTANCE, ACCEPTANCE_FILES)


def ssot_manifest(project_id):
    return manifest(project_id, ManifestKind.SSOT, SSOT_FILES)


def demo_requirement(project_id, statement='A room cannot be booked twice for the same slot.'):
    """The approved requirement the demo contract freezes: captured, confirmed, then approved by the owner."""
    req = Requirement(project_id, 'r-booking', statement, ('i-booking',), RequirementState.CAPTURED)
    req, _ = transition(req, RequirementState.CONFIRMED, actor=OWNER, expected_revision=0, ref='MAC-APP-012')
    req, _ = transition(req, RequirementState.APPROVED, actor=OWNER, expected_revision=1, ref='MAC-APP-012')
    return req


def requirement_ref(req):
    return RequirementRef(req.id, req.version, req.content_hash)


def demo_contract(project_id, config_hash=CONFIG_HASH, **overrides):
    terms = dict(
        project_id=project_id, profile='STANDARD',
        requirements=(requirement_ref(demo_requirement(project_id)),),
        intent_hash=demo_model(project_id).content_hash, ssot_hash=ssot_manifest(project_id).hash,
        policy_manifest_hash=policy_manifest(project_id).hash,
        acceptance_manifest_hash=acceptance_manifest(project_id).hash,
        base_commit='1' * 40, provider=ProviderRef('codex-cli', '0.147.0', sha(b'capabilities')),
        config_revision=0, config_hash=config_hash, max_runtime_seconds=3600, deadline=DEADLINE, max_attempts=3,
        permitted_actions=('workspace.write', 'tests.run'), approval_refs=('MAC-APP-012',),
        publication_scope='none')
    terms.update(overrides)
    return RunContract(**terms)


def _span(fragment):
    start = BRIEF_TEXT.index(fragment)
    return (SourceSpan('src-brief', start, start + len(fragment)),)


def demo_model(project_id):
    """The intent model behind the demo: one business objective and one stakeholder, both stated in the brief."""
    brief = Brief(project_id).add(BriefSource(project_id, 'src-brief', SourceKind.CONVERSATION, 'Owner brief',
                                              BRIEF_TEXT, 'synthetic chat turn 1', DESIGN_AT))
    model = IntentModel(brief)
    for item in (IntentItem(project_id, 'i-booking', Dimension.BUSINESS_OBJECTIVES, IntentKind.EXPLICIT,
                            'No room is booked twice for the same slot', _span('never be booked twice')),
                 IntentItem(project_id, 'i-staff', Dimension.STAKEHOLDERS, IntentKind.EXPLICIT,
                            'Front-desk staff book rooms', _span('Front-desk staff'))):
        model = model.add(item)
    return model


def demo_brd(project_id, model=None):
    """The owner-approved BRD derived from the demo model."""
    model = model or demo_model(project_id)
    brd = ba.BusinessAnalysis(
        project_id, 'brd-main', model.content_hash,
        (ba.Stakeholder('s-staff', 'Front-desk staff', 'Book rooms without conflicts', ba.Influence.HIGH,
                        ('i-staff',)),),
        (ba.Objective('o-no-double', 'No room is booked twice for the same slot',
                      'Overlapping bookings per quarter', '0', ('s-staff',), ('i-booking',)),))
    return ba.approve(brd, model, actor=OWNER, expected_revision=0, ref=DESIGN_REF)


def demo_prd(project_id, brd=None, model=None, requirements=None):
    """The owner-approved PRD: one scope item that serves the objective and realizes the demo requirement."""
    model = model or demo_model(project_id)
    brd = brd or demo_brd(project_id, model)
    requirements = requirements if requirements is not None else (demo_requirement(project_id),)
    prd = pd.ProductDefinition(project_id, 'prd-main', pd.DocRef(brd.id, brd.version, brd.content_hash),
                               (pd.ScopeItem('sc-booking', 'Book a room for a slot; refuse an overlapping booking',
                                             ('o-no-double',), ('r-booking',)),),
                               (pd.Exclusion('x-billing', 'No billing or payments', 'Not asked for in the brief'),))
    return pd.approve(prd, brd, model, requirements, DESIGN_AT, actor=OWNER, expected_revision=0, ref=DESIGN_REF)


def demo_readiness(project_id, requirements):
    """The interview state behind HG-02: the owner answered the Q1 business outcome question."""
    q = iv.Question(project_id, 'q-outcome', iv.Tier.Q1, 'business.outcome', 'What outcome matters most?',
                    sha(b'outcome context'))
    a = iv.Answer(project_id, 'q-outcome', 'business.outcome', q.context_hash, 'No double bookings', OWNER,
                  DESIGN_REF)
    return iv.baseline_readiness(project_id, requirements, (q,), (a,))


def demo_baseline(project_id, history=()):
    """The owner's HG-02 freeze of the demo design chain."""
    model, req = demo_model(project_id), demo_requirement(project_id)
    brd = demo_brd(project_id, model)
    prd = demo_prd(project_id, brd, model, (req,))
    return bl.freeze(model, brd, prd, (req,), demo_readiness(project_id, (req,)), DESIGN_AT, history=history,
                     actor=OWNER, ref=DESIGN_REF)


def register_design(store, project_id):
    """Trusted setup of the design chain: intent model, approved BRD and PRD, and the HG-02 baseline freeze."""
    model = demo_model(project_id)
    store.register_intent_model(model)
    store.register_business_analysis(demo_brd(project_id, model))
    store.register_product_definition(demo_prd(project_id))
    with store.read() as r:
        history = r.baselines(project_id)
    store.register_baseline(demo_baseline(project_id, history))


def register_baseline(store, project_id):
    """Trusted setup of what a contract is checked against at run start, other than the contract itself: the approved
    SSOT manifest, the approved requirement (WP-P05-00, TRACE-01) and the HG-02 baseline (WP-P05-02)."""
    store.register_manifest(ssot_manifest(project_id))
    store.register_requirement(demo_requirement(project_id))
    register_design(store, project_id)


def register_demo(store, project_id, config_hash=CONFIG_HASH):
    """Trusted setup: approved manifests and requirement, plus the approved contract; returns the contract hash."""
    store.register_manifest(policy_manifest(project_id))
    store.register_manifest(acceptance_manifest(project_id))
    register_baseline(store, project_id)
    return store.register_contract(demo_contract(project_id, config_hash))
