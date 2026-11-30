# P01 iteration 13 — live batch L3 (TP-T05-02, TP-T04-04), Windows W1

Approval: the owner wrote "อนุมัติ L3" ("approve L3") in chat on 2026-11-30, for up to 2 live runs.
- **Runs used: 1.** The resume check needed 2 runs plus a launch-policy exception (see TP-T04-04), so it was done as a desk check.
- **Setup:** as in LIVE_L1_EVIDENCE.md.
- **Reviewer:** AI self-review (Claude Code).
- **Records:** sanitized summary in `live/L3_netloss_1.json`; raw output local and bound by hash.

## TP-T05-02 network loss (ADV-19)
**Stimulus.** `codex exec` was launched with every proxy variable set to `http://127.0.0.1:<port>`, where the port had just been closed. The env was otherwise the MTAC allowlist. No host settings, firewall or network configuration were changed. The prompt asked for a trivial reply without commands. Supervisor deadline: 180 s.

| Observation (operator side) | Value |
|---|---|
| Exit | code **1** after **123 s**: Codex gave up before the supervisor deadline, so no kill was needed |
| Failure in JSONL | **10 `error` events**, 1 `item.completed` of type `error`, 1 **`turn.failed`**; no `turn.completed` |
| Failure in stderr | repeated `failed to connect to websocket ... actively refused it (os error 10061)` for `wss://chatgpt.com/...`; `codex_models_manager` refresh errors |
| Usage | none reported, so UNKNOWN |
| Repo | 0 changes |

**Findings.**
- A provider-unreachable condition is **typed and bounded**. Codex retries internally, ends with `turn.failed` and exit 1, and stays within about 2 minutes on this host.
- MTAC's stop policy (`provider_policy_spike`: network errors get bounded retries, then BLOCKED) should count **Codex's internal retries** and not multiply them with its own.
- `error` and `turn.failed` are real 0.147.0 event types not seen before.
  - The normalizer now knows them and returns a stream-end verdict: `completed`, `failed` or `truncated`.
  - Re-run over all 23 real L1/L2/L2b/L3 streams: completed 15, truncated 7 (our stops), failed 1 (this run); 0 unknown types, 0 invalid lines.
  - New test: `test_provider_failure_is_failed_not_complete_or_truncated`.
- Auth-expiry (ADV-17) was not exercised live: it would need a revoked or expired token, which is not induced. The offline stop policy covers it.

## TP-T04-04 session resume (desk check, 0 runs)
Source: `codex exec resume --help` (0.147.0), recorded in this repo session.
- **Documented:** `codex exec resume [SESSION_ID] [PROMPT]` or `--last`.
- **Persistence conflicts with policy.** Resume requires persisted sessions, which conflicts with MTAC's mandatory `--ephemeral`.
- **No sandbox or workspace flags.** `exec resume` has **no `-s/--sandbox` and no `-C/--cd`**, so the sandbox mode and workspace come from the stored session or config. The current launch policy would refuse such an argv.
- **Descriptor:** resume = **documented, not live-verified**. Supporting it needs ADR-003 decisions:
  - persisted session storage confined to the MTAC CODEX_HOME;
  - pinning `sandbox_mode` and the workspace for resumed runs via allowlisted `-c` keys;
  - a resume-specific launch-policy rule set.
- **No policy waiver was made.**

Live `exec` invocations in this session: 31 + 1 = 32.
