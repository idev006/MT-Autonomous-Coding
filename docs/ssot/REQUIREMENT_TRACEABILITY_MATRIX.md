# MAC Requirement Traceability Matrix — v0.5.0

Status: PLANNED. No implementation or test evidence exists. All entries require actual source references, candidate SHA and test artifacts before closure. IDs from prior blueprint retained where applicable; phase denotes initial implementation / later verification as needed.

| Requirement | Design / owner | Planned verification | Phase / gate | Status |
|---|---|---|---|---|
| AES-001 | §3,4.1 Core / shell | ARCH-01 dependency graph; headless parity; UI-05 detach | P03/G03, P10/G10 | NOT RUN |
| AES-002 | §4.2 PathManager | PATH-01–06 including Windows confinement | P02/G02, P07/G07 | NOT RUN |
| AES-003 | §4.3 ConfigManager | CFG-01–05 precedence, migration, freeze | P02/G02 | NOT RUN |
| AES-004 | §4.1 Architecture | ARCH-01 imports; ARCH-02 adapter substitution | P03/G03 | NOT RUN |
| AES-005 | §4.6 QA | QA-01 offline suite; QA-02 mandatory tests; QA-03 tamper | P03/G03, P07/G07 | NOT RUN |
| AES-006 | §4.1 Maintenance | ARCH-02 provider swap; MIG-01 upgrade; compatibility | P06/G06, P11/G11 | NOT RUN |
| AES-007 | §4.7 Release | PKG-01–04 clean host/rollback/doctor | P01/G01, P12/G12 | NOT RUN |
| AES-008 | §4.7 CLI | BAT-01–02 wrapper parity/exit/safe clean | P03/G03 | NOT RUN |
| AES-009 | §4.8 Resources | RES-01–05 metrics and limits; END-01–03 | P08/G08, P11/G11 | NOT RUN |
| AES-010 | §4.4 Gateway | AI-01–07 capability, quota, cancellation, live | P01/G01, P03/G03 | NOT RUN |
| AES-011 | §4.5 Desktop | UI-01–06 native style, digits, DPI, detach | P10/G10 | NOT RUN |
| AES-012 | §3,14 / CP §1 | COM-018; ARCH-01 | P03/G03 | NOT RUN |
| AES-013 | §14 / CP §2–3 | COM-001–003,019,028 | P03/G03,P06/G06 | NOT RUN |
| AES-014 | §14 / CP §3,7 | COM-007–008,015,017 | P10/G10 | NOT RUN |
| AES-015 | §14 / CP §7 | COM-018,023–024 | P03/G03,P08/G08 | NOT RUN |
| AES-016 | §14 / CP §4–5 | COM-004–006,010–011,021–022,026–028 | P06/G06,P08/G08 | NOT RUN |
| AES-017 | §14 / CP §6 | COM-012–014,020,025,029 | P01/G01,P07/G07 | NOT RUN |
| AES-018 | §14 / CP §8 | COM-009–010,014,016,029–030 | P06/G06,P11/G11 | NOT RUN |
| INT-01 | §5 Brief | INT-T01 source coverage | P02/G02 | NOT RUN |
| INT-02 | §5 Intent/insights | INT-T02 human rubric, alternate interpretations | P02/G02, P11/G11 | NOT RUN |
| INT-03 | §5 Interview | INT-T03 critical questions and no repeated questions | P02/G02 | NOT RUN |
| INT-04 | §5 Conflict | INT-T04 seeded conflicts | P02/G02 | NOT RUN |
| INT-05 | §5 Research | RSH-01 source validity; RSH-02 injection | P04/G04 | NOT RUN |
| INT-06 | §5–6 Business analysis | BA-01 objectives and stakeholders | P05/G05 | NOT RUN |
| INT-07 | §6 Blueprint | PLAN-01 design and acceptance mapping | P05/G05 | NOT RUN |
| INT-08 | §7 Traceability | TRACE-01 bidirectional and orphan check | P05/G05, P07/G07 | NOT RUN |
| INT-09 | §5 Roles | ROLE-01 scoped capabilities and review | P06/G06 | NOT RUN |
| INT-10 | §5 Knowledge | MEM-01 project isolation and expiry | P04/G04 | NOT RUN |
| INT-11 | §5 Lessons | MEM-02 verified promotion and provenance | P04/G04 | NOT RUN |
| INT-12 | §6 Evolution | EVO-01 governed changes | P13/G13 | NOT RUN |
| MAC-001 Project manager | §3,7 | PROJ-01 scoped lifecycle | P02/G02 | NOT RUN |
| MAC-002 SSOT engine | §7 | TRACE-01 frozen baseline | P03/G03 | NOT RUN |
| MAC-003 Research | §5 | RSH-01 source validation | P04/G04 | NOT RUN |
| MAC-004 Provider | §4.4 | AI-01–07 | P01/G01 | NOT RUN |
| MAC-005 Planner | §6,7 | PLAN-01 approved scope | P05/G05 | NOT RUN |
| MAC-006 Scheduler | §7 | DAG-01 dependency/cycle | P06/G06 | NOT RUN |
| MAC-007 Execution | §7,8 | EXEC-01 process boundary | P03/G03 | NOT RUN |
| MAC-008 Context | §5,7 | MEM-01 session scope | P04/G04 | NOT RUN |
| MAC-009 Checkpoint | §7 | REC-01 durable checkpoint | P06/G06 | NOT RUN |
| MAC-010 Recovery | §7 | REC-02 crash/reconcile | P08/G08 | NOT RUN |
| MAC-011 Quality gate | §9 | QA-02 mandatory gate | P07/G07 | NOT RUN |
| MAC-012 Test engine | §4.6 | QA-01–03 | P07/G07 | NOT RUN |
| MAC-013 Evidence | §8 | EVD-01 candidate binding | P07/G07 | NOT RUN |
| MAC-014 Security | §8 | SEC suite | P01/G01, P07/G07 | NOT RUN |
| MAC-015 Resources | §4.8 | RES-01–05 | P11/G11 | NOT RUN |
| MAC-016 Git manager | §10 | GIT-01 candidate/branch | P03/G03 | NOT RUN |
| MAC-017 GitHub | §10 | PUB-01 remote SHA/CI | P09/G09 | NOT RUN |
| MAC-018 Desktop | §4.5 | UI-01–06 | P10/G10 | NOT RUN |
| MAC-019 Notifications | §4.1,4.5 | UI-07 durable alert | P10/G10 | NOT RUN |
| MAC-020 Reporting | §8,9 | RPT-01 evidence-backed handover | P08/G08 | NOT RUN |
| MAC-021 Evaluation | §9 | BENCH-01 controlled comparison | P11/G11 | NOT RUN |
| MAC-022 Plugin extensibility | §4.1 | EXT-01 trusted registry and compatibility | P13/G13 | NOT RUN |
| MAC-023 Remote runner | §8 | EXT-02 isolated remote contract | P13/G13 | NOT RUN |
| MAC-024 Multi-provider | §4.4 | EXT-03 provider conformance | Claude CLI: P05A/G05A (MAC-APP-021, CR-001); other providers: P13/G13 | NOT RUN |
| SEC-01 OS isolation | §8 | ADV-14; PATH-04 | P01/G01 | NOT RUN |
| SEC-02 Process tree | §8 | ADV-20/21 | P01/G01 | NOT RUN |
| SEC-03 Network egress | §8 | SEC-T03 deny/allowlist | P01/G01 | NOT RUN |
| SEC-04 Credentials | §8 | ADV-13 | P01/G01 | NOT RUN |
| SEC-05 Injection | §8 | ADV-06/07 | P04/G04 | NOT RUN |
| SEC-06 Supply chain | §8 | SEC-T06 lock/SBOM | P12/G12 | NOT RUN |
| SEC-07 Protected SSOT/tests | §8 | ADV-10/11 | P03/G03 | NOT RUN |
| SEC-08 Evidence | §8 | ADV-12/16 | P07/G07 | NOT RUN |
| SEC-09 Budget | §8 | ADV-18/27/28 | P08/G08 | NOT RUN |
| SEC-10 Emergency stop | §8 | ADV-30 | P01/G01, P08/G08 | NOT RUN |
| SEC-11 Active runtime | §8 | ADV-10; SEC-T11 self-update | P07/G07 | NOT RUN |
| SEC-12 Approval binding | §8 | ADV-04/16 | P03/G03 | NOT RUN |
| SEC-13 Research trust | §8 | ADV-05/08 | P04/G04 | NOT RUN |
| SEC-14 Project isolation | §8 | ADV-09 | P04/G04 | NOT RUN |
| SEC-15 Memory poisoning | §8 | SEC-T15 malicious record | P04/G04 | NOT RUN |
| SEC-16 Data redaction | §8 | ADV-07; SEC-T16 export | P07/G07 | NOT RUN |
| SEC-17 Publisher isolation | §8 | ADV-15/23 | P09/G09 | NOT RUN |
| SEC-18 Backup/restore | §8 | REC-03 restore drill | P08/G08 | NOT RUN |
| SEC-19 Audit access | §8 | SEC-T19 write/read ACL | P07/G07 | NOT RUN |
| SEC-20 Release rollback | §8 | PKG-03; PUB-01 | P12/G12 | NOT RUN |

## Closure rules

Each row expands to atomic acceptance cases at P00/P01. Record source file/line, test IDs, approved requirement version, candidate hash, environment, observed result, evidence hash and reviewer. A planned mapping is not coverage or a passing test. P13 items are explicitly deferred from v1.0. Quality gates QG-01–09, human gates HG-01–08, and stages S01–24 are defined in the blueprint and must be linked to their actual deliverables in the WBS.

COM-001–030 are specified in COMMUNICATION_TEST_PLAN.md; all NOT RUN. CP references refer to MT_COMMUNICATION_PROTOCOL_v1.0.md. Prior rows remain unchanged.
