# DOC-011 — ADR register
Design decisions approved through blueprint; concrete mechanisms pending POC where noted. Alternatives and rationale recorded below.

| ADR | Decision / status | Alternative / rationale |
|---|---|---|
| 001 | Local-first / design | Cloud-first adds mandatory cost |
| 002 | Modular monolith, ports / design | Microservices unnecessary on 8 GB |
| 003 | Codex CLI first / P01 | App Server evaluated for session needs |
| 004 | Dual workflows / design | Duplicate agent loop avoided |
| 005 | Deterministic gates / design | LLM-only checks untrusted |
| 006 | SQLite WAL/FULL critical state / design, POC | Server DB overhead |
| 007 | OS isolation / P01 | Worktree alone inadequate |
| 008 | Independent oracle / design | Developer-controlled tests insufficient |
| 009 | Separate publisher / design | Agent credentials unsafe |
| 010 | Five runtime roles / design | 20 simultaneous agents costly |
| 011 | Adaptive SDLC / design | Fixed ceremony wasteful |
| 012 | Scoped knowledge / design | Shared unsanitized memory unsafe |
| 013 | PySide6 / P01 compatibility | PyQt license and duplication |
| 014 | UI/worker separation / design | UI closure must not stop worker |
| 015 | Single worker / design | Parallelism unmeasured |
| 016 | Vertical slice / design | Big-bang integration late |
| 017 | No paid fallback / design | Cost authority retained |
| 018 | Candidate-bound evidence / design | Claims not proof |
| 019 | MT-CP framed JSON / design | Pickle unsafe; broker unnecessary |
| 020 | Named pipes vs authenticated loopback / P01 | Explicit ACL and local identity required |
| 021 | Journal/outbox / design | Dual write loses events |
| 022 | MIT License / ACCEPTED (MAC-APP-002) | Permissive reuse; Apache-2.0 and proprietary not selected |
| 023 | Retention / owner decision pending | Defaults proposed only |
| 024 | Python 3.13.5 / ACCEPTED (MAC-APP-003) | Target runtime changed; Windows compatibility pending P01 |
| 025 | P00 connector tree-equivalent bootstrap / delegated (MAC-APP-004) | Raw Git DNS failure; verify exact bytes, modes, tree and remote ref |
| 026 | Target hardware = owner dev host (Win 11 x64, Ryzen 5 3500U, 18 GB) / ACCEPTED (MAC-APP-005) | No 8 GB host available; AES-009 budgets unchanged; no 8 GB support claim without new evidence |

A POC-dependent ADR cannot be marked implementation accepted until commands, environment, result and limitations are reviewed. Rejected alternatives remain recorded. Change through approved request.
