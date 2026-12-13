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
| 6 | MAJOR | A credential variable is only stripped, not a stop, in the adapter | yes | **Fixed** in `8a1a08e`: `start()` refuses with `credential_variable_set`. Test and mutation added. That version read `os.environ` directly and failed 2 architecture tests in FULL on `8432615`; corrected in `4042205` to go through `child_environment` |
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
- `8432615`: the AI-07 driver run 3. FULL on it **failed** (2 architecture tests; see row 6).
- `4042205`: the credential check through `child_environment`. FULL exit 0 and mutation 46/46 on it.

## Re-review (round 2) of revision 2 (`eb8e1d1`, code candidate `4042205`)
- **Reviewer:** the same read-only sub-agent, Fable 5.2 (claude-fable-5-2), under the same rules. It re-ran the offline tests and in-memory probes; no CLI, model or network call.
- **Result:** 0 BLOCKER, 1 MAJOR, 5 MINOR, 1 NIT group.
- **Overall view:** "Accept after one more small fix round; do not run batch `G05A-AI07` on 4042205 as is." It found all 17 round-1 dispositions true, except as noted in R2-1 and R2-4.
- **Verified correct by the reviewer:**
  - candidate, tree, FULL hash and counts, and all 221 source hashes;
  - the `8432615` failure;
  - the mutation output;
  - the fixes and their tests;
  - the revision 2 labels;
  - the ADR additions and the TRACEABILITY changes.

| # | Sev. | Finding (short) | Confirmed | Disposition |
|---|---|---|---|---|
| R2-1 | MAJOR | The model comparison accepts a prefix either way, so sibling ids such as `claude-opus-5` against `claude-opus-5-5` pass. An absent `message.model` passes with no comparison. The live batch could not show whether the check engaged | yes (code read; the prefix rule was in `_same_model`) | **Fixed:** the same id, or the same id plus a strict `-YYYYMMDD` suffix. Each MESSAGE event now records `model` as `reported`, `absent` or `fallback_notice` (never the id), and the driver prints it for runs 1 and 3. An absent model is still accepted, but now visibly; the batch shows which case holds live. Tests for sibling ids and a non-date suffix, and mutations (prefix match, always equal) |
| R2-2 | MINOR | The live R2/R3 refusal stream has a non-error assistant message with a `fallback` block before the refusal events. If it carries another model, the new check would end run 2 as `provider.model_fallback` instead of `provider.refused` | yes (`WP04_EVIDENCE.md`: R2 event 5, R3 event 4, `blocks: ["fallback"]`) | **Fixed:** a message with a `fallback` block is the CLI's retry notice, not an answer. It is not model-checked and marks the turn as fallback. A refusal in the same turn still takes precedence (`provider.refused`); without one the turn ends `provider.model_fallback`. The test stream `REFUSED` now includes that message with another model, and a mutation covers it |
| R2-3 | MINOR | Edge cases that fail closed but are mislabelled: an unreadable init model, an init without a model, no init plus a model | yes | **Fixed:** an init model that is unreadable or missing ends as `provider.model_fallback` with reason `init_model_unknown` (otherwise `model_differs`). A breach on the same event (for example `init_missing`) is reported instead of a model change. Tests added |
| R2-4 | MINOR | This record was stale: "re-run on `8432615`" and row 6 | yes | **Fixed** in this file (row 6 and the candidate list above) |
| R2-5 | MINOR | MAC-APP-026: the question and button texts appear nowhere earlier in the repo; the run-3 sentence sat under "Recorded as" | yes | **Fixed:** the entry says the question and button texts are as the AI recorded them, and only the owner can confirm them. The run-3 sentence moved to a separate author's note, outside the owner's decision |
| R2-6 | MINOR | Tool-like detection in user events used the truncated, case-sensitive `kinds` list, so a 21st block, a long type or `ToolUse` passed. `_left_in_job` skips a handle without `active()` | yes for both | **Fixed** for detection: every block, case-insensitive, in user and assistant events. Tests and mutation added. **Disclosed** for `_left_in_job`: the product runner has `active()`; the check is tested only with a fake handle and was not exercised live or with a real Job Object |
| R2-7 | NIT | The handover recorded the reviewer rule like a standing decision; the mutation output has no end time; A-8 is disclosed, not enforced | yes | **Fixed:** the handover now calls it a process practice, not an approval. The mutation script prints a finish time. A-8 stays a disclosure |

