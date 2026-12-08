# G05 receipt — P05 Product and architecture

| Item | Value |
|---|---|
| Gate | G05 |
| Decision | **PASS (synthetic) with S-1..S-5**, owner decision MAC-APP-024, 2026-12-08 |
| Design accepted | **"G05 design accepted"**, owner decision MAC-APP-023: the synthetic room-booking design `docs/evidence/P05/G05_DESIGN.md` (SHA-256 `0c52fda1…` as stored in Git), traced to the P03 oracle `test_no_double_booking.py` (`ac11d034…`), all 9 tests cited; record hashes in MAC-APP-023 |
| Candidate | `3d3a08e39e07be1f9d0db0279355198779dbcd67` (tree `462da7231e6db4205239d27d7f0f67c49f5da681`), branch `phase/P05-design`, present on the remote branch. Later commits change documentation only |
| Evidence | `docs/handover/G05_DECISION_PACKET.md`; `docs/evidence/P05/*` (WP00–WP09, FULL, mutation, suite outputs, label reviews). FULL on the candidate: `docs/evidence/P05/G05_FULL_OUTPUT.txt` (SHA-256 `1d7bde4b…`), product 943 run / 942 pass / 1 skip / 0 fail, lab 102 run / 84 pass / 18 skip, specs 24/24 |
| G05 suite | `docs/evidence/P05/G05_SUITE_OUTPUT.txt` (SHA-256 `79401581…`): corpus `mtac-g05-corpus-1`, 67 cases, SHA-256 `258e1041…`; 67/67; defects stopped 62/62; passes 5/5 with trace 8/8; 0 invariant violations |
| Live runs | none. No provider call and no network request in P05 |
| Owner decisions | MAC-APP-022 (decision 1: label-review exception), MAC-APP-023 (decision 3: design accepted), MAC-APP-024 (G05 PASS). Decision 2 (live drafting) was not used |
| Host change | none in P05 |
| Target host | ADR-026: Windows 11 Home x64 build 26300; CPython 3.13.5; SQLite 3.49.1 |
| Reviewer | AI self-review and AI review (Claude Code; reviewer agents on Opus 5.5 and Fable 5.2), plus the owner's decisions. No person reviewed the G05 labels (MAC-APP-022), and there was no independent human technical review |

**G05 constraints carried forward (MAC-APP-024):**
- **S-1, label review exception (MAC-APP-022):** no person reviewed the G05 labels; review 4's six concerns and its gaps are open; any change needs a new review or owner decision.
- **S-2, synthetic records, no live drafting:** a live Architecture or Planning engine is untested and stays a proposal source only.
- **S-3, owner rule at the facade:** enforced by the caller's role; caller identity over IPC comes with the transport (G07/G10, with R-5).
- **S-4, coverage outside the labelled corpus:** some refused rules are unit-tested but not seeded in the corpus.
- **S-5, links, not quality:** the owner's acceptance (MAC-APP-023) is the quality check for the accepted design only.

**G04 R-1..R-6 (MAC-APP-020), G03 C-2..C-7 (MAC-APP-017; the TRACE-01 part of C-4 met by WP-P05-00), G01 (MAC-APP-008) and G02 (MAC-APP-012) constraints still apply.**

**Authorized next:** P05A (CR-001, Claude CLI) from this candidate, WP-P05A-00 and WP-P05A-01 first; each live batch and any download with explicit owner approval.

**Not authorized:** live runs without a batch approval, real data, unattended runs, merge to main, release, deployment, purchases, or gate bypasses.
