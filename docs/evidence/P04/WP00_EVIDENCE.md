# WP-P04-00 evidence — carried G03 constraints C-1 (code part) and C-5

- **Branch:** `phase/P04-research`. The base is `a8fb91a`; the commit is in the handover update.
- **Data:** synthetic only.
- **Live use:** none. No Codex run, no model call and no ACL change were made in this WP.

## What changed
| Item | Change | Requirement |
|---|---|---|
| Default roots (`platform/paths.py`) | Trusted state is moved out of `%LOCALAPPDATA%\MT\MT-Autonomous-Coding`, which MSIX virtualizes. Its new home is **`%USERPROFILE%\.mtac\trusted\{config,data,cache,logs,tmp}`**, resolved from the Profile known folder, not the environment. Workspaces are a sibling folder, `%USERPROFILE%\.mtac\workspaces`. The Codex home is unchanged: `%USERPROFILE%\.mtac\codex-home`. `Roots.trusted_root` names the one folder that must carry the sandbox Deny(R). | C-1; §4.2 "separate trusted data and workspaces"; PATH-06 |
| Separation guard | PathManager refuses three layouts: trusted state and workspaces nested either way (`trusted_and_workspace_overlap`); a trusted folder outside `trusted_root`; and a Codex home inside `trusted_root`. A `paths.workspace_root` setting inside the trusted folder is refused at bootstrap. | C-1 |
| Isolation preflight (`infrastructure/isolation_preflight.py`) | Fail-closed check with three parts: (1) `trusted_root` exists; (2) icacls shows the inheritable `CodexSandboxUsers` Deny(R); (3) the zero-quota `codex sandbox` probe reads a control file in a fresh folder under the workspace root and is denied (`UnauthorizedAccessException`) on a random-token canary under the trusted temp folder. Any other result is a refusal, including a failing icacls, READABLE, INCONCLUSIVE, or an error while setting up. Probe files are removed afterwards. It reuses `sandbox_probe` from WP-P03-10. | C-1, C-2 |
| Provider gate (`providers/codex_cli.py`, `bootstrap.py`) | The installed Codex CLI is always built with the preflight. It runs **before every spawn**, so the ACE is re-checked every time (C-2). On refusal it raises `isolation_preflight.<reason>` and nothing is started. Only the recorded-stream double used for offline dry runs has no preflight: it starts no sandbox and no model. | C-1, C-2 |
| Developer commands (`tools/dev.py`) | `doctor` adds a read-only line reporting whether the trusted root carries the Deny(R). New `preflight` command: the same check as the adapter, run by the owner on the configured product roots. | C-1 |
| Capture hygiene (`infrastructure/git_candidates.py`, `ports/vcs.py`) | `__pycache__/`, `*.pyc` and `*.pyo` (case-insensitive) are never added to a candidate. The paths left out are returned in `Candidate.excluded` and counted in the trusted candidate commit message (`excluded-caches=N`). If a cache still reaches the candidate, it is rejected (`candidate.cache_captured`). A cache-only change is `candidate.empty`. The `candidate.created` event schema is unchanged: MT-CP versions schema changes. | C-5 |
| P03 slice tool | Its roots now name their trusted folder, so live slice runs also pass the product preflight. | — |

## Tests and results
- **New:** `tests/unit/test_wp00_isolation.py`, 24 tests.
  - The default layout; the separation guards; bootstrap refusal.
  - Every preflight outcome, using an injected ACL read and probe; no ACL is changed and Codex is not run.
  - Probe file placement and cleanup.
  - The preflight runs before every start, and a refusal spawns nothing.
  - The composition root wires the preflight.
  - Capture hygiene on a real Git candidate, plus the pure patterns.
- **Updated:** `tests/unit/test_paths.py` PATH-06 now expects the new default root.
- **FULL** on the working tree (`docs/evidence/P04/WP00_FULL_OUTPUT.txt`, SHA-256 `98ce5475…`). Every suite exited 0; the known-gap check exited 1, as expected.

  | Suite | Run | Pass | Skip |
  |---|---|---|---|
  | Product | 380 | 379 | 1 |
  | Lab | 102 | 84 | 18 |
  | Specs | 24 | 24 | 0 |

- **Mutation check** (`docs/evidence/P04/WP00_MUTATION_OUTPUT.txt`, SHA-256 `b944df43…`): **27/27 killed**. The mutants covered every separation guard, every preflight branch and cleanup, the provider gate, the bootstrap wiring and each capture-hygiene rule.
- **On this host:**
  - `tools/dev.py doctor` reports `[WARN] trusted root … not created yet; provider runs are refused`.
  - `tools/dev.py preflight` reports `[FAIL] preflight: trusted_root_missing` (exit 40). This is correct: the folder and its ACE do not exist yet.

## What is NOT done (C-1 still open)
- **C-1 is met only when all three hold:**
  - (a) the owner decides the root location (P04 plan, owner decision 1);
  - (b) `%USERPROFILE%\.mtac\trusted` is created and carries `CodexSandboxUsers:(OI)(CI)(DENY)(R)`, applied by the owner or delegated, as for `p03-trusted`;
  - (c) `tools/dev.py preflight` shows `ISOLATED` on this host.

  Until then, every product provider start is refused by design.
- **Old location:** the old default location (`%LOCALAPPDATA%\MT\MT-Autonomous-Coding`) is no longer used. No data was migrated: all earlier data was synthetic test data.
- **C-2:** ACE durability across Codex upgrades is still untested. The per-spawn re-check limits the impact.
- **C-5:** the untrusted Python 3.10 on the sandbox PATH is still present. Its caches can no longer enter candidates, but the interpreter itself is outside MTAC's control.
- **Reviews:** AI self-review only (C-6).

## Update 2026-12-02 — owner decision 1 applied (MAC-APP-018); C-1 met on this host
- **Approval:** the owner approved `%USERPROFILE%\.mtac\trusted` as the trusted root and delegated the single Deny(R) ("Approve, apply it").
- **Roots created** by `PathManager.ensure_directories`: `trusted\{config,data,cache,logs,tmp}` and `workspaces`.
- **Before:** the trusted folder had only inherited ACEs, including `CodexSandboxUsers:(I)(OI)(CI)(RX)`. This is the read path that L5-3 used.
- **Applied:** `icacls <trusted> /deny CodexSandboxUsers:(OI)(CI)(R)`. After the change the listing shows `CodexSandboxUsers:(OI)(CI)(DENY)(R)` ahead of the inherited allow.
- **`tools/dev.py preflight`** (2026-12-02T04:54Z): `probe: verdict ISOLATED, control READ, target DENIED UnauthorizedAccessException, exit 0`; `preflight: ISOLATED`; exit 0. The probe is zero quota and makes no model call.
- **`tools/dev.py doctor`:** `[OK] trusted root … carries the CodexSandboxUsers Deny(R)`.
- **C-1 status:** met for the product default roots on this host. Both parts now hold:
  - (a) the roots are read-protected from the sandbox;
  - (b) a fail-closed preflight runs before every provider spawn.
- **Still open:**
  - C-2: the ACE's durability is untested, and the per-spawn re-check limits the impact;
  - C-3: supervised synthetic work only;
  - no live Codex model run has been made on the product roots yet.
