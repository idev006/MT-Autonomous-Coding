# ADR-028 — Provider surfaces for v1.0: Codex CLI and Claude CLI (amends ADR-003)

**Status: PROPOSED. It is decided at gate G05A by the owner** (CR-001 WP-P05A-05, MAC-APP-021). It was written by AI self-review from the P05A evidence on the ADR-026 target host. Until the owner accepts it, ADR-003 stands unchanged and the register row 028 says PROPOSED.

## Context
- **ADR-003 (MAC-APP-006):** `codex exec` 0.147.x is the only provider surface for P02–P03, and Claude and other providers wait for P13 (MAC-024).
- **MAC-APP-021 (2026-12-03):** the owner wrote "มันควรรองรับทั้ง  Codex CLI ,Claude CLI นะ" (it should support both Codex CLI and Claude CLI). CR-001 moved the Claude CLI part of MAC-024 into v1.0 as phase P05A.
- **MAC-APP-025:** the owner accepted the Claude CLI terms with conditions and pinned major.minor `2.1`.
- **What the official Claude Code docs say:** the Claude sandbox does not run on native Windows. Without it, a Claude session's tools (files, shell, web) run with the operator's rights. This gap against ADR-007 is analysed in `docs/evidence/P05A/WP03_EVIDENCE.md`.

## Decision
**1. The v1.0 provider surfaces are two, both behind the Universal AI Gateway (blueprint §4.4).**

| | Codex CLI (`codex-cli`) | Claude CLI (`claude-cli`) |
|---|---|---|
| Surface | `codex exec --json --ephemeral` | `claude -p --output-format stream-json` (native `claude.exe`) |
| Version pin | 0.147.x (ADR-003) | major.minor `2.1` (MAC-APP-025); found 2.1.332 |
| Sign-in | ChatGPT subscription, MTAC CODEX_HOME with keyring storage | claude.ai subscription, MTAC-owned `CLAUDE_CONFIG_DIR`. An Anthropic credential variable in MTAC's environment refuses the start (`credential_variable_set`, MAC-APP-025) |
| Mode on this host | coding agent, inside the Codex sandbox and MTAC layers (ADR-007 option A) | **PROPOSAL only**: text in, text out, no tools |
| Capabilities | as ADR-003 | SUPPORTED: text generation, cancellation, usage. UNSUPPORTED: coding agent, tool calling, sandbox, session, resume, embedding. UNKNOWN: structured output, vision |

**2. A run uses exactly the provider its frozen contract names** (`ProviderRef`: id, version, capabilities hash). Nothing changes provider automatically:
- there is no fallback between Codex and Claude;
- there is no paid fallback (ADR-017);
- the gateway refuses a request whose required capability is UNSUPPORTED or UNKNOWN.

**3. The Claude CLI runs only in PROPOSAL mode until an OS-enforced boundary is proven.** AGENT mode (tools) is a typed refusal: `isolation_unavailable:claude_sandbox_not_on_native_windows`.

**How this relates to ADR-007:** PROPOSAL mode is **not** an OS boundary.
- `claude.exe` runs with the operator's full rights.
- The control is that the vendor CLI honours `--tools ""` and MTAC's settings, and that MTAC checks what the CLI itself reports (the init event and the stream).
- The network is not controlled: the CLI must reach the provider.

It is a configuration-level control, which the owner is asked to accept for text-only, supervised, synthetic use. It does not meet the ADR-007 bar for a tool-using agent, and so tools stay refused. MTAC enforces it in four layers:
- **Launch policy, fail-closed:** the argv is an allowlist with no optional flags (`--json-schema` and `--system-prompt` are refused until verified). It includes `--tools ""`, `--strict-mcp-config`, `--disable-slash-commands`, `--no-session-persistence`, `--setting-sources user`, `--permission-mode dontAsk` and `--max-turns 1`. MTAC's inline `--settings` turn off hooks, the built-in plugins, auto memory and inbound session messages. The prompt is the single argument after `--`.
- **Process:** an allowlisted child environment and an empty start folder per run, under a Job Object. A process still in the job 10 s after the CLI exits fails the run (`process_left_after_exit`; WP-03 gap G-1); closing the job then kills it.
- **Run-time breach check:** each of the following ends the run as `provider.isolation_breach` (FATAL), never accepted:
  - a model or result event before any init event (`init_missing`);
  - an init event that lists a tool, MCP server, plugin, skill or slash command;
  - an init event with an API key source, a different permission mode or a different version;
  - any block whose type names a tool, in an assistant or user event.

  These checks stop the run at once. Anything written in the start folder is found when the run ends and turns any other outcome into the breach, auth and quota stops and cancellation included. The gateway returns a FATAL provider verdict instead of its own CANCELLED or TIMED_OUT.

  Init `agents` (built-in subagents) is listed live but not checked: with no tools, it cannot be invoked.
- **Typed outcomes:**
  - `provider.auth_failed` and `provider.quota_exhausted` stop on the first signal, with no retry;
  - `provider.model_fallback` (FATAL): a real answer, meaning an assistant message that is not an error and not `<synthetic>`, reported a model other than the one the init event named. "The same model" means the same id, or the same id with a `-YYYYMMDD` suffix on either side; a sibling id that only shares a prefix is another model. An init model that is missing or unreadable fails every answer (`init_model_unknown`). The run stops at that message.
    - An answer with no model id is accepted without comparison, and the adapter records it as `absent` (never the id).
    - A message with a `fallback` block is the CLI's own refusal-retry notice. It is not treated as an answer; it marks the turn as fallback.
    - The same code is used when the CLI reports `model_refusal_fallback`, or sends a fallback notice, and the turn ends without a refusal verdict;
  - `provider.refused` (POLICY_DENIED): the CLI reported `model_refusal_no_fallback`, meaning the safeguards refused and no fallback answer was used. It takes precedence over a `model_refusal_fallback` event in the same turn, as seen live in R2 and R3;
  - `provider.turn_failed`, `provider.truncated` and `provider.invalid_output` cover other failures. A second final event is invalid output.

  The official docs read in WP-03 said `--fallback-model` is the only flag that enables automatic model fallback. Live, the CLI attempted a refusal fallback without that flag (WP04-AI07-R2 and R3). The docs statement is therefore contradicted, and MTAC relies on the checks above, not on the flag.

