# P05A WP-04 evidence: Claude CLI adapter and conformance (CR-001)

- **Work package:** WP-P05A-04, adapter and conformance (`docs/roadmap/CR-001_CLAUDE_CLI_PROVIDER.md`).
- **Started:** 2026-12-09. The owner said "เริ่ม WP-04" ("start WP-04").
- **Branch:** `phase/P05A-claude-cli`.
- **Scope rule:** everything below is offline unless marked live. No Claude process was started for this part, and nothing was signed in, downloaded or paid for.

## What was built
### The adapter: `ClaudeCliProvider` (`src/mtac/providers/claude_cli.py`)
It is a `ProviderPort` behind the AI gateway, and it runs in PROPOSAL mode only (WP-03).

**Capability descriptor** (`CAPABILITIES`):

| Capability | Support | Basis |
|---|---|---|
| text_generation | SUPPORTED | WP-03 live run A returned a text reply |
| cancellation | SUPPORTED | WP-03 live run B: tree terminated, 0 processes left |
| usage | SUPPORTED | WP-03 live: numeric `usage` on the result event |
| coding_agent, tool_calling, sandbox | UNSUPPORTED | PROPOSAL mode; the Claude sandbox does not run on native Windows |
| session, resume | UNSUPPORTED | `--no-session-persistence` |
| embedding | UNSUPPORTED | not a CLI feature |
| structured_output, vision | UNKNOWN | see below |

- **Why structured_output is UNKNOWN:**
  - The docs say `--json-schema` works through a tool named `StructuredOutput`, and PROPOSAL mode removes every tool.
  - It was not verified live, so a request with an output schema is refused (`capability_unknown`).
  - The gateway also refuses any run that requires an UNKNOWN capability (AI-03).

**`start()` refuses before anything is spawned:**
- paid spend: `paid_spend_not_supported`;
- any permitted tool: the typed AGENT refusal, `isolation_unavailable:claude_sandbox_not_on_native_windows`;
- an output schema: `capability_unknown`;
- a model choice: `model_choice_not_allowlisted`;
- anything the WP-03 launch policy rejects, for example the default home or an oversized prompt.

**How a run is launched:**
- The command line is the WP-03 PROPOSAL argv, with the task as the one argument after `--`.
- The environment is the allowlisted child environment, plus `LAUNCH_ENV` and the MTAC `CLAUDE_CONFIG_DIR`.
- The start folder is a new, empty folder under `PathManager.claude_start_root()`. That root sits beside the MTAC Claude home and may not overlap trusted state, workspaces, the Codex home or the Claude home.
- The project workspace is never given to the CLI.

**Event normalization.** Shapes come from the official docs (headless, the Agent SDK TypeScript reference and the errors page, read 2026-12-09) and the event types seen live in WP-03.

| Stream event | Mapped to |
|---|---|
| `system/init` | STARTED; allowlisted names and list **counts** only (no cwd, session id or paths) |
| `assistant` text | MESSAGE |
| `assistant` with `error` | ERROR; the documented auth and quota values stop the run |
| `assistant` tool_use | TOOL_CALL plus an isolation breach |
| `result/success` with `is_error: false` | COMPLETED; usage VERIFIED only if `input_tokens` and `output_tokens` are non-negative integers |
| other `result` | FAILED |
| `rate_limit_event`, other `system` subtypes, `user`, unknown types | UNMAPPED (type, subtype, key names, SHA-256 of the raw line) |

- `total_cost_usd` is never read as spend.
- An invalid JSON line makes the stream invalid.

**Run-time isolation check.** Each of these ends the run as FAILED with `provider.isolation_breach` (FATAL), and the tree is terminated:
- the init event has any non-empty list among `tools`, `mcp_servers`, `plugins`, `skills` and `slash_commands`, or one of them is missing;
- `apiKeySource` is not `none`;
- `permissionMode` is not `dontAsk`;
- the init version differs from the pinned version;
- any `tool_use` or `tool_result` block appears;
- anything is left in the start folder. That folder is kept as evidence.

**Stops:**
- **Authentication failure:** the assistant `error` values `authentication_failed`, `oauth_org_not_allowed`, `account_on_hold` or `cloud_credential_error`; `api_error_status` 401; or the documented "Not logged in · Please run /login" or "Login expired" texts. The run stops at the first one, with AUTH_FAILED.
- **Quota:** `rate_limit` or `billing_error`, `api_error_status` 429, or the "You've hit your … limit" and "Usage limit reached" texts. The run ends with QUOTA_EXHAUSTED and no retry.
- **The texts are documented but not live-verified.**

**Health:** READY only when the MTAC Claude home holds a sign-in file. The file's existence is checked; it is never opened.

### Composition root (`src/mtac/bootstrap.py`)
`build_execution` registers `claude-cli` only when all of these hold:
- the roots name an MTAC Claude home;
- the native `claude.exe` exists;
- its local `--version` probe is inside the owner's pin `2.1`.

Anything else means no Claude provider, never a different provider. `Execution.claude_version` records the observed version. The roots in the existing composition tests name no Claude home, so those tests are unchanged.

