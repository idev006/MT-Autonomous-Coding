# Evidence, progress and checkpoint protocol

For each task record: task ID; requirement IDs; approved baseline/ADR; phase/gate; scope; exact base and candidate SHA/tree; environment OS/Python/dependency/provider versions; test suite SHA/hash; command and working directory; start/end UTC; exit; executed/pass/fail/skip counts; expected oracle; observed outputs; sanitized evidence SHA-256; limitations; reviewer identity and method; next action. Do not put credentials, private prompt contents, raw customer data or protected acceptance secrets in public GitHub. Keep private raw evidence in scoped storage and publish sanitized summary only. Label AI self-review as such.

Status vocabulary: NOT_RUN, BLOCKED, UNKNOWN, FAIL, PASS, QUARANTINED. PARTIAL is progress metadata, never a gate pass. Separate Linux, Windows, offline/mock, real provider, benchmark and acceptance denominators. Skips are not passes. Record previous failed attempts and fixes. All mandatory gates AND together; no averaging. Preserve source RTM, update derived evidence ledger and add source/test references only when verified. Distinguish documentation completion from software completion.

Work locally -> freeze candidate -> independent tests -> commit -> verify -> authorized phase branch -> actual remote SHA/CI -> human merge -> update handover. Check checkpoint readiness every completed verified work package or 60 minutes of active work. No background process implied. If no verified candidate, report blocker, don't publish partial files. Non-release lab checkpoints follow LAB_CHECKPOINT.md; normal phase publication follows PUBLISHING.md and exact commit rule. No force or direct main writes. A different commit ID under lab exception must have exact verified tree and explicit mapping; cannot substitute for G09 exact SHA. Reconcile remote and local state before retry. Preserve prior bundle. Never overwrite user changes.

## Copyable task evidence template
```yaml
task_id: null
requirements: []
phase: null
gate: null
baseline: null
base_sha: null
candidate_sha: null
tree_sha: null
environment: {}
command: null
started_utc: null
finished_utc: null
exit_code: null
suite_sha256: null
counts: {executed: null, passed: null, failed: null, skipped: null}
expected_oracle: null
observed: null
artifact_sha256: []
status: NOT_RUN
limitations: []
reviewer: null
remote_sha: null
next_action: null
```
Unknown values remain null, never fabricate. A test output without actual command and candidate binding is insufficient for release.
