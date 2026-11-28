# Independent architecture review — MAC-IAR-005

Design review by AI adopting architecture, security, database, UI, QA, performance and release perspectives; not independent human certification. Conditional GO for P00 only. Prior findings remain open until implementation evidence; v0.4 review retained in master. New findings may overlap older issues; do not sum as unique defects.

| ID | Severity | Finding | Required mitigation | Verification |
|---|---|---|---|---|
| AR5-01 | High | seven tiers mistaken for seven servers | logical boundaries, modular core | COM-018 |
| AR5-02 | High | global event bus / recursive engine calls | typed injected ports, explicit orchestration | COM-018,ARCH-01 |
| AR5-03 | Critical | state commit and event send dual write | transactional journal | COM-011,022 |
| AR5-04 | High | duplicate or reordered delivery | cursor, dedup and idempotency | COM-004,006 |
| AR5-05 | Critical | replay/live race loses security/state event | same journal for replay/live | COM-017,027 |
| AR5-06 | Critical | agent forges publisher identity | OS identity and topic authority | COM-012,020 |
| AR5-07 | Critical | cross-project subscription leaks data | authorized streams and redaction | COM-013,025 |
| AR5-08 | High | slow UI blocks core | bounded queues, disconnect/replay | COM-009,010 |
| AR5-09 | Critical | event flood starves emergency stop | reserved control lane / watchdog | COM-014,016,029 |
| AR5-10 | High | stale cursor after restore | epoch and resync | COM-021 |
| AR5-11 | High | stale writes and retries duplicate effects | revision and receipt digest, reconciliation | COM-001,019,024 |
| AR5-12 | High | Qt worker touches widgets | queued bridge, thread affinity | COM-015 |
| AR5-13 | High | lifecycle interface bloated | optional capability ports | COM-018,023 |
| AR5-14 | High | schema upgrades silently lose events | negotiate versions, fail closed | COM-003,028 |
| AR5-15 | High | journal grows indefinitely / disk full | retention floor and safe stop | COM-021,022 |
| AR5-16 | High | default named pipe ACL too permissive | explicit DACL, local-only, peer auth | COM-020 |
| AR5-17 | Medium | heartbeat mistaken for success | stale/liveness separate from state | COM-030 |
| AR5-18 | High | ACK from one subscriber drops others | per-subscriber cursor | COM-026 |
| AR5-19 | Medium | unmeasured defaults presented as SLA | benchmark before claiming | COM-016 |
| AR5-20 | High | untrusted event fields become business authority | trusted state manager and verifier | COM-012,025 |

All 20 findings have proposed mitigation; 0 implementation-verified. Critical findings block autonomous release until closed by evidence. G01 blockers include actual authenticated Windows IPC, isolation, process termination and Codex capability. G03 requires minimal trusted journal and authorization before real task; G07 expands adversarial coverage. No Kafka/Redis/RabbitMQ required, no external paid fallback, no remote listener. Open choices: exact IPC library, ACL/identity deployment, retention/disk cap, supported schema versions, benchmark thresholds, license and data policy. Review decision: approve design baseline only, not production.
