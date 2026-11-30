# Approval register — MAC-APP-001
Owner approval received in this conversation on 2026-11-28: Master Blueprint v0.5.0, MT-AES v1.1, MT-CP v1.0 and RTM as approved design baseline; execute P00 locally, verify before initial GitHub publication; do not bypass P01.

The six original documents are preserved byte-for-byte; historical DRAFT labels describe their pre-approval state. This register supersedes only their approval status, not substantive clauses. No authorization to change requirements, buy API credits, deploy, or claim tests passed. P00 publication is expressly requested subject to its gate. License decision is superseded by MAC-APP-002 below. Data-release authorization is limited to the sanitized Foundation candidate; other data and retention policies are not approved by this decision. Derived documents below are operational elaborations, not new owner-approved scope. Any conflict is blocked under change control.

## MAC-APP-002 — 2026-11-28
Product Owner explicitly approved MIT as the software license, requested ADR-022, a new local candidate, Foundation revalidation and resolution of the publication blocker without bypassing gates. Initial publication authorization remains conditional on exact candidate transfer and public-data review; no paid API, deployment, or P01 bypass authorized.

## MAC-APP-003 / MAC-APP-004 — 2026-11-28
Owner accepted Python 3.13.5 (replaces 3.12 for MTAC runtime); Windows x64 and dependency compatibility gates remain. After the operator proposed GitHub Connector publication with tree/manifest equivalence, owner requested a real write test and then delegated completion without further questions. Interpret that authority narrowly as permitting the P00 transport exception in ADR-025; scope, security, protected verification, MIT and phase sequencing remain unchanged. No authority to purchase credits or deploy. Historical clauses in the preserved source documents and MAC-APP-002 regarding runtime version and P00 transport are superseded only as stated in ADR-024/025.

## MAC-APP-005 — 2026-11-30
The owner confirmed that no 8 GB host is available ("ไม่มีเครื่องอื่น", "no other machine"). After being shown the trade-off, the owner chose to change the target hardware profile to the development host ("เปลี่ยนเป็นเครื่องนี้", "change to this machine"): Windows 11 Home x64 build 26300, Ryzen 5 3500U, 18 GB RAM. This is recorded as ADR-026.
- **Only the "8 GB" target-host clauses are superseded**, and only as stated in ADR-026.
- **Unchanged:** the AES-009 budgets, CPU-only, Windows x64, single worker, the clean-machine packaging checks, and every security, isolation and gate requirement.
- **No 8 GB support claim** may be made without new evidence.
- **No other authority is granted:** no purchase, deployment or gate bypass.
