# INT-T02 owner review sheet (synthetic room-booking brief)

Generated from `tests/unit/domain_fixtures.py` (SHA-256 `e9bddec79e5c09e5b86820b644a1553fc94b2b4e33442b341043b76b68c856ab`). The AI wrote these labels; this sheet is for the **owner's human rubric review** (RTM INT-T02). Mark each row Agree / Disagree, with a note where needed.

## Sources

- **s1** (CONVERSATION, Owner conversation (Thai)): ระบบจองห้องประชุมสำหรับสำนักงาน 40 คน ต้องใช้งานบน Windows เท่านั้น ข้อมูลต้องเก็บในเครื่องของสำนักงาน ผู้จัดการต้องการลดการจองซ้ำซ้อน
- **s2** (DOCUMENT, IT note (English)): The booking tool must also run on Linux servers. Booking data may be synced to a cloud backup. Releases should be merged automatically after tests pass. About 40 staff will use it.

## Intent items

| # | Item | Dimension | Kind | Evidence (quoted from source) | Rationale / alternatives / uncertainty | Owner: agree? |
|---|---|---|---|---|---|---|
| 1 | i-purpose: Meeting-room booking system | EXPLICIT_NEEDS | EXPLICIT | s1: "ระบบจองห้องประชุมสำหรับสำนักงาน" | - | |
| 2 | i-users-th: Office of 40 people | STAKEHOLDERS | EXPLICIT | s1: "40 คน" | - | |
| 3 | i-users-en: About 40 staff | STAKEHOLDERS | EXPLICIT | s2: "About 40 staff will use it." | - | |
| 4 | i-windows: Windows only | CONSTRAINTS | EXPLICIT | s1: "ต้องใช้งานบน Windows เท่านั้น" | - | |
| 5 | i-linux: Must also run on Linux servers | CONSTRAINTS | EXPLICIT | s2: "The booking tool must also run on Linux servers." | - | |
| 6 | i-local-data: Data must be stored on office-owned machines | CONSTRAINTS | EXPLICIT | s1: "ข้อมูลต้องเก็บในเครื่องของสำนักงาน" | - | |
| 7 | i-cloud-backup: Booking data may optionally be synced to a cloud backup | CONSTRAINTS | EXPLICIT | s2: "Booking data may be synced to a cloud backup." | - | |
| 8 | i-auto-merge: Releases should auto-merge after tests pass (preference) | CONSTRAINTS | EXPLICIT | s2: "Releases should be merged automatically after tests pass." | - | |
| 9 | i-manager: The office manager | STAKEHOLDERS | EXPLICIT | s1: "ผู้จัดการ" | - | |
| 10 | i-no-double-booking: The manager wants fewer duplicate or overlapping bookings | EXPLICIT_NEEDS | EXPLICIT | s1: "ผู้จัดการต้องการลดการจองซ้ำซ้อน" | - | |
| 11 | i-goal: Business outcome: fewer overlapping bookings and the friction they cause | BUSINESS_OBJECTIVES | INFERRED | s1: "ผู้จัดการต้องการลดการจองซ้ำซ้อน" | The need is stated; why the manager wants it is inferred. Alternatives: The goal is better visibility of room usage / The goal is fairness between teams / The goal is less admin time spent resolving clashes. Uncertainty: MEDIUM | |

## Seeded conflicts (expected)

| Key | Kind | Items | Owner: agree? |
|---|---|---|---|
| platform | VALUE_MISMATCH | i-linux, i-windows | |
| data.location | VALUE_MISMATCH | i-cloud-backup, i-local-data | |
| security.auto_merge | HARD_LIMIT | i-auto-merge | |

Not a conflict (the same value stated twice): users.count.

## Requirements and expected blocking

| Requirement | Statement | From items | Expected | Owner: agree? |
|---|---|---|---|---|
| r-booking | Staff can book a meeting room | i-purpose, i-users-th, i-users-en | free | |
| r-platform | Runs on the agreed platform | i-windows, i-linux | BLOCKED by conflict | |
| r-data | Booking data location follows the agreed policy | i-local-data, i-cloud-backup | BLOCKED by conflict | |
| r-release | Release flow after tests | i-auto-merge | BLOCKED by conflict | |
| r-no-double-booking | The system prevents double bookings | i-no-double-booking, i-goal | free | |

