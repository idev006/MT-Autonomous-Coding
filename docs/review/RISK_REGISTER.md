# DOC-022 — Risk and issue register
Open design findings: source blueprint §11 plus companion independent review AR5-01–20. All implementation mitigation verification NOT RUN. Retain older findings as referenced in master; overlaps are not independent counts. Current blockers:

| ID | Issue | Exit evidence |
|---|---|---|
| P00-B01 | Direct Git DNS blocked; connector transport available | CLOSED for P00: verified remote tree/ref, issue #1; raw Git DNS still unavailable |
| P00-B02 | CLOSED — MIT approved | MAC-APP-002, ADR-022, root LICENSE |
| P01-B01 | Python 3.13.5 available on Linux; Windows absent | actual Windows target/dependency evidence |
| P01-B02 | Codex live capability/auth/quota unverified | authorized real POC |
| P01-B03 | OS isolation and credential separation unverified | hostile fixture cannot escape |
| P01-B04 | IPC identity/cancellation unverified | Linux partial socket/process probes passed; distinct identity, Windows IPC and process-tree stop still required |
| P01-B05 | packaging/Qt/resource feasibility unverified | clean Windows spike measurements |

No critical/high release blockers may remain at G12. Review by AI is design-level, not external human certification.

P01 status 2026-11-28: 35 offline tests passed; G01 BLOCKED. No full COM or ADV acceptance. See root handover and issue #2.

Final documentation handoff: 35/35 Linux R4 tests reproduced (6.798s); G01 blockers unchanged. Retention remains unapproved; do not delete data automatically. Remote lab checkpoint not verified at handoff.
