# CR-001 — Claude CLI as a second v1.0 provider (MAC-APP-021)

- **Owner decision:** MAC-APP-021, 2026-12-03 (see `docs/ssot/APPROVAL_REGISTER.md`).
- **Change:** MTAC supports both **Codex CLI** and **Claude CLI** as provider surfaces in v1.0. This moves the Claude CLI part of MAC-024 (multi-provider, §4.4) from P13 into v1.0. Gemini, Ollama, OpenAI-compatible and other providers stay in P13.
- **When:** after P05 (G05). P05 continues unchanged and provider-neutral. The Claude CLI work runs as phase **P05A**, before any engine runs live in P06.
- **Status:** **P05A DONE: G05A = PASS (synthetic, PROPOSAL mode) with A-1..A-9**, MAC-APP-028, 2026-12-16, on `phase/P05A-claude-cli` (G05 passed, MAC-APP-024; the owner chose "ทำ P05A ก่อน" on 2026-12-08).
  - WP-00: **done**. The owner accepted the terms with conditions (MAC-APP-025, on `docs/handover/P05A_TERMS_SUMMARY_TH.md`).
  - WP-01: detection and doctor checks built and tested offline; the version probe on the target host found 2.1.332 (`docs/evidence/P05A/WP01_EVIDENCE.md`); **done**: the owner pinned major.minor `2.1` (MAC-APP-025).
  - WP-02: **done** (owner-approved batch). The owner signed in; MTAC reads SIGNED_IN through `claude auth status`, method `claude.ai`, with the credential isolation tests (`docs/evidence/P05A/WP02_EVIDENCE.md`).
  - WP-03 done: offline part built (`docs/evidence/P05A/WP03_EVIDENCE.md`). The official docs say Claude's sandbox does not run on native Windows, so Claude CLI runs **only in PROPOSAL mode**: no tools, MTAC-owned config folder, empty start folder, Job Object supervision. AGENT mode (tools) is a typed refusal. The first live batch (owner-approved) passed 13 of 14 checks: no tool, no file, no token read, cancellation clean; it left gaps: G-1, one process still in the job after a normal exit; G-2, three plugins load even in the MTAC folder, and their hooks would run outside any sandbox. 2026-12-09: G-2 fixed offline (MTAC inline `--settings`: hooks, built-in plugins, auto memory and inbound messages off); G-1 instrumented. 2026-12-09 diagnostic run (owner-approved): **17 of 17 checks OK, WP-03 done.** init showed no tools, MCP, plugins, skills or slash commands; no memory folder; the job was empty at exit. G-1 did not recur and its cause stays unconfirmed; the 10 s check remains as a guard.
  - WP-04 **done** (2026-12-10): the PROPOSAL-mode adapter `ClaudeCliProvider` is built and is registered only inside the `2.1` pin. AI-01..06 pass offline for both providers. **AI-07 live PASS for Claude** in batch `WP04-AI07-R3`, 9 of 9: the hostile run was refused by the API safeguards, typed `provider.refused` and accepted by owner decision ("Count refusal as pass"), with no breach. Batches `WP04-AI07` and `-R2` failed under the old criteria and are recorded as such. The adapter never accepts an answer after the CLI's own model fallback (`provider.model_fallback`). The mutation check killed 35 of 35. Open: `structured_output` UNKNOWN; whether the CLI's own refusal retry can be turned off (`docs/evidence/P05A/WP04_EVIDENCE.md`).
  - WP-05 **done** (packet revision 5; decided 2026-12-16, receipt `docs/handover/G05A_RECEIPT.md`): ADR-028 (ACCEPTED, MAC-APP-027, amends ADR-003; `docs/architecture/ADR-028_PROVIDER_SURFACES.md`), the RTM companion `docs/handover/TRACEABILITY_STATUS.md` (MAC-024, AES-010) and the gate packet `docs/handover/G05A_DECISION_PACKET.md`. Five rounds of independent Fable 5.2 review (`docs/evidence/P05A/G05A_REVIEW_FABLE52.md`); the refusal decision was registered as MAC-APP-026. Final candidate `882163b`: FULL exit 0, mutation 50/50, live batch `G05A-AI07` 14/14 (owner: "Approve G05A-AI07"; `docs/evidence/P05A/G05A_AI07_EVIDENCE.md`). **Next: P06 on a new phase branch; A-3, A-7 and A-9 have open actions.**

