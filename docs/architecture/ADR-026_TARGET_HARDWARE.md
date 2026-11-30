# ADR-026 — Target hardware profile

Status: **ACCEPTED** — MAC-APP-005, 2026-11-30.

## Decision
On 2026-11-30 the owner wrote "เปลี่ยนเป็นเครื่องนี้" ("change to this machine"). The owner had confirmed that no other machine is available, and this was the owner's choice between two options:
- (a) keep the 8 GB target and obtain such a host later;
- (b) change the target profile.

The **v1.0 target hardware profile** becomes the owner's development host, called **W1** in P01 evidence:

| Item | Value |
|---|---|
| OS | Windows 11 Home Single Language, 64-bit, build 26300 |
| CPU | AMD Ryzen 5 3500U, 4 cores / 8 logical, CPU-only inference (provider remote) |
| RAM | 18 GB (18,370 MB reported) |
| Runtime | CPython 3.13.5 x64 (ADR-024) |

## Superseded text (only this)
- The **"CPU-only 8 GB host"** target in `MASTER_BLUEPRINT.md` §1 and the **"CPU-only 8 GB target"** in `PROJECT_CHARTER.md` are superseded by this profile.
- References to the "8 GB host" in derived documents (P01_TARGET_RUNBOOK.md, TEST_PLAN_ALL_DIMENSIONS.md, ADR register row 002 rationale) read as "the ADR-026 target host".
- The source documents stay byte-identical, as with ADR-024 and ADR-025.

## Unchanged
These stay in force and are now measured on W1:
- **All AES-009 budgets:**
  - core peak RSS of 300 MB or less;
  - UI of 250 MB or less;
  - state/log allowance of 100 MB or less;
  - idle core CPU of 2% or less;
  - core cold start of 2 s or less;
  - UI cold start of 3 s or less;
  - local command p95 of 100 ms or less;
  - available memory reserve of 1536 MB or more;
  - the 8-hour unattended window.
- **Single worker** (ADR-015).
- **Other requirements:** CPU-only, Windows x64, no mandatory paid cloud, and every security, isolation and gate requirement.
- **The clean-machine checks** (fresh profile, no developer Python) for packaging (AES-007, G12) remain required.

## Consequences
- P01 rows that required "target hardware" (T01 target run, T07 deadline, T11 budgets) are evaluated on W1. W1 evidence recorded so far counts as target-host evidence from this date. The judgement is still per budget, with no averaging.
- **The product is not claimed to support 8 GB hosts.** A future 8 GB claim needs new evidence; the W2 bundle (`lab/p01/tools/run_w2.ps1`) is kept for that.
- **W1 is a busy development desktop.** Measurements must record the available memory at start. The reserve rule (1536 MB or more) is judged on the actual free memory, which was observed as low as about 2.6 GB under normal load.
- **Risk:** a heavier host can hide memory or startup problems that users with smaller machines would hit. The owner accepted this.
