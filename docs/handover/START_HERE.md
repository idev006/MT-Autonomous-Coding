# Coding Agent handoff — final documentation edition

Date: 2026-11-28. Scope: transfer documentation and experimental code, not a release. Start at root PROJECT_HANDOVER.md and AGENTS.md. Owner delegates ordinary engineering decisions; retain security and approval gates. No need to ask again about MIT, Python 3.13.5 or local-first development.

## Read order and authority
1. `docs/ssot/APPROVAL_REGISTER.md`, `docs/ssot/MASTER_BLUEPRINT.md`, `docs/ssot/ENGINEERING_CONSTITUTION.md`.
2. `docs/ssot/REQUIREMENT_TRACEABILITY_MATRIX.md`, `docs/ssot/ACCEPTANCE_CRITERIA.md`, `docs/architecture/MT_COMMUNICATION_PROTOCOL.md`, ADR-022/024/025 and ADR register.
3. `docs/handover/IMPLEMENTATION_GUIDE.md`, `P01_TARGET_RUNBOOK.md`, `EXECUTION_BACKLOG.md`, `EVIDENCE_PROTOCOL.md`, `TRACEABILITY_STATUS.md` in this directory.
4. Foundation index, relevant derived specifications, threat model, test plans, risk register, lab code and historical evidence.

Approved originals are immutable historical artifacts. Approval register and accepted ADRs supersede historical draft labels, Python 3.12 and pending MIT decision only within their explicit scope. This handoff is an implementation aid, not a new approved architecture. If a derived instruction conflicts with approved SSOT, follow approved SSOT and record the conflict; do not silently reinterpret acceptance. Retention remains unapproved. G01 blocked, P02+ production implementation not authorized yet.

## Import safely (Windows PowerShell)
Download bundle to a new directory, not into an existing checkout. Commands assume Git and Python installed:

```powershell
git clone .\MTAC_Final_Handover.bundle MT-Autonomous-Coding-handoff
Set-Location MT-Autonomous-Coding-handoff
git checkout lab/p01-feasibility
git status --short
git log -1 --format=%H
git bundle verify ..\MTAC_Final_Handover.bundle
git remote rename origin handoff-bundle
git remote add origin https://github.com/idev006/MT-Autonomous-Coding.git
git fetch origin --prune
git ls-tree -r HEAD
python --version
python -m unittest discover -s lab/p01 -v
```

Check hashes against the separate delivery receipt. P00 local history and GitHub history are different (ADR-025); use GitHub's verified main as parent of a new lab checkpoint branch, transfer reviewed content by tree/diff, validate, commit locally, push non-force, and verify remote SHA. Do not blindly merge unrelated histories or overwrite an existing remote branch. Keep bundle as provenance. If remote advanced, inspect changes before reconciliation. No secret files or customer data in this public repo. P00 SHA256SUMS belongs only to the immutable P00 tree; use final delivery manifest for this package.

## First deliverable
Complete the P01 Windows/live feasibility report using actual commands, exit codes, logs and candidate-bound evidence. Until all mandatory G01 evidence is verified, continue only isolated spikes; report unavailable dependencies as BLOCKED and do not turn mocks or skips into PASS. Proceed with P02 after G01; maintain project handover, risk, backlog, RTM evidence and phase receipts. P12 is v1.0 release gate; P13 is future L5 scope, not implied v1.0 completion.
