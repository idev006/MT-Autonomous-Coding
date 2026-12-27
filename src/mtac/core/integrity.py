"""IntegrityGuard (SEC-07; ADV-10 active-policy edit, ADV-11 acceptance-test edit).

Compares a protected tree as it is *now* with the approved manifest the trusted store holds. Any changed, missing or
extra file, or a tree that cannot be read safely, is a violation: the guard publishes a durable
`security.policy_violation` event under the security-governor identity and returns the findings, and callers must
stop the affected work (no run start, no verification, no gate). Findings never contain file contents.

Detection is the second line: the first is OS isolation (ADR-007), which keeps policy and oracle files outside the
candidate's write reach. WP-P03-09 places the protected suite and every verification area under the trusted data
directory (never the workspace root), and the TrustedVerifier calls this guard before and after each run.
"""
from mtac.domain.manifest import Findings, compare
from mtac.ports.messages import ContractError, Role


class IntegrityGuard:
    def __init__(self, facade, store, hasher, identity):
        if not identity.has(Role.SECURITY_GOVERNOR):
            raise ContractError('security_identity_required', 'identity')
        self._facade, self._store, self._hasher, self._identity = facade, store, hasher, identity

    def verify(self, project_id, kind, root, base, correlation_id):
        with self._store.read() as r:
            manifest = r.active_manifest(project_id, kind)
        if manifest is None:
            raise ContractError('no_approved_manifest', kind.value)
        try:
            findings = compare(manifest, self._hasher.snapshot(root, base))
        except ContractError as exc:
            findings = Findings(unreadable=exc.reason)
        if not findings.ok:
            self._facade.publish(self._identity, 'security.policy_violation', project_id, None, {
                'kind': 'MANIFEST', 'manifest_kind': kind.value, 'manifest_hash': manifest.hash,
                'changed': len(findings.changed), 'missing': len(findings.missing), 'extra': len(findings.extra),
                'finding': findings.unreadable or 'tree.mismatch', 'task_id': None, 'attempt_id': None},
                correlation_id)                                            # TD-009: v2, kind MANIFEST
        return findings
