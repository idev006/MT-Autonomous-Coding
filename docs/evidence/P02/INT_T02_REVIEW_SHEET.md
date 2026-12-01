# INT-T02 owner review sheet (synthetic room-booking brief)

Generated from `tests/unit/domain_fixtures.py` (SHA-256 `5ada7b1002560acfb7c53160a784399f39ac1f76d12e9de6815ddc035f070cbe`). The AI wrote these labels; this sheet is for the **owner's human rubric review** (RTM INT-T02). Mark each row Agree / Disagree, with a note where needed.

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
| 5 | i-linux: Must run on Linux servers | CONSTRAINTS | EXPLICIT | s2: "The booking tool must also run on Linux servers." | - | |
| 6 | i-local-data: Data stays on office machines | CONSTRAINTS | EXPLICIT | s1: "ข้อมูลต้องเก็บในเครื่องของสำนักงาน" | - | |
| 7 | i-cloud-backup: Cloud backup sync | EXISTING_SYSTEMS | EXPLICIT | s2: "Booking data may be synced to a cloud backup." | - | |
| 8 | i-auto-merge: Auto-merge after tests | CONSTRAINTS | EXPLICIT | s2: "Releases should be merged automatically after tests pass." | - | |
| 9 | i-goal: Business outcome: fewer double bookings and wasted rooms | BUSINESS_OBJECTIVES | INFERRED | s1: "ผู้จัดการต้องการลดการจองซ้ำซ้อน" | The manager states the pain point; the measurable outcome is inferred. Alternatives: The real goal is visibility of room usage, not conflicts / The goal is fairness between teams. Uncertainty: MEDIUM | |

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
| r-no-double-booking | The system prevents double bookings | i-goal | free | |

## Weak spots the AI itself sees in these labels (please judge them)

- **platform:** "Windows only" (s1) may mean the staff desktops, while "Linux servers" (s2) may mean the back end. If so, this is an ambiguity to ask about (Q2), not a true contradiction.
- **data.location:** "may be synced to a cloud backup" is permissive and is about a backup copy, while s1 says data must be *kept* on office machines. A reviewer may read this as a policy question rather than a value mismatch. `i-cloud-backup` is also filed under EXISTING_SYSTEMS, which may be the wrong dimension.
- **i-goal:** "fewer wasted rooms" goes beyond the quoted text, which mentions only duplicate bookings.

If you disagree with any of these, the fixture and tests change and are re-run; the current PASS of INT-T04 is on the AI's labels only.

## Questions for the reviewer

1. Is any important need, constraint or stakeholder in the two sources **missing** from the items?
2. Is any item labelled EXPLICIT really an interpretation, or vice versa?
3. For `i-goal`, are the alternatives reasonable? Is there a better reading?
4. Are the three conflicts real, and are any missed?

Result: PASS only if the owner agrees with every row, or rows are corrected and re-tested. The owner's answer is recorded in the G02 packet.
