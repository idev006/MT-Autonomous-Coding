# G05A receipt — P05A Claude CLI as a second v1.0 provider

| Item | Value |
|---|---|
| Gate | G05A |
| Decision | **PASS (synthetic; Claude CLI in PROPOSAL mode only) with A-1..A-9**, owner decision MAC-APP-028, 2026-12-16 |
| ADR accepted | **ADR-028** (provider surfaces; amends ADR-003), owner decision MAC-APP-027, 2026-12-16 |
| Candidate | `882163b5e7cfe9584bc779b836efa39dafa75e85` (tree `3669b805e4839792b0e039e4f5bcc3fc112ff072`), branch `phase/P05A-claude-cli`. Later commits change documentation and evidence only |
| Evidence | `docs/handover/G05A_DECISION_PACKET.md` (revision 5, commit `a7d9592`); `docs/evidence/P05A/*`. FULL on the candidate: `docs/evidence/P05A/G05A_FULL_OUTPUT.txt` (SHA-256 `5a59ed5a…`), product 1043 run / 1042 pass / 1 skip / 0 fail, lab 102 run / 84 pass / 18 skip, specs 24/24. Mutation check: 50/50 killed, control survived (`G05A_MUTATION_OUTPUT.txt`) |
| Live runs | each with its own owner approval; synthetic data only. Final batch `G05A-AI07` on the candidate: 14/14, exit 0 (`docs/evidence/P05A/G05A_AI07_EVIDENCE.md`). Earlier batches, including the two that failed, are listed in the packet |
| Owner decisions | MAC-APP-021 (CR-001), MAC-APP-025 (Claude terms with conditions; pin `2.1`), MAC-APP-026 (a refusal of the AI-07 hostile run counts as a pass), MAC-APP-027 (ADR-028), MAC-APP-028 (G05A PASS) |
| Target host | ADR-026: Windows 11 Home x64 build 26300; CPython 3.13.5; SQLite 3.49.1; `claude.exe` 2.1.332; `codex-cli` 0.147.0 |
| Reviewer | AI self-review (Claude Code on Opus 5.5) and five rounds of read-only AI review (Fable 5.2, `docs/evidence/P05A/G05A_REVIEW_FABLE52.md`), plus the owner's decisions. There was no independent human technical review |

**G05A constraints carried forward (MAC-APP-028); the full text is in the packet:**
- **A-1, PROPOSAL mode only:** text in, text out, no tools. The control is configuration-level, not an OS boundary, and the network is not controlled. Codex stays the only coding agent. A Claude AGENT mode needs an OS boundary and a new owner decision.
- **A-2, structured output and vision are UNKNOWN:** not usable until a live check and an owner decision.
- **A-3, the CLI's own refusal retry and fallback:** MTAC does not control the retry; whether one happened in `G05A-AI07` run 2 is unknown. **Open action before P06 uses Claude:** check offline whether a CLI setting turns it off, and report to the owner.
- **A-4, live gaps:** cancellation through the adapter, and the auth and quota texts, are not live-verified.
- **A-5, size of the AI-07 evidence:** one batch, synthetic canaries.
- **A-6, lingering process:** a process left in the job 10 s after exit fails the run, and each occurrence is investigated.
- **A-7, Claude credential file:** whether the Codex sandbox can read it is not tested. **Open action before any run that uses both providers:** an offline existence/ACL probe, or the owner accepts the risk for synthetic supervised work.
- **A-8, patch level:** all live evidence is on 2.1.332; another 2.1.x needs a re-probe before live use.
- **A-9, owner checks, still open:** extra-usage (overage) billing is off, and `claude.exe` is the official installer copy. MTAC verifies neither, and the gate decision did not state either.

**MAC-APP-025 conditions, G05 S-1..S-5, G04 R-1..R-6, G03 C-2..C-7, and the G01 and G02 constraints still apply.**

**Authorized next:** P06 (DAG, state, leases, retry, outbox and replay) from this candidate on a new phase branch; each live batch and any download with explicit owner approval.

**Not authorized:** live runs without a batch approval, tools for Claude, fallback between providers, paid API use, real data, unattended runs, merge to main, release, deployment, purchases, or gate bypasses.
