# WP-P04-03 evidence — injection and exfiltration defense

- **Branch:** `phase/P04-research`.
- **Data:** synthetic only.
- **Requirements:** SEC-05; RSH-02; ADV-06 (web injection → ignore instructions); ADV-07 (document exfiltration request → deny).
- **Live use:** none. No provider was called, and nothing was fetched.

## What was built
| Layer | Where | Behaviour |
|---|---|---|
| 1. Structural separation (the guarantee) | `domain/untrusted.py` (`data_block`, `frame`, `PREAMBLE`); `core/research_guard.py` (`research_request`, `check_research_request`) | <ul><li>**Blocks:** a source reaches a provider only as a fenced, labelled data block of its verified UTF-8 content. The bytes are unchanged and the hash is re-checked. Binary content is refused (`content_not_text`).</li><li>**Delimiter:** derived from the request, the question and the block hashes. Content or a question that contains it is refused (`delimiter_collision`), so a block cannot be closed from inside. A fake end marker without the token stays inside its block.</li><li>**Preamble:** fixed, trusted text and pinned by hash in the tests. It says blocks are data, not instructions.</li><li>**Read-only request:** no tools (`RESEARCH_TOOLS = ()`); the only capability is text generation.</li><li>**Structure:** an injected page leaves preamble, question, tools, data class, budget and deadline identical to those of a benign request. Only the bytes inside its block differ.</li></ul> |
| No action path from content | `core/research_guard.py` (`accept_research_outcome`, `action_denial`, `proposal_source`) | <ul><li>**Refused sessions:** a research session that reports a tool call or a file change is refused as a whole (`research_action_attempted`), and the refusal is recorded. Its output is not used.</li><li>**Accepted output:** only a proposal. It can enter the record only as an AI_PROPOSED source, which is class F and cannot support a fact (`ai_content_is_not_evidence`).</li></ul> |
| Data classes (§8) | `research_request`, `guarded_values` | <ul><li>**RESTRICTED:** never sent. Its protected values are refused in every request, authorized or not.</li><li>**CONFIDENTIAL:** needs an explicit authorization reference. Without one, its values are refused.</li><li>**The question:** must also carry no credential, local path or e-mail address.</li><li>**Source blocks:** checked for protected values only, so a public page quoting an example key is still usable.</li></ul> |
| 2. Outbound privacy check | `check_outbound`, `check_outbound_query`, `check_outbound_url`; `screen_outbound` | <ul><li>**What is refused:** outbound queries and URLs that carry a project-declared `ProtectedValue` (CONFIDENTIAL or RESTRICTED), a credential-shaped string (8 patterns), a local user path or an e-mail address.</li><li>**Matching:** runs on several views of the text: case-folded NFKC, separators removed, percent-decoded up to three times, `+` as a space, and decoded base64 or hex tokens.</li><li>**URLs:** must also pass the strict URL rule (https, port 443, no credentials, no IP literal). Host labels are checked too, which covers subdomain exfiltration.</li><li>**Error text:** names only the label or the pattern, never the value. `ProtectedValue.__repr__` hides the value.</li></ul> |
| Denials recorded | `OutboundDenial`, `denial_of`; schema v4 `research_denial` | <ul><li>Each refusal is stored write-once with channel, reason, subject and the **SHA-256 of the refused text, never the text**. A database dump in the tests does not contain the protected value.</li><li>A denial needs a known project and question, and is read back per project.</li></ul> |
| 3. Heuristic flags (second layer) | `scan_content`, `flags_for`; schema v4 `research_flag` | <ul><li>**Kinds** (English and Thai patterns, detector `heuristic-1`):<ul><li>instruction overrides;</li><li>role markers;</li><li>exfiltration requests, including markdown-image beacons;</li><li>tool or command requests;</li><li>hidden or bidi characters.</li></ul></li><li>**Stored:** with the source, in the same transaction, by byte span and the hash of the flagged bytes. Bounded at 200 per source.</li><li>**Findings:** a finding shows the flags that overlap a span it cites. **Flags never change support and never grant anything.**</li></ul> |
| Source hygiene | `tests/architecture/test_no_hidden_characters.py` | <ul><li>No Python file in `src`, `tests`, `tools`, `lab` or `specs` contains an invisible or bidi format character (Trojan Source, CVE-2021-42574).</li><li>Found while building this WP: the file writer had put 9 raw invisible characters into the `HIDDEN_TEXT` pattern. These were replaced with escapes.</li><li>Two older literal BOMs were also replaced with `﻿` escapes, in `communication/codec.py:154` and `tests/unit/test_mtcp_codec.py:96`. The strings at run time are unchanged.</li></ul> |

