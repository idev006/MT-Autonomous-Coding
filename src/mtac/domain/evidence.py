"""Evidence manifest (TD-016 rev 2; blueprint §8 evidence manifest; EVIDENCE_PROTOCOL; MAC-013 EVD-01).

One frozen record that binds a gate decision to everything MTAC can observe about it: requirement versions, base and
candidate commit and tree, contract/suite/policy/config hashes, the verification environment and command identity,
exit code and counts, report and output hashes, the runtime seal and the journal chain head BEFORE the
`evidence.recorded` event. Fields MTAC cannot observe (reviewer, remote SHA, base tree) are None, never invented.
`manifest_hash` is the canonical hash of `canonical()`; the store keeps the canonical JSON so a later reader can
re-derive the hash (MAJOR-6).
"""
from dataclasses import asdict, dataclass

from mtac.domain.common import DomainError, canonical_hash

MANIFEST_VERSION = 1


@dataclass(frozen=True)
class EvidenceManifest:
    project_id: str
    run_id: str
    task_id: object
    scope: str                          # FULL or TASK
    requirements: tuple                 # ((requirement_id, version, content_hash), ...) from the frozen contract
    base_commit: object
    base_tree: object                   # not observed by the gate: None
    candidate_sha: str
    candidate_tree: object
    contract_hash: str
    suite_hash: str
    policy_hash: str
    config_hash: str
    environment_sha256: object
    collector_sha256: object
    python_version: object
    platform: object
    expected_set_sha256: object         # command identity: the static expected set, plus the collector hash and the
                                        # environment hash (interpreter, flags, env names: oracle_runner)
    verification_id: str
    exit_code: object
    counts: tuple                       # (expected, reported, passed, failed, errors, skipped, other)
    report_sha256: object
    output_sha256: object
    runtime_seal_sha256: object
    chain_seq: int
    chain_head: str
    gate: str                           # PASSED (only a passing gate records a manifest)
    reviewer: object = None             # MTAC does not observe a human reviewer
    remote_sha: object = None           # P09
    version: int = MANIFEST_VERSION

    def __post_init__(self):
        if self.scope not in ('FULL', 'TASK') or self.gate != 'PASSED':
            raise DomainError('invalid_manifest', 'scope')
        if type(self.chain_seq) is not int or self.chain_seq < 1:
            raise DomainError('invalid_manifest', 'chain_seq')

    def canonical(self):
        d = asdict(self)
        d['requirements'] = [list(r) for r in self.requirements]
        d['counts'] = list(self.counts)
        return d

    @property
    def manifest_hash(self):
        return canonical_hash(self.canonical())


def manifest_from_canonical(data):
    d = dict(data)
    d['requirements'] = tuple(tuple(r) for r in d['requirements'])
    d['counts'] = tuple(d['counts'])
    return EvidenceManifest(**d)


def binding_findings(scope, verification, candidate_sha, contract_hash, suite_hash, trees):
    """TD-016 item 3: reasons the evidence does not bind to this candidate. `verification` is the test.completed
    payload the gate relies on; `trees` the trees recorded by `candidate.created` for this candidate in this run."""
    out = []
    v = verification
    if v['candidate_sha'] != candidate_sha:
        out.append('verification_candidate')
    if v['contract_hash'] != contract_hash:
        out.append('verification_contract')
    if v['suite_hash'] != suite_hash:
        out.append('verification_suite')
    if not v.get('expected'):
        out.append('zero_tests')
    if scope == 'FULL' and v['status'] == 'PASSED' and (
            v['failed'] or v['errors'] or v['skipped'] or v['other'] or
            v['passed'] != v['expected'] or v['reported'] != v['expected']):
        out.append('nonpass_counts')                 # MAJOR-5: FULL scope only (TD-006 C2 for TASK scope)
    if not trees:
        out.append('candidate_unrecorded')
    elif len(set(trees)) > 1:
        out.append('candidate_tree_conflict')
    return tuple(out)
