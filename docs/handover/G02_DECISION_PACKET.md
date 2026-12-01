# G02 decision packet — P02 Discovery skeleton (Windows target host)

**Prepared:** 2026-12-01 by Claude Code (AI self-review, not independent human review).
**Decision owner:** the Product Owner. Every mandatory G02 check must pass on its own; there is no averaging. This packet recommends; it does not decide.

**Gate definition (sources):**
- **ACCEPTANCE_CRITERIA:** "G02 approved intent and path/config".
- **MASTER_BLUEPRINT §9:** "G02 validated understanding + path/config tests".
- **TEST_PLAN_ALL_DIMENSIONS G02 row:**
  - PATH-01–06, including Windows confinement for junction, UNC and long paths;
  - CFG-01–05; INT-T01–04; PROJ-01;
  - thresholds: path escape denied, config precedence, seeded conflicts 100 %.
- **RTM rows:** AES-002, AES-003, INT-01–04 and MAC-001 (P02/G02).
- **Blueprint risk controls assigned to G02:** AR4-03, AR4-04, AR4-09, AR4-16.
- **Engine contract:** ARCH-R4-01, whose G02 part is import fitness on the actual package graph.

## Candidate and environment
- **Branch:** `phase/P02-discovery`. The commit that adds this packet is the candidate; its SHA is recorded in the commit, in PROJECT_HANDOVER.md and in the remote read-back after push. It is not merged to `main`.
- **Target host** (ADR-026): Windows 11 Home Single Language x64 build 26300. `LongPathsEnabled=1`.
- **Runtime:** repo `.venv` on CPython 3.13.5 x64 (ADR-024), created by `setup.bat`.
- **Dependencies:** the product has no runtime dependencies. Lab and spec dependencies are hash-pinned.
- **FULL suite:** `test-full.bat --out docs/evidence/P02/G02_FULL_OUTPUT.txt`, last run 2026-12-01 after the fixture corrections, on base `b3ac657` plus the working tree listed by SHA-256 in the output. Overall exit 0.

  | Suite | Run | Pass | Skip | Fail |
  |---|---|---|---|---|
  | product (`tests/`) | 91 | 90 | 1 | 0 |
  | lab | 102 | 84 | 18 | 0 |
  | specs | 24 | 24 | 0 | 0 |

  - The product skip is the PATH-04 symlink variant: privilege 1314, Developer Mode is off.
  - The 18 lab skips are Linux-only or need a logged-in MTAC home. They are not passes.
  - The default `~/.codex` known gap FAILs as recorded (expected; MTAC never uses that home).
  - Output SHA-256: `ce7e6fdbddedd900277c0f3be135eb368540433559f5ad73e8eb8994c971c88e`.
- **Hash binding to the commit:** the FULL output hashes working-tree bytes. Because `core.autocrlf=true`, the code candidate (the commit that adds the INT-T02 fixture corrections; its SHA is in PROJECT_HANDOVER.md, read back from the remote) stores `tests/architecture/test_composition_root.py` with LF, while the working copy has CRLF. With CRLF restored, the committed blob hashes to exactly `e0998c4b…`, the value in the output. `lab/p01/requirements-lab.txt` (unchanged since P01; every earlier FULL output records the same `46a0ca27…`) has mixed line endings in the working copy and is identical to its blob once CR characters are removed. The other 83 listed files match byte for byte or with CRLF restored (checked: 85 files, 0 content differences). Later commits that change only this packet do not change the code that was tested.
- **Mutation check** of the domain guards: 12/12 mutations killed (`docs/evidence/P02/WP05_MUTATION_OUTPUT.txt`). `src/mtac/domain` is byte-identical to the mutation-checked commit `14aa310`. It was re-run after the fixture corrections: 12/12 killed (`G02_MUTATION_OUTPUT.txt`).
- **Fixture corrections (2026-12-01):** after the INT-T02 AI-team review, `tests/unit/domain_fixtures.py` changed (statements, one dimension, 2 new explicit items, 1 extra alternative) and FULL was re-run. The FULL numbers above are from that re-run.
- **Data:** synthetic only. No live provider call was made in P02.

