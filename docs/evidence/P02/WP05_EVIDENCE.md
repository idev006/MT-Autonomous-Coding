# P02 evidence — WP-P02-05: project and discovery domain (MAC-001, INT-01–04)

- **Branch:** `phase/P02-discovery`.
- **Reviewer:** AI self-review (Claude Code). There was no independent human review.
- **Data:** synthetic only. The seeded brief is in `tests/unit/domain_fixtures.py`: a Thai conversation plus an English IT note.
- **Oracle provenance:** the seeded labels (expected conflicts, blocked requirements, rubric) were written by the AI developer **before** the tests ran. They are a predeclared oracle, **not** a human-reviewed rubric.

## What was built (`src/mtac/domain/`, pure)
- **Purity:** standard library plus `mtac.domain` only. No clock, filesystem, environment, database, Qt or provider. Enforced by `tests/architecture/test_domain_purity.py`, which includes a negative control.
- **`common`:**
  - the one logical-ID pattern (PathManager now reuses it: SSOT);
  - `DomainError` reason codes that never echo values;
  - canonical SHA-256;
  - `Actor` (OWNER / AGENT / SYSTEM) and the owner check;
  - revision and project-scope checks.
- **`project`:** MAC-001 lifecycle and registry. Edges are owner-gated (HG-02/03/05/07/08); HG-02 needs a ready baseline; revision CAS. Every change returns a typed `ProjectStateChanged` event.
- **`brief`:**
  - INT-01: immutable sources (8 kinds) with provenance, an aware timestamp and a content hash; images need a binary hash;
  - add-only, so an original is never overwritten;
  - validated spans;
  - character-level coverage that works for Thai.
- **`intent`:**
  - INT-02: DIM-01..12;
  - EXPLICIT items need a span;
  - INFERRED items need an evidence span, rationale, at least one alternative and an uncertainty category;
  - ASSUMED items need a delegation ref;
  - no confidence or score field exists;
  - typed facets for the conflict detector;
  - an automated rubric pre-check.
- **`requirement`:**
  - the §5 states;
  - an owner-only decision set; SYSTEM or OWNER (never an AGENT) marks CONFLICTED;
  - approval bound to version, content hash and expiry, existing only while APPROVED;
  - `revise` creates a new version and revokes approval.
- **`interview`:**
  - INT-03: Q0/Q1 are always asked, whatever the limit;
  - Q2 needs options; Q3 uses an authorized default; Q4 goes to research;
  - no repeat in the same context, but a changed context may ask again;
  - same-decision grouping;
  - only affected requirements are blocked;
  - HG-02 `baseline_readiness`.
- **`conflict`:** INT-04 deterministic detection over typed facets plus policy hard limits (VALUE_MISMATCH / HARD_LIMIT); only affected requirements are blocked; owner resolution; a hard limit can never be overridden.
- **State model:** the project and requirement lifecycles are marked `unresolved` in `specs/v060`. Derived edges are documented in `docs/discovery/P02_STATE_MODEL.md`, which is **not** an SSOT change. Promoting them into the spec needs owner approval at HG-08.

| RTM case | Tests | Result |
|---|---|---|
| PROJ-01 scoped lifecycle | `test_domain_project.py`: registry with many projects, duplicate and non-new rejected; every declared edge works only with the owner and the correct gate; all undeclared pairs rejected; baseline, cross-project, stale revision and missing approval guards; registry CAS; an end-to-end seeded flow (conflicts → owner decisions → approvals → HG-02 → DESIGN) | PASS |
| INT-T01 source coverage | provenance and hash, immutability, no overwrite, all 8 kinds, naive time rejected, span validation, uncovered Thai/English segments reported, fixture intent covers 100 % of both sources | PASS |
| INT-T02 intent, alternatives, rubric | facts kept apart from hypotheses; no confidence field; kind rules; scope and citation checks; the rubric pre-check matches all 4 expectations and detects a fact/hypothesis misclassification | **PARTIAL**: automated part PASS; the **human rubric review** in the RTM is NOT RUN, and P11/G11 also carries INT-02 |
| INT-T03 critical questions, no repeats | mandatory questions survive `max_optional=0`; tier routing; repeat suppression and re-asking on a changed context; grouping; Q2 options; agent answers rejected; baseline readiness | PASS |
| INT-T04 seeded conflicts | 3/3 seeded conflicts found (2 VALUE_MISMATCH, 1 HARD_LIMIT against the auto-merge ceiling), 0 false positives (the same value stated twice is not a conflict); order-independent over 5 shuffles; exactly the 3 affected requirements blocked and the 2 independent ones free; resolution authority; hard limit not overridable; policy inconsistency rejected | PASS on the seeded set (100 %) |

## Commands and results
- Product suite: `.env\Scripts\python.exe -m unittest discover -s tests -t . -v` gives **77 run / 76 pass / 1 skip / 0 fail**. The skip is the PATH-04 symlink variant.
- FULL: `lab/p01/tools/run_suite.py`, overall exit 0. Output with SHA-256 values: `docs/evidence/P02/WP05_FULL_OUTPUT.txt`.
  - lab: 102 run, OK, 18 skipped;
  - product: 77, OK, 1 skipped;
  - specs: 9 + 6 + 5 + 4 OK;
  - the known gap FAILs as expected.
- **Mutation check:** `python tests/mutation_check_domain.py <repo> <new scratch dir>` gives **12/12 mutations killed** (`docs/evidence/P02/WP05_MUTATION_OUTPUT.txt`). The first run had 11/12: an approval surviving a state change was not caught. A test was added and the mutation was then killed.

## Limitations
- Conflict detection works on **typed facets**. Extracting facets and intent from natural language is a later, provider-assisted step, and its output is itself a hypothesis. Natural-language contradiction detection is therefore not claimed.
- The seeded corpus is a single small brief. G02 "seeded conflicts 100 %" holds for this set only.
- The rubric is AI-labelled. Human-reviewed acceptance tests are required from P03 (MAC-APP-006).
- In-memory only: there is no persistence, events are not yet durable, and decision refs are format-checked, not looked up in the approval register.
- There is no application or CLI facade yet. The domain is exercised by tests only.
