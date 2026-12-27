# Review record: DESIGN_BRIEF_SHELL_CORE_ENGINES_TH.md (Fable 5.2, 2026-12-28)

- **Reviewer:** read-only. **Verdict:** "not ready to send to the owner"; 9 MAJOR, 10 MINOR and 4 NIT findings.
- **Verification:** the lead agent re-checked the findings that drove revision 2:
  - WBS P06 and P10 scope, and MAC-APP-028 (finding 1);
  - envelope 1.1 against `SUPPORTED_VERSIONS = ('1.0',)` (finding 3);
  - A-2 and S-2 in the approval register (finding 4);
  - the ceilings in `platform/config.py` (finding 6);
  - `store_locked` (finding 7);
  - `FORBIDDEN_PARTS` contains `tests` (finding 9).
- **Disposition:** revision 2 adds a superseding banner, and team decisions TD-001 and TD-002 settle scope.

| # | Sev | Finding | Disposition |
|---|---|---|---|
| 1 | MAJOR | PRs 2–4 are not P06 scope | TD-002: each item stays in its approved phase |
| 2 | MAJOR | no PR builds the scheduler, DAG or replay | `P06_PLAN.md` WP-01..06 |
| 3 | MAJOR | specs are MT-CP 1.1 draft, 4 topics only | the banner states it; schema publication goes to P10 |
| 4 | MAJOR | Claude engines ignore A-2, S-2, A-4, A-8 and R-2 | the banner states it; an owner decision is needed; P06 uses no Claude |
| 5 | MAJOR | `config.*` under-specified | deferred with the Settings Center (P10/P07); to be specified then |
| 6 | MAJOR | ceiling list wrong; provider pin not config | corrected in the banner |
| 7 | MAJOR | in-process mode against the store lock | stated in the banner; P10 design item |
| 8 | MAJOR | `run.attempt` approval mechanism | P06 plan: the scheduler runs offline with fakes only; live batches keep owner approval |
| 9 | MAJOR | `test-install` unworkable | the banner states it; P12, mapped to PKG-02 (partial) and PKG-04 |
| 10–23 | MINOR/NIT | engine list, ARCH IDs, the constitution citation, install overclaims, a stale zip, UI gaps, test tiers, the admission arrow, the worker safety note, nits | covered by the banner, TD-001..004 and the P06 plan; the remaining P10/P12 design items are carried to those plans |