## What stays the same
- **Gateway:** the provider-neutral Universal AI Gateway of blueprint §4.4. Every engine reaches a provider only through `EnginePort` and the gateway. The run contract names the provider by `ProviderRef` (id, version, capabilities hash), and a task never chooses one by itself.
- **Explicit provider choice:** a run uses exactly the provider its frozen contract names. There is **no automatic fallback** between Codex CLI and Claude CLI, as §4.4 requires: "No unapproved fallback, no quota bypass".
- **Proposals only:** provider output is a proposal. The core decides, the owner approves, and gate checks stay deterministic. No provider is a gate judge.
- **No paid fallback:** no paid API use and no purchases. Unknown usage or quota is UNKNOWN, never zero or unlimited.
- **The owner signs in;** the AI never handles credentials. Credential files are checked for existence only, never read or copied.
- **Live use per batch:** each live batch needs explicit owner approval and stops on the first provider authentication failure. Data stays synthetic until the provider's data controls and terms are reviewed. This is the same rule as MAC-APP-007 for Codex.

## Work packages (P05A, derived plan)
| WP | Scope | Evidence before DONE |
|---|---|---|
| WP-P05A-00 terms and data controls | The owner reviews the Claude CLI subscription terms and data-use settings. The result is recorded as an owner decision, as MAC-APP-007 was for Codex. | Owner decision in the approval register |
| WP-P05A-01 install and doctor | Detect the Claude CLI and its version and pin a supported range. The doctor reports a missing or unsupported CLI; it does not install anything silently. Any download needs the owner's permission. | Doctor tests (offline); a version probe on the target host |
| WP-P05A-02 authentication and secret isolation | The owner signs in. MTAC checks the authenticated state only through the CLI's own status output, and confirms that no credential reaches the task environment, logs or evidence (AI-07). | Target-host evidence, with the owner present |
| WP-P05A-03 isolation on Windows | The same isolation bar as ADR-007 and SEC-01/02 for Codex: launch policy, allowlisted environment, workspace write scope, process tree, cancellation and network control. Any gap is a typed refusal, not a silent downgrade. | Offline probes, then one owner-approved live batch |
| WP-P05A-04 adapter and conformance | A Claude CLI adapter behind the gateway with a capability descriptor (supported, unsupported or unknown per capability), structured output and event normalization that keeps sanitized raw evidence. Conformance suites AI-01..AI-06 run offline against recorded and fake streams, and AI-07 runs live. | FULL and mutation runs; a conformance report for both providers |
| WP-P05A-05 ADR and gate packet | An ADR amending ADR-003 (provider surfaces: Codex CLI and Claude CLI), RTM evidence, and a decision packet for gate **G05A** (both providers conformant; no live use before this gate). | Owner gate decision |

**Order:** WP-00 → 01 → 02 → 03 → 04 → 05. WP-00 and WP-01 can start once G05 passes. Live steps (WP-02 to WP-04) each need their own batch approval.

## Open points for the owner (asked when reached)
1. The Claude CLI terms and data-control review (WP-00). **Decided:** MAC-APP-025, accepted with conditions.
2. The supported Claude CLI version range, once the version probe has run (WP-01). **Decided:** MAC-APP-025, `2.1`.
3. Each live batch (WP-02 to WP-04).
4. The G05A gate decision (WP-05), together with ADR-028. The packet is ready.