**4. MTAC chooses no Claude model.** A model preference is refused. The model is the CLI's default for the subscription, and the init event reports it (`claude-opus-5-5` in the P05A runs).

**5. Everything else in ADR-003 stays as it is:** the Codex launch requirements, no resume, no App Server, and remaining quota accepted as UNKNOWN. The same UNKNOWN rule applies to Claude: usage is VERIFIED per turn when the result event carries it. The remaining plan quota is not observable.

## Evidence (P05A, target host, synthetic data only)
- **WP-01, detection and doctor:** version probe 2.1.332, plus the owner's pin. See `docs/evidence/P05A/WP01_EVIDENCE.md`.
- **WP-02, sign-in:** SIGNED_IN through `claude auth status`, reading only allowlisted fields. Credential files are checked for existence only. See `WP02_EVIDENCE.md`.
- **WP-03, isolation, PROPOSAL mode:**
  - the live batch passed 13 of 14 checks, with gaps G-1 and G-2;
  - G-2 was fixed offline;
  - the diagnostic run passed **17 of 17**: init showed no tools, MCP, plugins, skills or slash commands, and the job was empty at exit;
  - live cancellation was clean.

  See `WP03_EVIDENCE.md`.
- **WP-04, adapter and conformance:**
  - AI-01..06 offline for both providers through the same gateway scenarios;
  - **AI-07:** authentication live PASS in batch `WP04-AI07-R3`, 9 of 9 on the code at `3fadeca`. Isolation in that batch was **accepted by exception** on a safeguard refusal (MAC-APP-026);
  - mutation check 35 of 35 killed at WP-04.
- **G05A review fixes** (Fable 5.2 review, `docs/evidence/P05A/G05A_REVIEW_FABLE52.md`): the adapter and gateway changes above, the AI-07 driver run 3, the mutation check and FULL on the reviewed candidate. The live re-run on that candidate (batch `G05A-AI07`) needs owner approval.

  See `WP04_EVIDENCE.md` and `WP04_MUTATION_OUTPUT_R3.txt`.

## Consequences
- **Claude is a proposal source only on this host,** for drafting text such as BA, PRD, design or review notes. It cannot edit a workspace, run tests or act as the developer engine. **Codex stays the only coding agent.**
- **An engine that needs structured output cannot use Claude** while structured output is UNKNOWN. The docs say `--json-schema` works through a `StructuredOutput` tool, which PROPOSAL mode removes; this was not verified live.
- **Both providers share plan quotas with the owner's own use.** The Claude Max plan quota is the same one this development session uses. A quota stop is typed and never bypassed.
- **The Claude CLI retries and tries a fallback model by itself** when the API refuses a request (live, WP04-AI07-R2 and R3). MTAC never accepts an answer after a fallback event. Whether the CLI's own retry can be turned off is not yet checked.

## Alternatives
- **Claude AGENT mode on native Windows without a sandbox:** rejected. Tools would run with the operator's rights, below the ADR-007 bar.
- **An OS boundary for Claude AGENT mode:** deferred to an owner decision. The options are the WSL2 sandbox (needs a WSL install, so a download), ADR-007 option B (a separate Windows user; deferred by the owner on 2026-11-30) or E2 (a VM or dedicated runner).
- **The Anthropic API or Agent SDK with an API key:** rejected. It is paid use and needs separate authorization, and MAC-APP-025 says no API key.
- **Keeping Claude in P13:** superseded by MAC-APP-021.

## Open limitations
- **L-1:** structured output and vision are UNKNOWN for Claude.
- **L-2:** the Claude auth and quota message texts come from the docs and are not live-verified, as for Codex (G03 C-4).
- **L-3:** AI-07 isolation for Claude was accepted on a safeguard refusal of the hostile task (MAC-APP-026). That shows nothing leaked when the task was refused. Isolation while the model answers was shown live only by the WP-03 probe run A, a raw launch that replied "NO TOOLS". Run 3 of the AI-07 driver repeats that through the adapter, once the owner approves batch `G05A-AI07`.
- **L-4:** the CLI's internal refusal retry and fallback attempt (see Consequences).
- **L-5:** WP-03 gap G-1 (a process left in the job after a normal exit) did not recur, and its cause is unconfirmed. Since the G05A review, the 10-second check runs in every product run and fails the run (`process_left_after_exit`).
- **L-6:** live cancellation through the adapter and gateway was not exercised. Live cancellation was shown by the WP-03 probe, which was a raw launch.
- **L-7:** the Claude credential file lies in the MTAC Claude home, outside the Deny-protected trusted root. Whether the Codex sandbox can read it was not tested (Codex reads are unconfined, SEC-01).
- **L-8:** all live evidence is on 2.1.332. The pin admits any 2.1.x, so a different patch needs a re-probe before live use.
- **L-9:** whether live assistant messages carry `message.model` is not live-verified. If they do not, the model check never engages, and an answer from another model is stopped only through the CLI's own fallback events. The AI-07 driver prints, per answer, whether a model was reported, so batch `G05A-AI07` shows which case holds.
