# Review record: AS_BUILT_ARCHITECTURE.md (Fable 5.2, 2026-12-28)

- **Reviewer:** Fable 5.2 sub-agent, read-only. It read the source and did not run tests or render the Mermaid.
- **Verdict:** "OK after fixes". There were 7 MAJOR, 8 MINOR and 2 NIT findings.
- **Verification:** before fixing, Claude Code (Opus 5.5) re-checked the main claims against the code. The checks were:
  - `open_cli_session` calls `build_platform` and `build_core` only;
  - `build_execution`, `build_verification` and `build_attempt_runner` are called only from `tools/p03_slice.py`;
  - the verifier and the attempt never call the Governor;
  - `MemoryService`, `research_guard` and `fetcher` are not constructed in `src/` or `tools/`;
  - `codec` is used only for `parse_timestamp`;
  - Claude declares `CODING_AGENT` and `SANDBOX` unsupported;
  - Codex launches with `network_access=false`;
  - C-3 is worded as in the approval register;
  - the collector docstring says "NOT isolation".

| # | Sev | Finding | Disposition |
|---|---|---|---|
| 1 | MAJOR | sequence diagram: the Governor emits no gate event in the attempt path | fixed: the gate is a separate `approval.submit` + `decide_gate` step |
| 2 | MAJOR | the facade does not start the attempt | fixed: the harness calls `AttemptRunner.run` |
| 3 | MAJOR | "WIRED / product path" overclaimed: the CLI reaches only `build_core` | fixed: new statuses CLI / HARNESS |
| 4 | MAJOR | `memory_service`, `research_guard` and `fetcher` were shown as wired | fixed: BUILT, NOT WIRED |
| 5 | MAJOR | Claude has no caller on any wired path | fixed: dashed edge, "registered, no caller yet" |
| 6 | MAJOR | the collector was shown as trusted; the candidate runs inside it (C-3) | fixed: an untrusted verification child; only the verifier checks are trusted |
| 7 | MAJOR | "C-2..C-7" was mislabelled as candidate isolation | fixed: C-3, with C-2 and C-4..C-7 listed as still applying |
| 8 | MINOR | no `EnginePort` implementation exists | fixed: stated in the definitions and in gap 3 |
| 9 | MINOR | the Codex preflight runs per spawn, not at registration | fixed |
| 10 | MINOR | the CLI still has `research fetch` | fixed |
| 11 | MINOR | CLI command list | fixed |
| 12 | MINOR | the sequence diagram omitted steps | fixed: prepare, candidate.created, IntegrityGuard, provider.start |
| 13 | MINOR | the Codex network claim | fixed: sandboxed egress denied; the CLI's own connection is uncontrolled |
| 14 | MINOR | `codec.py` is not on any path | fixed: BUILT, NOT WIRED |
| 15 | MINOR | CORE-03 name, Acceptance not a §4.1 engine, Security "partial" undefined | fixed |
| 16 | NIT | module lists | fixed |
| 17 | NIT | the header claimed the review before it finished | fixed |
