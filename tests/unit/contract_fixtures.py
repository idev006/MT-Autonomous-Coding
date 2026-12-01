"""Synthetic frozen-contract and manifest fixtures (WP-P03-05). Hash values are computed, not invented."""
import hashlib
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

from mtac.domain.contract import ProviderRef, RequirementRef, RunContract                # noqa: E402
from mtac.domain.manifest import Manifest, ManifestKind                                  # noqa: E402

CONFIG_HASH = hashlib.sha256(b'synthetic effective configuration').hexdigest()
DEADLINE = datetime(2999, 1, 1, tzinfo=timezone.utc)
POLICY_FILES = {'policy/security.toml': b'auto_merge = false\n', 'policy/network.toml': b'egress = "deny"\n'}
ACCEPTANCE_FILES = {'tests/test_acceptance.py': b'def test_room_booking():\n    assert True\n'}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def manifest(project_id, kind, files):
    return Manifest(project_id, kind, tuple((p, sha(b)) for p, b in files.items()))


def policy_manifest(project_id):
    return manifest(project_id, ManifestKind.POLICY, POLICY_FILES)


def acceptance_manifest(project_id):
    return manifest(project_id, ManifestKind.ACCEPTANCE, ACCEPTANCE_FILES)


def demo_contract(project_id, config_hash=CONFIG_HASH, **overrides):
    terms = dict(
        project_id=project_id, profile='STANDARD',
        requirements=(RequirementRef('r-booking', 1, sha(b'r-booking v1')),),
        intent_hash=sha(b'intent'), ssot_hash=sha(b'ssot'),
        policy_manifest_hash=policy_manifest(project_id).hash,
        acceptance_manifest_hash=acceptance_manifest(project_id).hash,
        base_commit='1' * 40, provider=ProviderRef('codex-cli', '0.147.0', sha(b'capabilities')),
        config_revision=0, config_hash=config_hash, max_runtime_seconds=3600, deadline=DEADLINE, max_attempts=3,
        permitted_actions=('workspace.write', 'tests.run'), approval_refs=('MAC-APP-012',),
        publication_scope='none')
    terms.update(overrides)
    return RunContract(**terms)


def register_demo(store, project_id, config_hash=CONFIG_HASH):
    """Trusted setup: approved manifests plus the approved contract; returns the contract hash."""
    store.register_manifest(policy_manifest(project_id))
    store.register_manifest(acceptance_manifest(project_id))
    return store.register_contract(demo_contract(project_id, config_hash))
