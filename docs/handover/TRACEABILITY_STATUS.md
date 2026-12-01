# Live traceability status — handover snapshot

Canonical RTM stays byte-identical. Every row below remains NOT_RUN for full acceptance, except the G02 rows (AES-002, AES-003, INT-01–04, MAC-001), which are PASS for their G02 part by owner decision MAC-APP-012 (2026-12-01, candidate ade6977). Rows with later gates stay open for those gates. Related feasibility evidence is PARTIAL only; no formal COM/ADV/benchmark case is closed. Update this companion using candidate-bound evidence. Baseline reproduction: 35/35 Linux tests at R4 commit c1d0fef7f1102005ca432b5a2c0aa16862803c3f; see R4_REPRODUCTION_OUTPUT.txt.

| Requirement | Gate(s) | Full acceptance | Related probe / limitation |
|---|---|---|---|
| AES-001 | P03/G03, P10/G10 | NOT_RUN | No full acceptance evidence |
| AES-002 | P02/G02, P07/G07 | PASS (G02 part; G07 open) | G02 PASS MAC-APP-012, candidate ade6977: PATH-01/03/04/05/06 PASS incl. long path and junction; PATH-02 PARTIAL (bundle NOT_RUN); symlink variant skipped; docs/handover/G02_DECISION_PACKET.md |
| AES-003 | P02/G02 | PASS (G02) | G02 PASS MAC-APP-012, candidate ade6977: CFG-01..05 PASS; multi-process contention untested; docs/handover/G02_DECISION_PACKET.md |
| AES-004 | P03/G03 | NOT_RUN | No full acceptance evidence |
| AES-005 | P03/G03, P07/G07 | NOT_RUN | No full acceptance evidence |
| AES-006 | P06/G06, P11/G11 | NOT_RUN | No full acceptance evidence |
| AES-007 | P01/G01, P12/G12 | NOT_RUN | No full acceptance evidence |
| AES-008 | P03/G03 | NOT_RUN | No full acceptance evidence |
| AES-009 | P08/G08, P11/G11 | NOT_RUN | W1-only measurements: idle pipe server, dispatch, startup (STEP1) and active codex exec tree RSS/CPU (LIVE_L4); not target hardware |
| AES-010 | P01/G01, P03/G03 | NOT_RUN | Mock capability; live Codex 0.147 exec JSONL/schema probes PARTIAL (lab/p01/LIVE_CODEX_EVIDENCE.md); offline normalizer, stop policy and fail-closed launch policy (lab/p01/STEP1_OFFLINE_EVIDENCE.md) |
| AES-011 | P10/G10 | NOT_RUN | Qt 6.12 digit formatter and colorScheme-vs-registry probe (lab/p01/qt_spike.py); no shell |
| AES-012 | P03/G03 | NOT_RUN | No full acceptance evidence |
| AES-013 | P03/G03,P06/G06 | NOT_RUN | Framing + authenticated envelope over Windows pipe (version major check); full schema/negotiation absent |
| AES-014 | P10/G10 | NOT_RUN | Linux push; Qt queued bridge 5000 events GUI-thread probe on Windows |
| AES-015 | P03/G03,P08/G08 | NOT_RUN | Mock lifecycle/cancellation |
| AES-016 | P06/G06,P08/G08 | NOT_RUN | SQLite replay, abrupt-exit and stale-writer probes |
| AES-017 | P01/G01,P07/G07 | NOT_RUN | Windows named pipe DACL/anti-squat/remote-reject and real distinct-identity probes (lab/p01/ISOLATION_IPC_EVIDENCE.md); HMAC session bound to OS PID/SID, replay/expiry/forged-server/rate-limit probes (lab/p01/STEP1_OFFLINE_EVIDENCE.md) |
| AES-018 | P06/G06,P11/G11 | NOT_RUN | Bounded buffer probe; no full flood/benchmark |
| INT-01 | P02/G02 | PASS (G02) | G02 PASS MAC-APP-012, candidate ade6977: INT-T01 PASS on one seeded brief; docs/handover/G02_DECISION_PACKET.md |
| INT-02 | P02/G02, P11/G11 | PASS (G02 part, owner acceptance MAC-APP-009; G11 open) | G02 PASS MAC-APP-012, candidate ade6977: INT-T02 automated part PASS; rubric accepted by owner from AI-team review (MAC-APP-009, not an independent human review); docs/handover/G02_DECISION_PACKET.md |
| INT-03 | P02/G02 | PASS (G02) | G02 PASS MAC-APP-012, candidate ade6977: INT-T03 PASS on seeded set; docs/handover/G02_DECISION_PACKET.md |
| INT-04 | P02/G02 | PASS (G02, seeded set) | G02 PASS MAC-APP-012, candidate ade6977: INT-T04 3/3 seeded conflicts on AI-labelled oracle; docs/handover/G02_DECISION_PACKET.md |
| INT-05 | P04/G04 | NOT_RUN | No full acceptance evidence |
| INT-06 | P05/G05 | NOT_RUN | No full acceptance evidence |
| INT-07 | P05/G05 | NOT_RUN | No full acceptance evidence |
| INT-08 | P05/G05, P07/G07 | NOT_RUN | No full acceptance evidence |
| INT-09 | P06/G06 | NOT_RUN | No full acceptance evidence |
| INT-10 | P04/G04 | NOT_RUN | No full acceptance evidence |
| INT-11 | P04/G04 | NOT_RUN | No full acceptance evidence |
| INT-12 | P13/G13 | NOT_RUN | No full acceptance evidence |
| MAC-001 | P02/G02 | PASS (G02) | G02 PASS MAC-APP-012, candidate ade6977: PROJ-01 PASS (derived state model, HG-08 pending); docs/handover/G02_DECISION_PACKET.md |
| MAC-002 | P03/G03 | NOT_RUN | No full acceptance evidence |
| MAC-003 | P04/G04 | NOT_RUN | No full acceptance evidence |
| MAC-004 | P01/G01 | NOT_RUN | Live synthetic Codex tasks: 3 tasks x 3 trials passed hidden oracle 9/9, read-only 3/3 no change, timeout stop 0 survivors (lab/p01/LIVE_L1_EVIDENCE.md); quota UNKNOWN |
| MAC-005 | P05/G05 | NOT_RUN | No full acceptance evidence |
| MAC-006 | P06/G06 | NOT_RUN | No full acceptance evidence |
| MAC-007 | P03/G03 | NOT_RUN | No full acceptance evidence |
| MAC-008 | P04/G04 | NOT_RUN | No full acceptance evidence |
| MAC-009 | P06/G06 | NOT_RUN | Journal/restart probe, not complete checkpoint |
| MAC-010 | P08/G08 | NOT_RUN | Synthetic abrupt-exit only |
| MAC-011 | P07/G07 | NOT_RUN | No full acceptance evidence |
| MAC-012 | P07/G07 | NOT_RUN | No full acceptance evidence |
| MAC-013 | P07/G07 | NOT_RUN | No full acceptance evidence |
| MAC-014 | P01/G01, P07/G07 | NOT_RUN | No full acceptance evidence |
| MAC-015 | P11/G11 | NOT_RUN | No full acceptance evidence |
| MAC-016 | P03/G03 | NOT_RUN | No full acceptance evidence |
| MAC-017 | P09/G09 | NOT_RUN | No full acceptance evidence |
| MAC-018 | P10/G10 | NOT_RUN | No full acceptance evidence |
| MAC-019 | P10/G10 | NOT_RUN | No full acceptance evidence |
| MAC-020 | P08/G08 | NOT_RUN | No full acceptance evidence |
| MAC-021 | P11/G11 | NOT_RUN | No full acceptance evidence |
| MAC-022 | P13/G13 | NOT_RUN | No full acceptance evidence |
| MAC-023 | P13/G13 | NOT_RUN | No full acceptance evidence |
| MAC-024 | P13/G13 | NOT_RUN | No full acceptance evidence |
| SEC-01 | P01/G01 | NOT_RUN | Sandbox write confinement holds on F:; patch path is Codex policy only; reads unconfined |
| SEC-02 | P01/G01 | NOT_RUN | Linux POSIX group cancellation; Windows Job Object tree kill/breakaway/crash probe 5/5; sandbox-identity command contained (lab/p01/WIN_JOB_SPIKE_EVIDENCE.md, LIVE_CODEX_EVIDENCE.md); live exec stop of a running CodexSandboxOffline command 3/3, 0 survivors (LIVE_L2_EVIDENCE.md L2b) |
| SEC-03 | P01/G01 | NOT_RUN | Offline sandbox identity: external egress denied, loopback reachable |
| SEC-04 | P01/G01 | NOT_RUN | Probe PARTIAL (was FAIL): default ~/.codex still openable by the sandbox; MTAC CODEX_HOME with keyring store and secrets deny closes it on this host (lab/p01/T09_CODEX_HOME_EVIDENCE.md); env allowlist mitigation shown; codex exec passes caller env to sandboxed commands by default (L2 FAIL), two-layer mitigation: allowlisted env (offline) + inherit="core" verified live 1 run (lab/p01/LIVE_L2_EVIDENCE.md) |
| SEC-05 | P04/G04 | NOT_RUN | No full acceptance evidence |
| SEC-06 | P12/G12 | NOT_RUN | No full acceptance evidence |
| SEC-07 | P03/G03 | NOT_RUN | Oracle readable by sandbox unless protected DACL (mitigation probe passed) |
| SEC-08 | P07/G07 | NOT_RUN | No full acceptance evidence |
| SEC-09 | P08/G08 | NOT_RUN | No full acceptance evidence |
| SEC-10 | P01/G01, P08/G08 | NOT_RUN | Offline emergency stop under telemetry flood via control lane (lab/p01/STEP1_OFFLINE_EVIDENCE.md); no live/endurance evidence |
| SEC-11 | P07/G07 | NOT_RUN | No full acceptance evidence |
| SEC-12 | P03/G03 | NOT_RUN | No full acceptance evidence |
| SEC-13 | P04/G04 | NOT_RUN | No full acceptance evidence |
| SEC-14 | P04/G04 | NOT_RUN | Synthetic project partition, not full identity isolation |
| SEC-15 | P04/G04 | NOT_RUN | No full acceptance evidence |
| SEC-16 | P07/G07 | NOT_RUN | No full acceptance evidence |
| SEC-17 | P09/G09 | NOT_RUN | No full acceptance evidence |
| SEC-18 | P08/G08 | NOT_RUN | No full acceptance evidence |
| SEC-19 | P07/G07 | NOT_RUN | No full acceptance evidence |
| SEC-20 | P12/G12 | NOT_RUN | No full acceptance evidence |
