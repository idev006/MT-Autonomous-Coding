# G01 — owner decisions, resources and reviews still needed (2026-11-30, after iteration 14)

**Status: DRAFT operational summary, not SSOT.** Recommendations are AI proposals from the recorded evidence; the owner decides. G01 is **BLOCKED**, and every mandatory check must pass independently.

## Where the G01 rows stand (P01_WINDOWS_REPORT.md)
| Row | Status | What still blocks it |
|---|---|---|
| T01 runtime | PASS on W1 | clean host (W3) and 8 GB target (W2) runs |
| T02 auth | PARTIAL | terms review for automated use; live auth-expiry not induced |
| T03 noninteractive | PARTIAL | hidden tests are AI-written (human review); W2 |
| T04 events | PARTIAL | App Server not evaluated; resume needs an ADR-003 decision |
| T05 quota/errors | UNKNOWN | remaining quota not observable (an allowed outcome; must be accepted as UNKNOWN) |
| T06 isolation | PARTIAL | ADR-007: reads, host toolchains, loopback, operator-identity edits and parser |
| T07 cancel | PARTIAL | deadline ADR; brokered processes; W2 |
| T08 IPC | PARTIAL | ADR-020 decision; MT-CP conformance is later (G03/G06) |
| T09 credentials | PARTIAL | default `~/.codex` gap stays (MTAC never uses it); `.sandbox-secrets` review; ACE durability across refresh/upgrade |
| T10 Qt/packaging | PARTIAL | packaging tool download, clean profile, DPI/theme, LGPL |
| T11 resources | PARTIAL | W2 target measurements |

## A. Decisions (ADRs), with recommendations
1. **ADR-007 isolation level.** Evidence:
   - write confinement holds;
   - reads are not confined;
   - host toolchains on F: are executable;
   - loopback is reachable;
   - edits and the command-safety parser run as the **operator**;
   - Codex adds Modify ACEs on %TEMP%.

   *Recommendation:* accept Codex elevated sandbox plus the MTAC layers as **E1 for synthetic P02–P03 work only**. The MTAC layers are: protected DACLs, the keyring CODEX_HOME, the env allowlist with `inherit="core"`, and the fail-closed launch policy. Then **test option B** (Codex running under a separate low-privilege local account) before any unattended or night-shift run. Real or untrusted projects need E2 (VM or dedicated runner).
2. **ADR-003 provider surface.**
   - *Recommendation:* adopt `codex exec --json --ephemeral` with the MTAC launch policy for P02–P03.
   - No resume in the first slice: resume needs persisted sessions and has no `-s`/`-C` flags.
   - Evaluate App Server at P03+.
3. **ADR-020 IPC transport.** *Recommendation:* named pipes with a protected DACL, OS-derived PID/SID, and an HMAC session (replay/expiry/forged-server/rate-limit probes pass). Do not use loopback TCP: it offers no OS identity and the sandbox can reach it.
4. **Cancellation deadline.**
   - Measured: fixture trees p95 about 12 ms, max 91 ms; live exec tree under 2.4 ms.
   - *Recommendation:* a terminate-to-zero deadline of 5 s, verified by the independent observer every time. Re-measure on W2.
5. **ADR-013 Qt and packaging.** *Recommendation:* PySide6 with dynamic linking, subject to the human LGPL review. Choose between pyside6-deploy and PyInstaller after TP-T10-01.
6. **Sandbox toolchain policy (new from L4).** *Recommendation:* provide one pinned, read-only toolchain for candidate tests, treat everything else as unsupported, and decide whether host directories readable by Authenticated Users (such as F:) must be restricted. The latter is a change to the owner's own system.
7. **Candidate hygiene (new from L4).** *Recommendation:* an explicit artefact list (e.g. `__pycache__`) that is cleaned before the candidate snapshot and recorded. Never silently ignored.

**Owner answers to the review packet (MAC-APP-006, 2026-11-30):**
- ADRs 003, 007, 013, 020 and 027 are **ACCEPTED**.
- Review A (ChatGPT terms) is **not confirmed**, so use stays lab and supervised only.
- B (licenses) is accepted. C (Codex ACEs) is accepted for supervised lab use. D (AI-written hidden tests) is accepted for P01 only; P03 needs human-reviewed acceptance tests.
- The clean-machine verification is **moved to P12/G12**.
- Remaining owner item: review A.

**Owner directions so far (2026-11-30):**
- Granted B3 (separate account), B4 (DPI/theme) and B5 (packaging download).
- B4 and B5 are done (PACKAGING_UI_EVIDENCE.md).
- **The B3 option-B test is deferred by the owner.** The proposal is `docs/architecture/ADR-007_ISOLATION_PROPOSAL.md` (option A for supervised synthetic work; option B or E2 required before any unattended run).

**Resolved by owner decision (later on 2026-11-30):** "เปลี่ยนเป็นเครื่องนี้" ("change to this machine"), recorded as MAC-APP-005 / ADR-026.
- **The target host is now W1.**
- W1 evidence counts as target evidence; see `lab/p01/TARGET_W1_EVIDENCE.md`. The AES-009 budgets are unchanged, and UI cold start is **AT RISK**.
- **No 8 GB support claim.** The W2 bundle is kept for a future 8 GB claim.

The history below is kept for the record.

**W2 status (2026-11-30): BLOCKED, because there is no 8 GB host.**
- The owner ran the offline bundle, but the results came from W1: 18,370 MB RAM, the same CPU and the same OS build. They are **not** recorded as W2 evidence.
- The owner then confirmed there is no other machine.
- G01 rows that need the target profile (T01 target run, T07 target deadline, T11 against AES-009) stay blocked until one of these happens:
  - **(a)** an 8 GB Windows x64 host becomes available; the bundle is ready to run as-is;
  - **(b)** the owner changes the target hardware profile through change control. The 8 GB target is part of the approved baseline (blueprint ADR-002 rationale, runbook, AES-009), so this needs an explicit owner decision recorded in APPROVAL_REGISTER.
- **Incidental observation from that W1 run:** only about 2.6 GB of RAM was available at start under normal desktop load, against the 1536 MB reserve rule.

## B. Resources and permissions (needed to finish P01)
1. **W2:** access to an 8 GB Windows x64 target host (T01, T07, T11).
2. **W3:** a clean Windows profile or a separate machine. Windows Home has no Windows Sandbox or Hyper-V. Needed for T01 and the T10 packaging run.
3. **Permission to create a separate low-privilege local account** (ADR-007 option B test).
4. **Permission to temporarily change display scaling and the light/dark setting** (TP-T10-03/04).
5. **Permission to download a packaging tool**, hash-pinned (PyInstaller or the pyside6-deploy deps; TP-T10-01).
6. **Live quota** for option-B and re-test runs: an estimated 6–10 runs, at most about 150k input tokens each.

## C. Human reviews
1. ChatGPT-plan terms for automated use (TP-T02-04).
2. PySide6/Qt LGPL obligations (TP-T10-06).
3. Codex `.sandbox-secrets` (Modify for the sandbox identity) and the Codex-added `%TEMP%` ACEs: keep, or remove.
4. A human review of the AI-written L1 tasks and hidden tests (T03).

## D. Housekeeping
- Delete `F:\mtac-p01-probe` (synthetic workspaces; the agent's delete was blocked by a tool guard): `Remove-Item F:\mtac-p01-probe -Recurse -Force`.

## Suggested order
B3 + B4 + B5 (quick yes/no; the AI can proceed immediately) → B1/B2 hardware → C reviews → A decisions on the then-complete evidence → G01 decision packet → owner gate decision.