## Row by row (proposed status is the AI's assessment; status words per EVIDENCE_PROTOCOL)
| Row | Requirement (abridged) | Evidence | Proposed | Open limitations |
|---|---|---|---|---|
| PATH-01 | different drive, CWD, Unicode, spaces | Thai text and spaces in roots; same result from another CWD; roots on C: and F: (WP01_02) | **PASS** | — |
| PATH-02 | source, wheel and bundle resolution | resource-name validation; typed missing resource; wheel contents verified (WP01_02) | **PARTIAL** | no packaged resources exist yet, and **bundle resolution is NOT_RUN**. The bundle is produced at P12 |
| PATH-03 | nonexistent or denied path | nonexistent path validates; a parent with a Deny ACE gives a typed `cannot_create` | **PASS** | — |
| PATH-04 | traversal, symlink, junction, UNC, long path, race | lexical rejections (traversal, ADS, device names, UNC, `\\?\`, trailing dot); real junction escape rejected; directory-to-junction swap caught by the handle check. **New: long path**: a 300+ character path with Thai segments validates, is created, opens confined, rejects a junction escape hidden deep inside it, and rejects traversal | **PASS** | symlink variant **skipped** (not passed); the junction covers reparse escapes. Hosts with `LongPathsEnabled=0` are not tested (the test skips there) |
| PATH-05 | isolated project roots | ID validation including device names; another project's path is `outside_root` | **PASS** | — |
| PATH-06 | config-root bootstrap and migration | known-folder roots, CWD-independent, create nothing; settings `workspace_root` reaches PathManager; migration and rollback via CFG-02 | **PASS** | the real LocalAppData write is not exercised, by design (MSIX redirection) |
| CFG-01 | precedence and origin | default < user < project < run, with origin recorded per value; deterministic hash | **PASS** | — |
| CFG-02 | malformed file, migration, rollback | 10 malformed files rejected; a failed migration leaves the file byte-identical | **PASS** | migration is tested with an injected v2 schema; no real v2 exists yet |
| CFG-03 | concurrent update | CAS conflict; 4 threads × 5 updates with no lost update; lock timeout; `.bak` | **PASS** | multi-process contention untested |
| CFG-04 | frozen contract | read-only snapshot with a stable hash; only live fields may change mid-run | **PASS** | — |
| CFG-05 | credential redaction, policy-override denial | credential-like keys rejected and never echoed; all 7 security ceilings enforced in every layer | **PASS** | — |
| INT-T01 | source coverage | provenance and hash; add-only; 8 kinds; Thai-safe coverage; 100 % of both seeded sources covered | **PASS** | one small seeded brief |
| INT-T02 | intent, alternatives, **human rubric** | automated part: facts kept apart from hypotheses, no confidence score, alternatives required, rubric pre-check 4/4 | **NOT_RUN (human part)** | owner delegated the review to the AI team (2026-12-01): developer notes plus an independent AI reviewer; 7 label corrections adopted, 4 points kept or declined with reasons (`INT_T02_REVIEW_SHEET.md`, Review record). **AI review is not the human rubric**; the owner chooses (a) accept as owner decision or (b) carry to P03. P11/G11 also carries INT-02 |
| INT-T03 | critical questions, no repeats | Q0/Q1 always asked; tier routing; repeat suppression; re-ask on changed context; grouping | **PASS** | — |
| INT-T04 | seeded conflicts 100 % | 3/3 found, 0 false positives, order-independent; exactly the 3 affected requirements blocked; hard limit cannot be overridden | **PASS on the AI-labelled set (corrected after independent AI review)** | the conflict set is unchanged (both reviewers agree on platform; data.location kept with an ambiguity note); typed facets only (no natural-language contradiction detection) |
| PROJ-01 | scoped project lifecycle | owner-gated edges; HG-02 needs a ready baseline; CAS; cross-project rejection; end-to-end seeded flow to DESIGN | **PASS** | the state model is derived (`P02_STATE_MODEL.md`); promoting it into `specs/v060` needs HG-08 |
| Approved intent (ACCEPTANCE_CRITERIA) | owner approval of the understood intent | the seeded flow shows the mechanism: owner decisions, approvals bound to version, hash and expiry | **NOT_RUN** | requires the owner's answer on the review sheet; an approval by the AI does not count |
| AR4-03 | immutable roots, scoped DI | frozen `Roots`/`Platform`; separate platforms per root set; no cached instance (`test_composition_root`) | **PASS** | — |
| AR4-04 | typed injected views, no config service locator | read-only typed `Section` views; nothing imports `mtac.bootstrap`; managers built only in the composition root | **PASS** | consumers beyond `platform` arrive at P03 |
| AR4-09 | bootstrap order: roots, then config, then paths | `build_platform` order and test (WP03); bootstrap creates nothing | **PASS** | — |
| AR4-16 | credential store and config provenance | per-value origin; credential-like keys rejected; credentials live in the OS keyring (G01 T09) | **PASS for G02 scope** | settings UI/CLI do not exist yet |
| ARCH-R4-01 (G02 part) | import fitness on the actual graph, transitive forbidden imports, no cycles | AST rules; **new**: acyclic graph, no relative imports, transitive closure of the inner layers reaches no Qt, SQLite, provider, engine, platform or shell code; negative controls for every rule | **PASS** | the G03 part (peer-engine coupling, ports and core) is not yet applicable |

**WP-P02-04 composition root** is now DONE: `mtac.bootstrap`, the composition-root fitness test and the behaviour test.

## Recommendation
**The AI does not propose G02 = PASS yet.** The proposed status is **BLOCKED**, waiting on owner input, not on a technical failure. Three items need the owner:
1. **INT-T02 human rubric.**
   - The owner delegated the content review to the AI team. The result and the corrections are in `docs/evidence/P02/INT_T02_REVIEW_SHEET.md` (Review record).
   - The owner chooses: **(a)** accept the AI-team recommendation as the owner decision, recorded as such; or **(b)** carry the human rubric to P03, where human-reviewed acceptance tests are already required. The AI recommends **(b)**: it keeps the RTM's human requirement honest without blocking P02 on a synthetic brief the owner did not write.
2. **Approved intent.**
   - Approve, or correct, the reviewed intent of the synthetic brief.
   - The approval is recorded in the approval register and in a G02 receipt.
3. **PATH-02 bundle resolution** is NOT_RUN until a packaged bundle exists (P12). Choose one:
   - **(a)** carry it forward as a G02 constraint to be closed at G12, as was done for the G01 clean-machine check;
   - **(b)** keep G02 blocked until a packaged-resource smoke exists (a PyInstaller spike from P01 could be reused).
   - The AI recommends **(a)**: PathManager resource resolution is already typed and validated, and only the bundle layout is untested.

If the owner completes items 1–2 with no label changes and chooses (a) for item 3, every mandatory row would be PASS or carry an explicit constraint. G02 could then be decided PASS by the owner.

**Carried forward from G01 (unchanged):**
- supervised synthetic work only;
- no unattended runs;
- no real or confidential code until Data Controls are off and the terms are re-reviewed;
- human-reviewed acceptance tests from P03;
- clean-machine check at G12;
- UI font pinned;
- stop on the first provider 401.

## If G02 passes: what P03 may and may not do
- **May:** start the P03 secure walking skeleton on a new phase branch with synthetic data: core/engine ports, command/query dispatch, minimal trusted journal and authorization, headless CLI, and one bounded brief→candidate→protected-test task.
- **Must:** have acceptance tests human-reviewed (MAC-APP-006 D). Each live Codex batch needs explicit owner approval.
- **May not:** unattended runs, real data, merging to `main`, release or deployment.