## Review record (2026-12-01)

The owner asked the AI team to review and recommend ("คุณและทีมงานตรวจสอบ และ เสนอแนะมา"). Two AI reviews were done: the developer's own notes, and an **independent AI reviewer**. The independent reviewer saw only the source texts and the labels, not the developer's notes. **Neither is a human review.**

### Adopted (the fixture above already reflects these; tests and the mutation check were re-run)
| Point | Raised by | Change |
|---|---|---|
| "wasted rooms" is not in the source | both | `i-goal` now reads "fewer overlapping bookings and the friction they cause"; added the alternative "less admin time spent resolving clashes"; removed "not conflicts" from the visibility alternative |
| the duplicate-booking need is stated, not inferred | independent | new EXPLICIT item `i-no-double-booking`; `r-no-double-booking` now traces to it and to `i-goal` |
| the manager is a stakeholder | independent | new EXPLICIT item `i-manager` |
| cloud backup is in the wrong dimension; "may" was read as a fact | both | `i-cloud-backup` moved to CONSTRAINTS; the statement now says "may optionally" |
| "ต้องเก็บ" overstated | independent | `i-local-data` now reads "must be stored on office-owned machines" |
| "should" is a preference | independent | `i-auto-merge` marked as a preference |
| "also" matters | independent | `i-linux` now reads "must also run on Linux servers" |

### Kept, with reasons
| Point | Decision | Reason |
|---|---|---|
| platform conflict | **kept** as VALUE_MISMATCH; `r-platform` blocked | both reviewers agree that "เท่านั้น" (only) against "also … Linux" is a real mismatch. The Windows-client / Linux-server reading goes into the owner's decision options; it is not decided by the AI |
| data.location | **kept** as a conflict; `r-data` blocked | the independent reviewer calls the scope ambiguous ("stored locally" may not mean "only locally"). The domain has no separate "ambiguous" kind; the owner's resolution question carries that choice |
| auto-merge: unblock `r-release` automatically | **declined** | the hard limit already cannot be overridden (`resolve` forces the policy to win). Rewriting an owner-facing requirement without an owner action would let the core change scope silently. The owner's resolution is a one-step acknowledgement |
| merge the two "40 users" items | **declined** | keeping both is the seeded non-conflict control (the same value stated twice). The headcount-versus-users nuance is noted |
| owner (s1) versus IT (s2) authority; hosting of the Linux servers affects data.location; unknowns (number of rooms, sign-in, booking approval, what counts as a duplicate) | **recorded as interview questions**, not intent items | these belong to INT-T03 question planning on a real brief; no oracle change |

### Status
- **Automated INT-T02 / INT-T04:** PASS on the corrected labels (product suite 91 run / 90 pass / 1 skip; mutation 12/12, `docs/evidence/P02/G02_MUTATION_OUTPUT.txt`).
- **Owner decision (MAC-APP-009, 2026-12-01):** the owner chose "Accept AI review now". INT-T02 is satisfied by owner acceptance of this AI-team recommendation, without the owner's own content review. The corrected intent model is approved for this synthetic brief only.
- **Before the decision**, the owner had these options:
  - **(a)** accept this AI-team recommendation as the owner decision, recorded as "owner accepted the AI recommendation without own content review";
  - **(b)** carry the human rubric review forward to P03, where human-reviewed acceptance tests are already required (MAC-APP-006 D).

## Questions for the reviewer

1. Is any important need, constraint or stakeholder in the two sources **missing** from the items?
2. Is any item labelled EXPLICIT really an interpretation, or vice versa?
3. For `i-goal`, are the alternatives reasonable? Is there a better reading?
4. Are the three conflicts real, and are any missed?

Result: PASS only if the owner agrees with every row, or rows are corrected and re-tested. The owner's answer is recorded in the G02 packet.
