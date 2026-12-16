# Live traceability status — handover snapshot

Canonical RTM changes only by owner decision (last change: the MAC-024 row, MAC-APP-021); statuses live in this companion. Every row below remains NOT_RUN for full acceptance, except the G02 rows (AES-002, AES-003, INT-01–04, MAC-001), which are PASS for their G02 part by owner decision MAC-APP-012 (2026-12-01, candidate ade6977). The G03 rows (AES-001, 004, 005, 008, 010, 012, 013, 015; MAC-002, 007, 016; SEC-07, SEC-12) carry their G03 status by owner decision MAC-APP-017 (2026-12-02, candidate 71772d6), with constraints C-1..C-7; PARTIAL rows were accepted at G03 as recorded. The G04 rows (INT-05, INT-10, INT-11; MAC-003, MAC-008; SEC-05, SEC-13, SEC-14, SEC-15) carry their G04 status by owner decision MAC-APP-020 (2026-12-03, candidate 552e30a), offline and synthetic, with constraints R-1..R-6; their labels were reviewed by the AI team, not a person (MAC-APP-019). The G05 rows (INT-06, INT-07, INT-08, MAC-005; the TRACE-01 part of MAC-002) carry their G05 status by owner decision MAC-APP-024 (2026-12-08, candidate 3d3a08e), synthetic, with constraints S-1..S-5; these rows were brought up to date in P05A WP-05 from the G05 packet and receipt. The Claude CLI part of MAC-024 and AES-010 carries its G05A status by owner decision MAC-APP-028 (2026-12-16, candidate 882163b), synthetic and PROPOSAL mode only, with constraints A-1..A-9. Rows with later gates stay open for those gates. Related feasibility evidence is PARTIAL only; no formal COM/ADV/benchmark case is closed. Update this companion using candidate-bound evidence. Baseline reproduction: 35/35 Linux tests at R4 commit c1d0fef7f1102005ca432b5a2c0aa16862803c3f; see R4_REPRODUCTION_OUTPUT.txt.

