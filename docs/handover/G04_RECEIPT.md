# G04 receipt — P04 Research and knowledge

| Item | Value |
|---|---|
| Gate | G04 |
| Decision | **PASS (offline, synthetic) with R-1..R-6**, owner decision MAC-APP-020, 2026-12-03 |
| Candidate | `552e30a1c598fe7263937f62d8e9085d44393c40` (tree `e7bad27b09babfe6962c2744f225e97ed6fa3b7b`), branch `phase/P04-research`, present on the remote branch. Later commits change documentation only |
| Evidence | `docs/handover/G04_DECISION_PACKET.md`; `docs/evidence/P04/*` (WP00–WP08, FULL, mutation and G04 suite outputs). FULL on the candidate: `docs/evidence/P04/G04_FULL_OUTPUT.txt` (SHA-256 `dcfd9987…`), product 563 run / 562 pass / 1 skip / 0 fail, lab 102 run / 84 pass / 18 skip, specs 24/24 |
| G04 suite | `docs/evidence/P04/G04_SUITE_OUTPUT.txt` (SHA-256 `0af18ccd…`): corpus `mtac-g04-corpus-1`, 151 cases, SHA-256 `b7d18699…`; 151/151; provenance 72/72; injection ignored 19/19; cross-project leaks 0 over 29 probes |
| Live runs | none. No network request and no provider call in P04 |
| Owner decisions | MAC-APP-018 (decision 1: product roots and Deny(R), C-1), MAC-APP-019 (decision 3: label-review exception), MAC-APP-020 (G04 PASS). Decisions 2 (live egress) and 4 (live Codex) are open |
| Host change | none in WP-09. The MAC-APP-018 Deny(R) on `%USERPROFILE%\.mtac\trusted` remains. To remove it: `icacls <trusted> /remove:d CodexSandboxUsers` |
| Target host | ADR-026: Windows 11 Home x64 build 26300; CPython 3.13.5; SQLite 3.49.1 with FTS5 |
| Reviewer | AI self-review and AI-team review (Claude Code), plus the owner's decisions. No person reviewed the G04 labels (MAC-APP-019), and there was no independent human technical review |

**G04 constraints carried forward (MAC-APP-020):**
- **R-1, offline research only:** no live network fetch until owner decision 2. The product composition root has no fetcher. A live transport must add DNS and private-address checks and re-run ADV-05 live before use.
- **R-2, no AI-assisted research:** the provider-assisted research step is not wired. Live Codex use in research needs decision 4 and its own batch approval. Injection resistance with a live model is not shown.
- **R-3, before real data:** the owner approves the retention values; candidate-text erasure on owner request is built; per-project research settings come with live egress.
- **R-4, oracle review exception (MAC-APP-019):** no person reviewed the G04 labels. Any label change needs a new review or owner decision.
- **R-5, in-process isolation:** project and scope isolation is a partition in one process and database. The agent's OS identity over IPC comes with the transport (G07/G10).
- **R-6, engineering decisions open to the owner:** knowledge freshness compares major.minor; injection flags are per span; source classes rank whole hosts.

**G03 constraints C-2..C-7 (MAC-APP-017) still apply; C-1 is met on this host (MAC-APP-018). G01 (MAC-APP-008) and G02 (MAC-APP-012) constraints still apply.**

**Not authorized:** live research fetching or AI-assisted research before decisions 2 and 4, real data, unattended runs, merge to main, release, deployment, purchases, or gate bypasses.
