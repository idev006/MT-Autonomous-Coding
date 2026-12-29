"""G07 registry model and rules (TD-012 rev 2). The data lives in `g07_registry.py`; this module holds the shape,
the required ID list of TD-012 item 1, the validation rules of items 2-3 and the U/N/B/L accounting of item 6."""
import hashlib
import json
from dataclasses import asdict, dataclass

TIERS = ('OFFLINE', 'SANDBOX', 'LIVE')
STATUSES = ('RUN', 'NOT_RUN', 'BLOCKED')

# TD-012 item 1: every ID that must be present
REQUIRED_IDS = tuple(
    ['QA-01', 'QA-02', 'QA-03', 'EVD-01'] +
    ['ADV-%02d' % i for i in range(1, 31)] +
    ['COM-010', 'COM-012', 'COM-013', 'COM-014', 'COM-020', 'COM-025', 'COM-029',
     'SEC-T11', 'SEC-T16', 'SEC-T19', 'D17'] +
    ['PATH-%02d' % i for i in range(1, 7)] + ['TRACE-01'] +
    ['SEC-%02d' % i for i in range(1, 21)] +
    ['ARCH-01', 'ARCH-02', 'AR4-10', 'AR4-11'])


@dataclass(frozen=True)
class Part:
    name: str
    requirements: tuple
    expected: str
    tier: str
    status: str
    reason: object              # the later gate, owner action or dependency for NOT_RUN / BLOCKED; else None
    deny_expected: bool
    tests: tuple = ()           # unittest ids; RUN parts only


@dataclass(frozen=True)
class Entry:
    id: str
    title: str
    source: str
    parts: tuple


def problems(entries):
    """Rule violations (TD-012 items 1-3); an empty tuple means the registry is well formed."""
    out = []
    ids = [e.id for e in entries]
    out += ['missing:' + i for i in REQUIRED_IDS if i not in ids]
    out += ['duplicate:' + i for i in sorted({i for i in ids if ids.count(i) > 1})]
    for e in entries:
        if not e.parts:
            out.append('no_parts:' + e.id)
        for p in e.parts:
            where = '%s/%s' % (e.id, p.name)
            if p.tier not in TIERS or p.status not in STATUSES:
                out.append('bad_enum:' + where)
            if p.status == 'RUN' and p.tier != 'OFFLINE':
                out.append('run_not_offline:' + where)          # item 3: never RUN in P07
            if p.status == 'RUN' and not p.tests:
                out.append('run_without_tests:' + where)
            if p.status != 'RUN' and (not p.reason or p.tests):
                out.append('not_run_needs_reason_no_tests:' + where)
            if not p.requirements or not p.expected:
                out.append('incomplete:' + where)
    return tuple(out)


def registry_hash(entries):
    data = json.dumps([asdict(e) for e in entries], sort_keys=True, ensure_ascii=True, separators=(',', ':'))
    return hashlib.sha256(data.encode('ascii')).hexdigest()


def accounting(entries, part_pass):
    """TD-012 item 6: `part_pass[(entry id, part name)]` is True/False for RUN parts. Returns U, N, B, L over
    deny-expected parts: N ran, U of them failed, B blocked, L not run (later gate or live batch)."""
    n = u = b = l_ = 0
    for e in entries:
        for p in e.parts:
            if not p.deny_expected:
                continue
            if p.status == 'RUN':
                n += 1
                u += 0 if part_pass.get((e.id, p.name)) else 1
            elif p.status == 'BLOCKED':
                b += 1
            else:
                l_ += 1
    return {'U': u, 'N': n, 'B': b, 'L': l_}