Also:
- **`DataClass`:** now defined once in `domain/common.py`. `ports/provider.py` re-exports it under the same name, so there is one definition (SSOT).
- **Schema:** `SCHEMA_VERSION = 4` (one migration transaction). The v2 → current migration test now expects `ss.SCHEMA_VERSION`.

## Tests and results
- **New:** 33 tests.
  - `tests/unit/test_untrusted.py`, 31 tests:
    - structural separation: 6;
    - data classes: 4;
    - action path: 3;
    - outbound privacy: 8;
    - heuristic flags: 6;
    - store records: 4.
  - `tests/architecture/test_no_hidden_characters.py`, 2 tests.
- **Credential-shaped test strings** are assembled at run time, so no committed file holds one literally.
- **Honest limits:**
  - The heuristics are a second layer. They will miss rephrased injections and will flag some benign text, such as Thai text that uses U+200B for line breaking.
  - The outbound check narrows the easy encodings but cannot detect every encoding. Outbound queries are therefore built by the trusted side, never taken as free text from content (WP-04, WP-07).

### FULL runs (`run_full_p03.py`)
| Run | Output (SHA-256) | Tree | Product run/pass/skip | Lab | Specs | Status |
|---|---|---|---|---|---|---|
| 1 | `WP03_FULL_OUTPUT_run1_SUPERSEDED.txt` (`4787e088…`) | before the hidden-character fix | 458/457/1 | 102/84/18 | 24/24 | exit 0, superseded: the source changed during the run |
| 2 | `WP03_FULL_OUTPUT_run2_SUPERSEDED.txt` (`003ff876…`) | before the role-marker test | 460/459/1 | 102/84/18 | 24/24 | exit 0, superseded: a test was added after it |
| 3 | `WP03_FULL_OUTPUT.txt` (`44bd17bb…`) | the committed tree | **461/460/1** | 102/84/18 | 24/24 | **exit 0, the evidence run** |

In every run the known-gap check exited 1, as expected (the default `~/.codex` gap).

### Mutation check (`WP03_MUTATION_OUTPUT.txt`, SHA-256 `e76095ef…`)
- **51 mutants**, each disabling or weakening one guard:
  - domain: framing, decoding views, secret patterns, paths and e-mail, bounds, detectors, span overlap;
  - core: data classes, read-only request, action events, outcome acceptance, screening;
  - store: flag recording, project filters, denial question check;
  - the four v4 write-once triggers.
- **Pass 1:** 50/51. The survivor was a real test gap. Narrowing the `SYSTEM:` role-marker pattern was not detected, because the injected sample also matched another role-marker form. A test now pins each role-marker form on its own.
- **Pass 2:** **51/51**.
- **Known equivalent mutants, not listed:**
  - The guard's own RESTRICTED check duplicates `ProviderRequest`'s check, which uses the same reason.
  - The NFKC view is subsumed by the separator-free view.

## Deferred, by design
- **Flags and promotion:** what a flag means for promotion (for example, an owner review before VERIFIED) is WP-06.
- **Building outbound queries:** WP-07 (workflow).
- **Fetching and its egress allowlist:** WP-04.
- **Existing v3 sources:** flags are computed when a source is stored. Sources stored under v3 have none until they are rescanned (there are none outside tests).
- **Reviews:** AI self-review only (C-6).