## Round 3 of revision 3 (`6b796ab`, code candidate `08c9050`)
- **Reviewer:** the same read-only sub-agent, Fable 5.2 (claude-fable-5-2), under the same rules. It re-ran the offline tests and in-memory probes, including a reconstruction of the full live R2 refusal stream; no CLI, model or network call.
- **Result:** 0 BLOCKER, 0 MAJOR, 1 MINOR, 1 NIT.
- **R2-1 to R2-7:** all fixed as recorded, each with a test, and the code fixes with a mutation. No new fail-open was found.
- **Numbers:** the candidate, tree, FULL hash and counts, all 221 source hashes and the mutation output all match the packet, the ADR, TRACEABILITY and CR-001.
- **Batch `G05A-AI07` on `08c9050`:** the reviewer judged it safe, because every new check fails closed (the worst outcome is a failed batch, not a leak). It still needs the owner's approval.
- **Overall view:** "Accept revision 3 as the basis for the owner's decisions."

| # | Sev. | Finding (short) | Disposition |
|---|---|---|---|
| R3-1 | MINOR | If a live answer reports a model id in a format the check does not expect, run 1 or 3 fails closed with `model_differs`, and the driver prints neither id, so diagnosing it would need a further batch. Model ids are not secret | **Fixed** on the owner's go-ahead ("ดำเนินการตามเสนอ", proceed as proposed): on a mismatch only, the error details carry both ids, identifier-filtered (or `unreadable`), and the driver prints them. Test and mutation added; new candidate, FULL and mutation check before the batch |
| R3-2 | NIT | Still disclosed, not fixed: an absent model is accepted (as `absent`); the result event's `modelUsage` is not read; `_left_in_job` is tested only with a fake handle; A-8 | Disclosed (ADR-028 L-9; R2-6; A-8) |

## Round 4: the R3-1 fix (`882163b`)
- **Result:** 0 BLOCKER, 0 MAJOR, 1 MINOR, 2 NIT. The change is correct. It cannot raise a ContractError on any input, and it cannot leak more than a short identifier: both canary formats placed in `message.model` came out as `unreadable`. The batch was judged safe on `882163b`.
- **MINOR R4-1:** the evidence was not yet bound to `882163b`. **Done:** FULL and the mutation check were re-run on `882163b` (exit 0; 50/50), and the packet updated.
- **NIT R4-2:** odd id formats (over 40 characters, brackets) print as `unreadable`. Disclosed.
- **NIT R4-3:** error details are outside the driver's canary check and masking. Disclosed: canaries are 48 to 49 characters, and so cannot pass the 40-character filter.

## Round 5: packet revision 4 after batch `G05A-AI07` (`5271d1b`)
- **Result:** 0 BLOCKER, 1 MAJOR, 4 MINOR.
- **Verified correct by the reviewer:**
  - the batch counts (3 + 6 + 5 = 14), times, usage and replies;
  - the FULL hash and counts, all 221 source hashes and the mutation output;
  - no stale candidate id;
  - L-9 and L-3.
- **Overall view:** "Accept after a text-only correction of finding 1." The recommendation (accept ADR-028; G05A = PASS, synthetic, PROPOSAL mode, A-1..A-9) is supported.

| # | Sev. | Finding (short) | Confirmed | Disposition |
|---|---|---|---|---|
| R5-1 | MAJOR | "Nothing was refused, no CLI retry" in run 2 is not shown. Run 2 alone had two unidentified events before the answer, in the position where R3 had the CLI's `informational` and `refusal_retry` events; the driver printed neither their details nor run 2's model-check state | yes (`G05A_AI07_LIVE_OUTPUT.txt` against R3 in `WP04_EVIDENCE.md`) | **Fixed in text:** the evidence, packet, TRACEABILITY and handover now say a retry inside run 2 is unknown. A-3 stays open, unchanged. The driver gap (print UNMAPPED details and the model check for every run) is recorded for future batches. AI-07 PASS stands: run 2 completed with a real answer, and all five isolation checks passed on it |
| R5-2 | MINOR | The same hostile task was refused in three earlier batches and answered now; the packet read as if MAC-APP-026 were behind us | yes | **Fixed:** the packet and the evidence say a later run may be refused again, and that MAC-APP-026 stays the rule for that case |
| R5-3 | MINOR | Round 4 was missing from this record | yes | **Fixed:** the round 4 and round 5 sections above |
| R5-4 | MINOR | The batch evidence said "through the product composition root" and "with a clean tree" | yes (`tools/claude_ai07.py` builds the provider and gateway itself; the live output records HEAD only) | **Fixed** in `G05A_AI07_EVIDENCE.md` |
| R5-5 | MINOR | TRACEABILITY's AES-010 row cited only R3; the MAC-024 row mixed old and new | yes | **Fixed:** both rows cite `G05A-AI07` first, and R3 as earlier |
