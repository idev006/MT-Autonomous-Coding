# G02 receipt — P02 Discovery skeleton

| Item | Value |
|---|---|
| Gate | G02 |
| Decision | **PASS**, owner decision MAC-APP-012, 2026-12-01 |
| Candidate | `ade6977d9836877f1c233ba1e0c27f843fac10c8` (tree `5d01902fbbde3b52143d211ef29ff4a12d10bc6b`), branch `phase/P02-discovery`, present on the remote branch; `src/` identical to packet candidate `2bda38a` |
| Evidence | `docs/handover/G02_DECISION_PACKET.md`; `docs/evidence/P02/*` (WP01_02, WP03, WP05, SETUP, PACKAGE, G02 FULL/mutation outputs, INT-T02 review sheet). FULL on the candidate: `docs/evidence/P02/PACKAGE_FULL_OUTPUT.txt`, product 95 run / 94 pass / 1 skip / 0 fail, lab 102 run / 18 skip / 0 fail, specs 24/24; mutation 12/12 |
| Owner decisions | MAC-APP-009 (INT-T02 accepted from AI review; synthetic intent approved), MAC-APP-010 (PATH-02 bundle to G12), MAC-APP-011 (no PyInstaller; zip distribution), MAC-APP-012 (G02 PASS) |
| Target host | ADR-026: Windows 11 Home x64 build 26300 |
| Reviewer | AI self-review (Claude Code), plus an independent AI reviewer for the INT-T02 labels, plus the owner's decision. There was no independent human technical review. |

**G02 constraints carried forward (MAC-APP-012):**
- PATH-02 bundle resolution is closed at G12;
- the PATH-04 symlink variant is skipped, and `LongPathsEnabled=0` hosts are untested;
- CFG-03 multi-process contention is untested;
- INT-T02 was accepted from AI review, not an independent human review; human-reviewed acceptance tests are required from P03;
- the derived state model needs HG-08 before it enters `specs/v060`;
- end-user zips are for owner-supervised testing only until G12.

**G01 constraints (MAC-APP-008) still apply.**

**Not authorized:** merge to main, release, deployment, purchases, unattended runs, real data, or gate bypasses.
