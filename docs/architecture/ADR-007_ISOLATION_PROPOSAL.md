# ADR-007 — OS isolation for the developer engine (PROPOSAL)

**Status: PROPOSED. This is not an accepted ADR.** The register row 007 in `ADR_REGISTER.md` stays unchanged until the owner approves this decision through change control. The proposal is written from P01 Windows evidence (W1 only) by AI self-review.

## Owner direction recorded
On 2026-11-30, after an explanation of options A and B, the owner chose to **defer testing option B** ("เลื่อนไปก่อน", "defer for now"). Option B means running Codex under a separate low-privilege Windows account. The runbook stays ready in `lab/p01/adr007b/`. No account has been created.

## Context (evidence)
| Control | Observed | Source |
|---|---|---|
| Writes outside workspace (commands) | denied by the OS (write-restricted token) | ISOLATION_IPC, STEP2 |
| Writes outside workspace (apply_patch) | denied only by **Codex policy**; edits are written by the **operator** identity | ISOLATION_IPC, L1, L2 |
| Reads outside workspace | **not confined** unless MTAC sets a protected DACL | STEP2 |
| Host toolchains | sandbox ran MSYS2 Python from F: (Authenticated Users read/execute) | L4 |
| Network | external egress denied (offline identity); **loopback reachable** | STEP2 |
| Credentials | default `~/.codex` readable; MTAC keyring CODEX_HOME + `secrets\` deny + no CredRead | T09, STEP2 |
| Environment | `exec` inherits the caller env by default; MTAC allowlist + `inherit="core"` fixes it | L2, L2b |
| Process stop | sandboxed command killed, 0 survivors | L2b |
| Operator-side helpers | command-safety PowerShell parser runs as the operator (parse only) | L2b |

## Proposed decision
1. **Option A, now and for synthetic work only.** For P02–P03, which use synthetic data only, use the Codex elevated sandbox **plus the MTAC layers**:
   - the fail-closed launch policy;
   - an MTAC CODEX_HOME with keyring storage and a Deny on `secrets\`;
   - an allowlisted environment and `inherit="core"`;
   - protected DACLs on oracles and secrets;
   - a JobTree supervisor;
   - independent oracles.

   This is the E1 level, restricted to supervised, synthetic runs.
2. **Mandatory condition: no unattended or night-shift run, and no real or untrusted project data, until option B (or E2) passes.**
   - Option B is Codex as a separate standard user.
   - E2 is a VM or dedicated runner.
   - Both must pass on the canaries in `lab/p01/adr007b/README.md`:
     - edits owned by the agent;
     - the parser runs as the agent;
     - the operator-profile escape is denied by the OS;
     - the operator's credentials are unreadable.
3. **Still owed under option A:**
   - a toolchain policy: one approved read-only toolchain, with host toolchains unsupported;
   - authenticated local services only, because loopback is reachable;
   - a candidate-artefact policy (e.g. `__pycache__`).

## Alternatives
- **Option B now.** Stronger, OS-enforced. Deferred by the owner; the setup is ready.
- **E2 (VM or dedicated runner).** Strongest. Windows Home lacks Hyper-V, so it needs other hardware.
- **Rely on Codex policy alone.** Rejected: the edit boundary would not be OS-enforced.

## Consequences
- P02–P03 can proceed under supervision once G01 passes on its other rows.
- P08 (night shift) is blocked on option B or E2 evidence.
- To approve: owner decision recorded in APPROVAL_REGISTER, then the register row 007 is updated.
