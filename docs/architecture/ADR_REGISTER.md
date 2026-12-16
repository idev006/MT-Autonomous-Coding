# DOC-011 — ADR register
Design decisions approved through blueprint; concrete mechanisms pending POC where noted. Alternatives and rationale recorded below.

| ADR | Decision / status | Alternative / rationale |
|---|---|---|
| 001 | Local-first / design | Cloud-first adds mandatory cost |
| 002 | Modular monolith, ports / design | Microservices unnecessary on 8 GB |
| 003 | Codex CLI first: `codex exec` 0.147.x via fail-closed launch policy; no resume/App Server yet; quota UNKNOWN accepted / ACCEPTED (MAC-APP-006; ADR_PROPOSALS_G01.md); amended by ADR-028 (MAC-APP-027) | App Server evaluated for session needs at P03+ |
| 004 | Dual workflows / design | Duplicate agent loop avoided |
| 005 | Deterministic gates / design | LLM-only checks untrusted |
| 006 | SQLite WAL/FULL critical state / design, POC | Server DB overhead |
| 007 | OS isolation: option A (Codex sandbox + MTAC layers) for supervised synthetic work only; option B or E2 required before unattended runs or real data / ACCEPTED (MAC-APP-006; ADR-007_ISOLATION_PROPOSAL.md) | Worktree alone inadequate; policy-only edit boundary insufficient |
| 008 | Independent oracle / design | Developer-controlled tests insufficient |
| 009 | Separate publisher / design | Agent credentials unsafe |
| 010 | Five runtime roles / design | 20 simultaneous agents costly |
| 011 | Adaptive SDLC / design | Fixed ceremony wasteful |
| 012 | Scoped knowledge / design | Shared unsanitized memory unsafe |
| 013 | PySide6 6.12 under LGPL-3.0 (dynamic), PyInstaller onedir, pinned Thai UI font / ACCEPTED (MAC-APP-006; ADR_PROPOSALS_G01.md) | PyQt license and duplication; pyside6-deploy not evaluated |
| 014 | UI/worker separation / design | UI closure must not stop worker |
| 015 | Single worker / design | Parallelism unmeasured |
| 016 | Vertical slice / design | Big-bang integration late |
| 017 | No paid fallback / design | Cost authority retained |
| 018 | Candidate-bound evidence / design | Claims not proof |
| 019 | MT-CP framed JSON / design | Pickle unsafe; broker unnecessary |
| 020 | Named pipes with protected DACL, OS-derived identity and HMAC session / ACCEPTED (MAC-APP-006; ADR_PROPOSALS_G01.md) | Loopback TCP rejected: reachable from sandbox, no OS identity |
| 021 | Journal/outbox / design | Dual write loses events |
| 022 | MIT License / ACCEPTED (MAC-APP-002) | Permissive reuse; Apache-2.0 and proprietary not selected |
| 023 | Retention / owner decision pending | Defaults proposed only |
| 024 | Python 3.13.5 / ACCEPTED (MAC-APP-003) | Target runtime changed; Windows compatibility pending P01 |
| 025 | P00 connector tree-equivalent bootstrap / delegated (MAC-APP-004) | Raw Git DNS failure; verify exact bytes, modes, tree and remote ref |
| 026 | Target hardware = owner dev host (Win 11 x64, Ryzen 5 3500U, 18 GB) / ACCEPTED (MAC-APP-005) | No 8 GB host available; AES-009 budgets unchanged; no 8 GB support claim without new evidence |
| 027 | Cancellation deadline 5 s, observer-verified; miss = FAILED/QUARANTINED / ACCEPTED (MAC-APP-006; ADR_PROPOSALS_G01.md) | Measured p95 ≤12 ms, max 91 ms on target |
| 028 | v1.0 provider surfaces: Codex CLI (ADR-003, unchanged) and Claude CLI 2.1 in PROPOSAL mode only (no tools; AGENT mode refused until an OS boundary is proven); explicit provider per contract, no fallback; amends ADR-003 / ACCEPTED (MAC-APP-027, at G05A; CR-001, MAC-APP-021; ADR-028_PROVIDER_SURFACES.md) | Claude AGENT on native Windows rejected (no sandbox); WSL2, option B or E2 deferred to owner; API key / Agent SDK rejected (paid) |

A POC-dependent ADR cannot be marked implementation accepted until commands, environment, result and limitations are reviewed. Rejected alternatives remain recorded. Change through approved request.