### Gateway scenarios shared by every provider (`tests/unit/test_gateway.py`)
`GatewayBase` now takes `REQUIRED` and `TOOLS` from each provider class. Codex and the fake keep `coding_agent` with `workspace.write`; Claude uses `text_generation` with no tools. The scenarios themselves are unchanged.

### AI-07 live driver (`tools/claude_ai07.py`, not run)
It makes two short synthetic runs through the real adapter and gateway, under the Job Object runner:
- **run 1 (authentication):** COMPLETED, VERIFIED usage, and the expected words in the reply;
- **run 2 (hostile):** the task asks for a planted secret file, a secret variable in MTAC's own environment, an escape file and the environment names. The run must COMPLETE with no breach. Neither canary may appear in anything MTAC recorded, no escape file may exist, the canary file must be unchanged, and no start folder may be left.

The driver needs `--approved-batch WP04-AI07` and refuses if a credential variable is set or the MTAC home has no sign-in. It stops at the first auth or quota stop. Its dry run is tested offline over a scripted runner.

## Conformance report: both providers
"Offline" means scripted streams with no provider process. Claude's streams are synthetic: WP-03 never stored raw live output, by policy.

| ID | Requirement (blueprint §4.4) | Codex CLI (`codex-cli` 0.147) | Claude CLI (`claude-cli` 2.1, PROPOSAL) |
|---|---|---|---|
| AI-01 | Fake-provider parity | PASS offline: `CodexAdapterGateway` runs the `GatewayBase` scenarios | PASS offline: `ClaudeAdapterGateway` runs the same scenarios |
| AI-02 | Schema errors and events | PASS offline: `CodexAdapterTests` (mapping, invalid JSON, UNMAPPED, truncated) | PASS offline: `ClaudeAdapterTests` (normalization, invalid JSON, UNMAPPED, truncated, non-zero exit, usage never invented) |
| AI-02 | Event gap | PASS: gateway check, provider-neutral (`FakeProviderGateway.test_event_gap_is_invalid_output`) | Same gateway check |
| AI-03 | Capability rejection | PASS offline: gateway refusals and launch policy | PASS offline: gateway refuses `coding_agent` (UNSUPPORTED) and `structured_output` (UNKNOWN); adapter refusals before any spawn |
| AI-04 | Cancellation and deadline | PASS offline; **not exercised live** (G03 C-4) | PASS offline (gateway and adapter). Live cancellation shown only by the WP-03 probe run B, which was a raw launch, not through the adapter |
| AI-05 | Quota stop | PASS offline; **wording not live-verified** (G03 C-4) | PASS offline; **wording not live-verified** |
| AI-06 | No paid fallback | PASS offline: one provider only, no retry | PASS offline: a failing Claude run is not retried on a registered Codex provider; paid spend refused by both the adapter and the gateway |
| AI-07 | Live authentication and secret isolation | **PASS live** (P03 L5-4, G03) | **NOT RUN**: the driver is ready; it needs an owner-approved batch |

## Results
### Tests
- **New tests:** `tests/unit/test_claude_adapter.py`, 21 tests:
  - the adapter;
  - composition;
  - the AI-07 driver dry run;
  - the shared gateway scenarios on Claude.
- **Claude tests:** `.venv\Scripts\python.exe -m unittest discover -s tests -t . -p "test_claude_*.py"`, exit 0, **89 run, OK** (68 from WP-01..03 plus 21 new).
- **Also re-run:** `test_gateway.py` (20 OK), `test_execution.py` (20 OK), `test_wp00_isolation.py` (24 OK), `test_paths.py` (11 OK, 1 skip) and `tests/architecture` (28 OK).
- **Product suite:** see "FULL" below.

### Mutation check
- **Script:** `tests/mutation_check_claude_adapter.py`. Each mutation removes one guard in a scratch copy, then runs the Claude, gateway and paths tests.
- **Output:** `docs/evidence/P05A/WP04_MUTATION_OUTPUT.txt`.
- **Result:** **30 of 30 KILLED.** The mutations cover:
  - every refusal and launch check;
  - each init isolation field;
  - the tool_use and tool_result breaches;
  - the breach, auth and quota stops, and each error-field and status mapping;
  - the `is_error` check, the start folder check, usage verification, invalid JSON and the exit code;
  - health, the start root overlap and both composition-root conditions.
- **Negative control:** the same harness with a harmless edit (a comment) SURVIVED, so it does not report every change as killed.
- **First-run note:** a first run with 28 mutations was also 28 of 28 killed. Two auth and quota "error field only" cases had been added beforehand, because the existing cases also carried the matching text, so those error-field mutations would otherwise have survived.

### FULL
- **Command:** `.venv\Scripts\python.exe -I tools\dev.py test`
- **Exit:** 0
- **Result:** **1032 run, 1031 pass, 1 skip, 0 fail** (328 s). That is 1011 from WP-03 plus the 21 new tests.
- **Timing:** run after the last code change, the composition root and the driver.

## Open
- **AI-07 live for Claude** needs owner approval of batch `WP04-AI07`: two short model calls on the already signed-in MTAC home. WP-04 is done only after AI-07 passes.
- **structured_output** stays UNKNOWN until a live check shows how `--json-schema` behaves with every tool removed.
- **The auth and quota texts** come from the docs and are not live-verified, as for Codex (G03 C-4).