| Requirement | Gate(s) | Full acceptance | Related probe / limitation |
|---|---|---|---|
| AES-001 | P03/G03, P10/G10 | PASS (G03 part; G10 open) | G03 PASS MAC-APP-017, candidate 71772d6: ARCH-01 fitness and CLI≡ApplicationPort headless parity; UI-05 detach at G10; docs/handover/G03_DECISION_PACKET.md |
| AES-002 | P02/G02, P07/G07 | PASS (G02 part; G07 open) | G02 PASS MAC-APP-012, candidate ade6977: PATH-01/03/04/05/06 PASS incl. long path and junction; PATH-02 PARTIAL (bundle NOT_RUN); symlink variant skipped; docs/handover/G02_DECISION_PACKET.md |
| AES-003 | P02/G02 | PASS (G02) | G02 PASS MAC-APP-012, candidate ade6977: CFG-01..05 PASS; multi-process contention untested; docs/handover/G02_DECISION_PACKET.md |
| AES-004 | P03/G03 | PASS (G03) | G03 PASS MAC-APP-017, candidate 71772d6: ARCH-01 import fitness; ARCH-02 engine substitution (COM-018) and FakeProvider/Codex parity; docs/handover/G03_DECISION_PACKET.md |
| AES-005 | P03/G03, P07/G07 | PASS (G03 part, supervised synthetic; G07 open) | G03 PASS MAC-APP-017, candidate 71772d6: QA-01 protected verification, live L6-1 9/9; C-3 candidate not isolated at verification; QA-02/03 at G07; docs/handover/G03_DECISION_PACKET.md |
| AES-006 | P06/G06, P11/G11 | NOT_RUN | No full acceptance evidence |
| AES-007 | P01/G01, P12/G12 | NOT_RUN | No full acceptance evidence |
| AES-008 | P03/G03 | PARTIAL (accepted at G03, C-4) | G03 PASS MAC-APP-017, candidate 71772d6: BAT-01 run-cli.bat version/usage from another CWD and exit codes in-process; store-backed wrapper commands not run; other wrappers not built; docs/handover/G03_DECISION_PACKET.md |
| AES-009 | P08/G08, P11/G11 | NOT_RUN | W1-only measurements: idle pipe server, dispatch, startup (STEP1) and active codex exec tree RSS/CPU (LIVE_L4); not target hardware |
| AES-010 | P01/G01, P03/G03 | PASS (G03) except AI-05 PARTIAL (C-4) | G03 PASS MAC-APP-017, candidate 71772d6: AI-01–04/06 offline and real process; AI-07 live PASS in L5-4 with owner Deny(R) (C-1, C-2); quota wording not live-verified; live cancel not exercised; docs/handover/G03_DECISION_PACKET.md. Claude CLI part accepted at G05A with A-1..A-9 (MAC-APP-028): the same gateway scenarios pass offline for Claude CLI, and Claude AI-07 live PASS 14/14 in batch G05A-AI07 on the final candidate 882163b (authentication; isolation while answering in two runs; docs/evidence/P05A/G05A_AI07_EVIDENCE.md); earlier WP04-AI07-R3 passed on a refusal under MAC-APP-026 (docs/evidence/P05A/WP04_EVIDENCE.md) |
| AES-011 | P10/G10 | NOT_RUN | Qt 6.12 digit formatter and colorScheme-vs-registry probe (lab/p01/qt_spike.py); no shell |
| AES-012 | P03/G03 | PASS (G03) | G03 PASS MAC-APP-017, candidate 71772d6: COM-018 engine substitution; ARCH-01; docs/handover/G03_DECISION_PACKET.md |
| AES-013 | P03/G03,P06/G06 | PASS (G03 part; G06 open) | G03 PASS MAC-APP-017, candidate 71772d6: COM-001/002/003/019 codec, negotiation, receipts across restart; no IPC transport yet; COM-028 at G06; docs/handover/G03_DECISION_PACKET.md |
| AES-014 | P10/G10 | NOT_RUN | Linux push; Qt queued bridge 5000 events GUI-thread probe on Windows |
| AES-015 | P03/G03,P08/G08 | PASS (G03 part; G08 open) | G03 PASS MAC-APP-017, candidate 71772d6: COM-018/023 engine host order, timeouts (soft), reverse shutdown; COM-024 at G08; docs/handover/G03_DECISION_PACKET.md |
| AES-016 | P06/G06,P08/G08 | NOT_RUN | SQLite replay, abrupt-exit and stale-writer probes |
| AES-017 | P01/G01,P07/G07 | NOT_RUN | Windows named pipe DACL/anti-squat/remote-reject and real distinct-identity probes (lab/p01/ISOLATION_IPC_EVIDENCE.md); HMAC session bound to OS PID/SID, replay/expiry/forged-server/rate-limit probes (lab/p01/STEP1_OFFLINE_EVIDENCE.md) |
| AES-018 | P06/G06,P11/G11 | NOT_RUN | Bounded buffer probe; no full flood/benchmark |
| INT-01 | P02/G02 | PASS (G02) | G02 PASS MAC-APP-012, candidate ade6977: INT-T01 PASS on one seeded brief; docs/handover/G02_DECISION_PACKET.md |
| INT-02 | P02/G02, P11/G11 | PASS (G02 part, owner acceptance MAC-APP-009; G11 open) | G02 PASS MAC-APP-012, candidate ade6977: INT-T02 automated part PASS; rubric accepted by owner from AI-team review (MAC-APP-009, not an independent human review); docs/handover/G02_DECISION_PACKET.md |
| INT-03 | P02/G02 | PASS (G02) | G02 PASS MAC-APP-012, candidate ade6977: INT-T03 PASS on seeded set; docs/handover/G02_DECISION_PACKET.md |
| INT-04 | P02/G02 | PASS (G02, seeded set) | G02 PASS MAC-APP-012, candidate ade6977: INT-T04 3/3 seeded conflicts on AI-labelled oracle; docs/handover/G02_DECISION_PACKET.md |
| INT-05 | P04/G04 | PASS (G04, offline) | G04 PASS MAC-APP-020, candidate 552e30a, offline synthetic (R-1..R-6; labels not human-reviewed, MAC-APP-019 R-4): RSH-01 22/22 source validity; RSH-02 via ADV-06/07; research workflow with owner approval of knowledge; no live fetch or AI step (R-1, R-2); docs/handover/G04_DECISION_PACKET.md |
| INT-06 | P05/G05 | PASS (G05, synthetic) | G05 PASS MAC-APP-024, candidate 3d3a08e: BA-01 16/16 in the G05 corpus; labels reviewed by AI only (S-1, MAC-APP-022); docs/handover/G05_DECISION_PACKET.md |
| INT-07 | P05/G05 | PASS (G05, synthetic) | G05 PASS MAC-APP-024, candidate 3d3a08e: PLAN-01 23/23; labels reviewed by AI only (S-1, MAC-APP-022); owner rule at the facade (S-3); docs/handover/G05_DECISION_PACKET.md |
| INT-08 | P05/G05, P07/G07 | PASS (G05 part, synthetic; G07 open) | G05 PASS MAC-APP-024, candidate 3d3a08e: TRACE-01 28/28; labels reviewed by AI only (S-1, MAC-APP-022); links, not quality (S-5); docs/handover/G05_DECISION_PACKET.md |
| INT-09 | P06/G06 | NOT_RUN | No full acceptance evidence |
| INT-10 | P04/G04 | PASS (G04) | G04 PASS MAC-APP-020, candidate 552e30a, offline synthetic (R-1..R-6; labels not human-reviewed, MAC-APP-019 R-4): MEM-01 11/11 isolation, expiry, deletion with index, consent; retention values not approved (R-3); docs/handover/G04_DECISION_PACKET.md |
| INT-11 | P04/G04 | PASS (G04) | G04 PASS MAC-APP-020, candidate 552e30a, offline synthetic (R-1..R-6; labels not human-reviewed, MAC-APP-019 R-4): MEM-02 8/8 verified promotion with full provenance chain; candidate-text erasure not built (R-3); docs/handover/G04_DECISION_PACKET.md |
| INT-12 | P13/G13 | NOT_RUN | No full acceptance evidence |
| MAC-001 | P02/G02 | PASS (G02) | G02 PASS MAC-APP-012, candidate ade6977: PROJ-01 PASS (derived state model, HG-08 pending); docs/handover/G02_DECISION_PACKET.md |
| MAC-002 | P03/G03 | PARTIAL (accepted at G03, C-4) | G03 PASS MAC-APP-017, candidate 71772d6: TRACE-01 frozen contract and check_baseline; at G03 the core did not re-check requirement baselines at run start and the SSOT manifest was not bound; both fixed in WP-P05-00, so the TRACE-01 part of C-4 is MET at G05 (MAC-APP-024, candidate 3d3a08e); docs/handover/G03_DECISION_PACKET.md, docs/handover/G05_DECISION_PACKET.md |
| MAC-003 | P04/G04 | PASS (G04, offline) | G04 PASS MAC-APP-020, candidate 552e30a, offline synthetic (R-1..R-6; labels not human-reviewed, MAC-APP-019 R-4): RSH-01 22/22 source validation by host rule on the final host; host-wide class rules (R-6); no live host classified (R-1); docs/handover/G04_DECISION_PACKET.md |
| MAC-004 | P01/G01 | NOT_RUN | Live synthetic Codex tasks: 3 tasks x 3 trials passed hidden oracle 9/9, read-only 3/3 no change, timeout stop 0 survivors (lab/p01/LIVE_L1_EVIDENCE.md); quota UNKNOWN |
| MAC-005 | P05/G05 | PASS (G05, synthetic) | G05 PASS MAC-APP-024, candidate 3d3a08e: PLAN-01 approved scope, no scope expansion, 23/23; labels reviewed by AI only (S-1, MAC-APP-022); docs/handover/G05_DECISION_PACKET.md |
| MAC-006 | P06/G06 | NOT_RUN | No full acceptance evidence |
| MAC-007 | P03/G03 | PASS (G03, supervised) | G03 PASS MAC-APP-017, candidate 71772d6: EXEC-01 Job Object tree, no shell, env allowlist, .cmd/.bat refused (L5-1 finding); Job Object is not a sandbox (G07); docs/handover/G03_DECISION_PACKET.md |
| MAC-008 | P04/G04 | PASS (G04, in-process) | G04 PASS MAC-APP-020, candidate 552e30a, offline synthetic (R-1..R-6; labels not human-reviewed, MAC-APP-019 R-4): MEM-01 scoped memory, every read names project and scope; in-process partition (R-5); docs/handover/G04_DECISION_PACKET.md |
| MAC-009 | P06/G06 | NOT_RUN | Journal/restart probe, not complete checkpoint |
| MAC-010 | P08/G08 | NOT_RUN | Synthetic abrupt-exit only |
| MAC-011 | P07/G07 | NOT_RUN | No full acceptance evidence |
| MAC-012 | P07/G07 | NOT_RUN | No full acceptance evidence |
| MAC-013 | P07/G07 | NOT_RUN | No full acceptance evidence |
| MAC-014 | P01/G01, P07/G07 | NOT_RUN | No full acceptance evidence |
| MAC-015 | P11/G11 | NOT_RUN | No full acceptance evidence |
| MAC-016 | P03/G03 | PASS (G03) | G03 PASS MAC-APP-017, candidate 71772d6: GIT-01 trusted bare repo, write-once candidate ref, live capture in L6-1; .pyc captured (C-5); docs/handover/G03_DECISION_PACKET.md |
| MAC-017 | P09/G09 | NOT_RUN | No full acceptance evidence |
| MAC-018 | P10/G10 | NOT_RUN | No full acceptance evidence |
| MAC-019 | P10/G10 | NOT_RUN | No full acceptance evidence |
| MAC-020 | P08/G08 | NOT_RUN | No full acceptance evidence |
| MAC-021 | P11/G11 | NOT_RUN | No full acceptance evidence |
| MAC-022 | P13/G13 | NOT_RUN | No full acceptance evidence |
| MAC-023 | P13/G13 | NOT_RUN | No full acceptance evidence |
| MAC-024 | Claude CLI: P05A/G05A; other providers: P13/G13 | PASS (G05A part: Claude CLI, PROPOSAL mode, synthetic); other providers P13 open | G05A PASS MAC-APP-028, candidate 882163b (FULL exit 0; mutation 50/50; live AI-07 batch G05A-AI07 14/14, docs/evidence/P05A/G05A_AI07_EVIDENCE.md): Claude CLI 2.1 in PROPOSAL mode only (ADR-028, accepted MAC-APP-027); AI-01..06 offline for both providers; Claude AI-07: live PASS 14/14 in batch G05A-AI07 on 882163b (earlier, WP04-AI07-R3 on 3fadeca passed on a refusal under MAC-APP-026); five rounds of Fable 5.2 review (docs/evidence/P05A/G05A_REVIEW_FABLE52.md); WP-03 isolation diagnostic 17/17; structured output UNKNOWN; docs/handover/G05A_DECISION_PACKET.md |
| SEC-01 | P01/G01 | NOT_RUN | Sandbox write confinement holds on F:; patch path is Codex policy only; reads unconfined |
| SEC-02 | P01/G01 | NOT_RUN | Linux POSIX group cancellation; Windows Job Object tree kill/breakaway/crash probe 5/5; sandbox-identity command contained (lab/p01/WIN_JOB_SPIKE_EVIDENCE.md, LIVE_CODEX_EVIDENCE.md); live exec stop of a running CodexSandboxOffline command 3/3, 0 survivors (LIVE_L2_EVIDENCE.md L2b) |
| SEC-03 | P01/G01 | NOT_RUN | Offline sandbox identity: external egress denied, loopback reachable |
| SEC-04 | P01/G01 | NOT_RUN | Probe PARTIAL (was FAIL): default ~/.codex still openable by the sandbox; MTAC CODEX_HOME with keyring store and secrets deny closes it on this host (lab/p01/T09_CODEX_HOME_EVIDENCE.md); env allowlist mitigation shown; codex exec passes caller env to sandboxed commands by default (L2 FAIL), two-layer mitigation: allowlisted env (offline) + inherit="core" verified live 1 run (lab/p01/LIVE_L2_EVIDENCE.md) |
| SEC-05 | P04/G04 | PASS (G04, offline) | G04 PASS MAC-APP-020, candidate 552e30a, offline synthetic (R-1..R-6; labels not human-reviewed, MAC-APP-019 R-4): ADV-06 16/16, ADV-07 25/25; injection ignored 19/19; no live model exposed to injection (R-2); docs/handover/G04_DECISION_PACKET.md |
| SEC-06 | P12/G12 | NOT_RUN | No full acceptance evidence |
| SEC-07 | P03/G03 | PASS (G03, P03 slice layout) | G03 PASS MAC-APP-017, candidate 71772d6: ADV-10/11 IntegrityGuard; oracle read-denied to the sandbox (probe ISOLATED, L6-1); product roots not protected (C-1); docs/handover/G03_DECISION_PACKET.md |
| SEC-08 | P07/G07 | NOT_RUN | No full acceptance evidence |
| SEC-09 | P08/G08 | NOT_RUN | No full acceptance evidence |
| SEC-10 | P01/G01, P08/G08 | NOT_RUN | Offline emergency stop under telemetry flood via control lane (lab/p01/STEP1_OFFLINE_EVIDENCE.md); no live/endurance evidence |
| SEC-11 | P07/G07 | NOT_RUN | No full acceptance evidence |
| SEC-12 | P03/G03 | PASS (G03) | G03 PASS MAC-APP-017, candidate 71772d6: ADV-04/16 approval binding; live L6-1 approval bound to candidate e4e440a and policy before gate.passed; docs/handover/G03_DECISION_PACKET.md |
| SEC-13 | P04/G04 | PASS (G04, offline) | G04 PASS MAC-APP-020, candidate 552e30a, offline synthetic (R-1..R-6; labels not human-reviewed, MAC-APP-019 R-4): ADV-05 25/25 fake sources refused before any request; ADV-08 7/7 stale knowledge revalidated; DNS/private-address checks with live transport (R-1); docs/handover/G04_DECISION_PACKET.md |
| SEC-14 | P04/G04 | PASS (G04, in-process) | G04 PASS MAC-APP-020, candidate 552e30a, offline synthetic (R-1..R-6; labels not human-reviewed, MAC-APP-019 R-4): ADV-09 20/20; 0 leaks over 29 probes; synthetic project partition, not OS identity isolation (R-5, G07/G10); docs/handover/G04_DECISION_PACKET.md |
| SEC-15 | P04/G04 | PASS (G04, offline) | G04 PASS MAC-APP-020, candidate 552e30a, offline synthetic (R-1..R-6; labels not human-reviewed, MAC-APP-019 R-4): SEC-T15 17/17 poisoned records quarantined, never promoted; per-span flags (R-6); docs/handover/G04_DECISION_PACKET.md |
| SEC-16 | P07/G07 | NOT_RUN | No full acceptance evidence |
| SEC-17 | P09/G09 | NOT_RUN | No full acceptance evidence |
| SEC-18 | P08/G08 | NOT_RUN | No full acceptance evidence |
| SEC-19 | P07/G07 | NOT_RUN | No full acceptance evidence |
| SEC-20 | P12/G12 | NOT_RUN | No full acceptance evidence |
