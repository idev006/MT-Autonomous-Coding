# G03 receipt — P03 Secure walking skeleton

| Item | Value |
|---|---|
| Gate | G03 |
| Decision | **PASS with C-1..C-7**, owner decision MAC-APP-017, 2026-12-02 |
| Candidate | `71772d64f34f9f3b77707cde08d61c5356fda66a` (tree `56266c8f2be03ba38f28bd8da1fae5e2238cda77`), branch `phase/P03-walking-skeleton`, present on the remote branch. Later commits change documentation only |
| Evidence | `docs/handover/G03_DECISION_PACKET.md`; `docs/evidence/P03/*` (WP01–WP10, FULL and mutation outputs); `docs/evidence/P03/live/*` (L5-1–L5-4, L6-1, ledger, deny verification). FULL on the candidate: `docs/evidence/P03/G03_FULL_OUTPUT.txt`, product 356 run / 355 pass / 1 skip / 0 fail, lab 102 run / 84 pass / 18 skip, specs 24/24 |
| Live runs | L5: 4 used of 5 (L5-1–3 FAILED and fixed; L5-4 PASS). L6: 1 used of 3 (L6-1 PASSED 9/9, owner approval `apr-a0a06ed8…`, `gate.passed` `verification:ver-a-1`) |
| Owner decisions | MAC-APP-013 (oracle review option ก; live batches), MAC-APP-014 (oracle approved and frozen), MAC-APP-015 (L5 replacement run), MAC-APP-016 (new L5 batch after the Deny(R) mitigation), MAC-APP-017 (G03 PASS) |
| Host change | `%USERPROFILE%\.mtac\p03-trusted` carries `CodexSandboxUsers:(OI)(CI)(DENY)(R)`, applied by the agent after the owner delegated it. To remove it: `icacls <path> /remove:d CodexSandboxUsers` |
| Target host | ADR-026: Windows 11 Home x64 build 26300; CPython 3.13.5; codex-cli 0.147.0 |
| Reviewer | AI self-review and AI-team review (Claude Code), plus the owner's personal review of the oracle and the owner's decisions. There was no independent human technical review. |

**G03 constraints carried forward (MAC-APP-017):**
- **C-1, product data root:** sandbox read isolation is proven only for the P03 slice layout (`%USERPROFILE%\.mtac\p03-trusted`). **No live run on the product's default roots** until (a) they are read-protected from the sandbox (an owner-applied Deny(R), or the ADR-007 option B identity) and (b) a fail-closed product doctor/preflight equivalent to the slice's exists. The root location (MSIX virtualization under `%LOCALAPPDATA%`) is decided then.
- **C-2, ACE durability:** whether the Deny(R) survives Codex upgrades or sandbox re-setup is untested. The live precondition re-checks the ACE before every run.
- **C-3, supervised synthetic only:** candidate code is not isolated at verification time (WP-09 C3). This holds until ADR-007 option B, SEC-11 and the QA-03 tamper tests (G07).
- **C-4, partial rows:**
  - AI-05 quota wording is not live-verified;
  - AI-04 live cancel is not exercised;
  - BAT-01/02 store-backed commands through the real wrapper are not run;
  - TRACE-01 has no run-start baseline re-check in the core, and the SSOT manifest is not bound.
- **C-5, capture hygiene:** interpreter caches (`__pycache__`, `*.pyc`) are captured in candidates. The sandbox PATH exposes an untrusted Python 3.10.
- **C-6, reviews:** all reviews were AI self-review or AI-team review. No independent human code or security review has taken place.
- **C-7, open decision:** MT-CP 1.1 (stream epoch) remains a proposal.

**G01 (MAC-APP-008) and G02 (MAC-APP-012) constraints still apply.**

**Not authorized:** merge to main, release, deployment, purchases, unattended runs, real data, live runs on the product's default roots before C-1 is met, or gate bypasses.
