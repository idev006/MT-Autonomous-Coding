# G01 receipt — P01 Provider/security feasibility

| Item | Value |
|---|---|
| Gate | G01 |
| Decision | **PASS**, owner decision MAC-APP-008, 2026-11-30 |
| Candidate | `5a0f05fdae61aaccedfad8c54ae383144c101888`, branch `lab/blueprint-v060-review`, remote SHA read back and equal |
| Evidence | `docs/handover/G01_DECISION_PACKET.md` and the `lab/p01/*_EVIDENCE.md` files it references; FULL suite `lab/p01/T01_RUNTIME_OUTPUT.txt` (lab 102 run / 89 pass / 13 skip / 0 fail; specs 24/24) |
| Target host | ADR-026: Windows 11 Home x64 build 26300, Ryzen 5 3500U, 18 GB |
| Accepted ADRs | 003, 007, 013, 020, 024, 026, 027 |
| Reviewer | AI self-review (Claude Code), plus the owner's decision. There was no independent human technical review. |

**Constraints carried forward (MAC-APP-008):**
- supervised synthetic work only (ADR-007);
- no unattended or night-shift runs until option B or E2 passes;
- no real or confidential code until Data Controls are off and the terms are re-reviewed (MAC-APP-007);
- human-reviewed acceptance tests from P03;
- clean-machine verification at G12;
- the UI font is pinned and time-to-window is measured at P10;
- MTAC stops on the first provider 401.

**Not authorized:** merge to main, release, deployment, purchases, or gate bypasses.
