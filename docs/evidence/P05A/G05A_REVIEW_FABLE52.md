# G05A independent AI review (Fable 5.2) and dispositions

- **Why:** the owner asked on 2026-12-10 for a reviewer sub-agent on Fable 5.2: "ในทีมงานของคุณควรมี sub agent ที่คอยทำหน้าที่ตรวจสอบ และ รีวิว ใช้ Fable 5.2" (your team should have a sub-agent that checks and reviews, using Fable 5.2).
- **Reviewer:** a read-only sub-agent, model set explicitly. It reported "Fable 5.2 (claude-fable-5-2)".
- **What it did not do:** no edits, no CLI or model call, no network, no credential file opened. It ran offline unit tests and in-memory probes of the adapter over the scripted test runner.
- **Reviewed:** commit `297a15e`, namely the G05A packet, ADR-028 and the TRACEABILITY_STATUS changes. It checked them against the approval register, CR-001, the G05 packet and receipt, the P05A evidence and the code.
- **Status:** AI review, not independent human review. The author (Claude Code on Opus 5.5) checked every finding in the code or the evidence before acting on it.

## Result
- **Severity counts:** 0 BLOCKER, 9 MAJOR, 7 MINOR, 1 NIT group.
- **Overall view:** "Accept after fixes; not as written."
- **Verified correct by the reviewer:**
  - candidate identity and tree;
  - FULL SHA-256 and counts;
  - all 221 source hashes;
  - test counts (93);
  - the mutation file counts;
  - the live batch results and owner quotes;
  - the G05 row updates.

## Findings and dispositions
"Confirmed" means the author reproduced or read the gap in the code or evidence.

| # | Sev. | Finding (short) | Confirmed | Disposition |
|---|---|---|---|---|
| 1 | MAJOR | The job-empty check after exit (WP-03 G-1) exists only in the probe; the adapter silently kills leftovers on close | yes (`_pump` had no `active()` call) | **Fixed** in `8a1a08e`: a process still in the job 10 s after the CLI exits fails the run (`provider.isolation_breach`, `process_left_after_exit`). Test and mutation added |
| 2 | MAJOR | A stream with no `system/init` event is accepted as COMPLETED, so every init check is skipped | yes (all checks ran only on an init line) | **Fixed** in `8a1a08e`: a model or result event before init is a breach (`init_missing`). Test and mutation added |
| 3 | MAJOR | "Fallback answer never accepted" rests on one event subtype; the init model is never compared; ADR wording on precedence is wrong; the WP-03 doc fact on `--fallback-model` was contradicted live | yes | **Fixed** in `8a1a08e`: a real (non-error, non-`<synthetic>`) assistant message from a model other than the init model stops the run as `provider.model_fallback`. Precedence stated in ADR-028. The doc contradiction is recorded in ADR-028 and the packet. **Not live-verified:** whether live assistant messages carry `message.model` equal to the init model. Batch `G05A-AI07` would show it |
| 4 | MAJOR | The owner decision "Count refusal as pass" is not in the approval register | yes | **Fixed:** registered as **MAC-APP-026**, with the question, options, words and scope |
| 5 | MAJOR | The AI-07 and AI-06 labels are stronger than the evidence; the isolation checks were vacuous on a refusal; the call counts are wrong | yes | **Fixed in text:** AI-07 is "auth PASS live; isolation ACCEPTED BY EXCEPTION (refusal, MAC-APP-026)", and AI-06 is "PASS offline; provider-internal retry observed live, uncontrolled". **Code:** the AI-07 driver gained run 3 (the WP-03 task, which was answered, not refused) in `8432615`. Running it needs owner approval of batch `G05A-AI07` |
| 6 | MAJOR | A credential variable is only stripped, not a stop, in the adapter | yes | **Fixed** in `8a1a08e`: `start()` refuses with `credential_variable_set`. Test and mutation added |
| 7 | MAJOR | The gateway masks a FATAL breach as CANCELLED or TIMED_OUT; a start-folder breach loses to an auth stop | yes | **Fixed** in `8a1a08e`: the gateway returns a FATAL provider verdict, and a breach beats any non-FATAL status. Tests and mutations added. The ADR now says start-folder writes are detected at the end of the run |
| 8 | MAJOR | Risk not analysed: the Claude credential file is outside the Deny-protected trusted root, and could be readable by the Codex sandbox (reads unconfined, SEC-01) | not tested (an ACL or sandbox read test was not run) | **Disclosed** as constraint **A-7**, with an offline existence or ACL probe proposed before P06 uses both providers. Accepting it is the owner's decision |
| 9 | MAJOR | "MET" for the isolation bar overstates it: PROPOSAL mode is a configuration-level control on a vendor CLI with no OS boundary | yes | **Fixed in text:** the row is "ACCEPTED BY OWNER DECISION (configuration-level)", and ADR-028 states its relation to ADR-007. The network is not controlled; that is stated |
| 10 | MINOR | `--json-schema` and `--system-prompt` are allowlisted although unverified | yes | **Fixed** in `8a1a08e`: removed from the allowlist; a test now refuses them |
| 11 | MINOR | Fail-open edges: tool-like block types outside the list, failed-then-success final events, init `agents` | yes for the first two | **Fixed** in `8a1a08e`: any block type containing "tool" is a breach, and a second final event is invalid output. Init `agents` (built-in subagents) is disclosed in ADR-028; with no tools they cannot be invoked |
| 12 | MINOR | The pin is major.minor; all live evidence is on 2.1.332 | yes | **Disclosed** as constraint **A-8**: evidence is valid for the observed patch, and a different 2.1.x needs a re-probe before live use |
| 13 | MINOR | Mutation output not candidate-bound; the negative control is not in an artifact; the launch-policy coverage claim is overstated | yes | **Fixed:** the script prints the candidate commit and tree state and includes a control that must SURVIVE. It was re-run on the new candidate. The packet says only whole-call removal of the launch check is mutated |
| 14 | MINOR | The misdirected sign-ins were in the WP-03 batch, not WP-02 | yes (`WP03_EVIDENCE.md`) | **Fixed** in the packet |
| 15 | MINOR | Not disclosed: the AI-07 runs went through product code; `claude-cli` is registered by default in the composition root before G05A | yes | **Disclosed** in the packet (nothing in the product calls it: `AttemptRunner` requires `coding_agent`) |
| 16 | MINOR | `claude.exe` origin not enforced; subscription overage billing not addressed; structured output (CR-001 WP-04 scope) not delivered; the post-PASS statuses are not stated | yes (overage: unverified) | **Disclosed:** the exe origin and overage settings are owner checks (A-9); the structured output scope deviation is stated; post-PASS statuses are stated in the packet |
| 17 | NIT | TRACEABILITY header "RTM byte-identical"; S-1 caveat missing on three G05 rows; status words; FULL artifact has no overall-exit line | yes | **Fixed:** header and caveats corrected. The FULL exit is recorded in the packet; the status words follow the G05 packet's practice |

## Candidate after the fixes
- `8a1a08e`: adapter and gateway fixes.
- `8432615`: the AI-07 driver run 3.

The mutation check and FULL were re-run on `8432615`. See the G05A packet.
