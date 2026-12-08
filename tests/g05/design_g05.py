"""The design offered for "G05 design accepted" (MASTER_BLUEPRINT §10; P05 plan, WP-P05-09, owner decision 3).

A synthetic room-booking project carried from the owner's brief to the acceptance design, so that the trace reaches
the protected acceptance oracle of the P03 vertical slice (`tests/unit/fixtures/p03_slice/oracle/
test_no_double_booking.py`, reviewed by the owner under MAC-APP-013 option ก). It reuses the intake, BRD and PRD of
the G05 corpus booking base and adds its own ADR, design, plan and acceptance design, written to match the P03 task
(`can_book(bookings, room, start, end)`): every criterion cites oracle tests, and every oracle test is cited.

The project is built through the real core facade on a fresh SQLite state, with the G05 harness (`tests.g05.harness`)
and its fixed clock, so the output is deterministic. Approvals in this build use the synthetic ref `TEST-G05`, which
records no owner decision. The owner's acceptance is a separate record that binds the content hashes printed here.

`python -m tests.g05.design_g05` prints the design document (Markdown).
"""
import copy
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))
sys.path.insert(0, str(ROOT))

from tests.g05 import harness as h                                                        # noqa: E402
from mtac.ports.messages import Query                                                     # noqa: E402

PROJECT = 'room-booking'
REQ = 'r-no-double-booking'
ORACLE_PATH = 'test_no_double_booking.py'
ORACLE_FILE = ROOT / 'tests' / 'unit' / 'fixtures' / 'p03_slice' / 'oracle' / ORACLE_PATH
ORACLE_CLASS = 'NoDoubleBooking'
SHA = '$sha:' + ORACLE_PATH


def oracle_text():
    """The protected oracle as UTF-8 text with LF line ends (its pinned SHA-256 is of that form)."""
    return ORACLE_FILE.read_bytes().decode('utf-8').replace('\r\n', '\n')


def oracle_tests():
    """The test methods the oracle file defines, in file order."""
    return [line.strip()[4:].split('(')[0] for line in oracle_text().splitlines()
            if line.startswith('    def test_')]


def _o(*names):
    return [[ORACLE_PATH, '%s.%s' % (ORACLE_CLASS, n), SHA] for n in names]


ADR = {
    'id': 'adr-slots', 'title': 'How a booking slot is bounded',
    'context': 'Two bookings of one room must never overlap, while a booking that starts when another ends is normal '
               'front-desk practice.',
    'options': [['opt-half-open', 'Half-open slots', 'A slot is [start, end): it includes its start, not its end',
                 ['Back-to-back bookings are allowed', 'One comparison per booking'],
                 ['A zero or negative length must be refused separately']],
                ['opt-closed', 'Closed slots', 'A slot is [start, end]: it includes both ends',
                 ['Familiar from paper calendars'], ['Back-to-back bookings would be refused']]],
    'criteria': [['k-back-to-back', 'Back-to-back bookings are allowed'], ['k-simple', 'Little code to maintain']],
    'matrix': [['opt-half-open', 'k-back-to-back', 'STRONG', 'End equals the next start: no overlap'],
               ['opt-half-open', 'k-simple', 'STRONG', 'start < other_end and other_start < end'],
               ['opt-closed', 'k-back-to-back', 'WEAK', 'Shared end points overlap'],
               ['opt-closed', 'k-simple', 'ADEQUATE', 'The same comparison with <=']],
    'requirement_ids': [REQ], 'decision': 'opt-half-open',
    'rationale': 'Back-to-back bookings must stay possible; half-open slots give that with the simplest rule.',
    'consequences': ['A booking whose start is not before its end is rejected with ValueError'],
    'supersedes': None, 'version': 1, 'revision': 0, 'status': 'PROPOSED', 'approval': None}

DESIGN_ELEMENTS = [
    ['c-booking', 'COMPONENT', 'Booking rule', 'can_book refuses a booking that overlaps one of the same room',
     [REQ], ['adr-slots']],
    ['d-booking', 'DATA', 'Booking', 'A tuple (room, start, end): an exact room name and a half-open slot',
     [REQ], ['adr-slots']]]

READY = 'Only booking.py and its tests', 'Unit tests on the rule and its edge cases'
TASKS = [
    ['t-slot', 'Slot validation', 'wp-booking', [REQ], ['d-booking'], [],
     [READY[0], READY[1], 'A slot whose start is not before its end is rejected', ['tests.run', 'workspace.write'],
      60], [15, 45]],
    ['t-overlap', 'Overlap check', 'wp-booking', [REQ], ['c-booking'], ['t-slot'],
     [READY[0], READY[1], 'An overlapping booking of the same room is refused; other rooms and back-to-back slots '
      'are allowed', ['tests.run', 'workspace.write'], 120], [30, 90]]]

CRITERIA = [
    ['ac-free', REQ, ['t-overlap'], 'No room is booked', 'room 1 is asked for 09:00-10:00', 'it can be booked',
     _o('test_empty_calendar_is_free')],
    ['ac-overlap', REQ, ['t-overlap'], 'Room 1 is booked',
     'a booking of room 1 overlaps it, lies inside it, encloses it or has the same slot', 'it is refused',
     _o('test_overlapping_booking_in_the_same_room_is_refused', 'test_new_booking_inside_an_existing_one_is_refused',
        'test_existing_booking_inside_the_new_one_is_refused', 'test_same_time_slot_is_refused')],
    ['ac-back-to-back', REQ, ['t-overlap'], 'Room 1 is booked 09:00-10:00',
     'room 1 is asked for 10:00-11:00 or 08:00-09:00', 'it can be booked', _o('test_back_to_back_bookings_are_allowed')],
    ['ac-other-room', REQ, ['t-overlap'], 'Room 1 is booked 09:00-10:00', 'room 2 is asked for 09:00-10:00',
     'it can be booked', _o('test_another_room_at_the_same_time_is_allowed')],
    ['ac-length', REQ, ['t-slot'], 'Any calendar', 'a slot whose start is not before its end is asked for',
     'ValueError is raised', _o('test_zero_or_negative_length_is_rejected')],
    ['ac-unchanged', REQ, ['t-overlap'], 'Two bookings exist', 'bookings are checked',
     'the list of existing bookings is unchanged', _o('test_existing_bookings_are_not_changed')]]


def base():
    """The project records, built from the G05 corpus booking base (intake, BRD, PRD) and the records above."""
    src = copy.deepcopy(h.load()['bases']['booking'])
    docs = json.loads(json.dumps({k: v for k, v in src.items() if k != 'project_id'}).replace('"r-booking"',
                                                                                          json.dumps(REQ)))
    docs = h.retarget(docs, 'booking', PROJECT)
    docs['adrs'] = [dict(ADR, project_id=PROJECT)]
    docs['design'] = dict(docs['design'], elements=copy.deepcopy(DESIGN_ELEMENTS))
    docs['plan'] = dict(docs['plan'], work_packages=[['wp-booking', 'Room booking rule', None]],
                        tasks=copy.deepcopy(TASKS))
    docs['acceptance'] = dict(docs['acceptance'], criteria=copy.deepcopy(CRITERIA))
    docs['manifest'] = {ORACLE_PATH: oracle_text()}
    docs['project_id'] = PROJECT
    return docs


class Build:
    """The design built through the real facade: the run, its trace and its views."""

    def __init__(self):
        self.tmp = tempfile.mkdtemp(prefix='mtac-g05-design-')
        self.run = h.Run(base(), {'id': 'g05-design'}, self.tmp)
        self.obs = self.run.run()

    def close(self):
        self.run.close()
        shutil.rmtree(self.tmp, True)

    def query(self, topic, **payload):
        r = self.run
        res = r.core.query(Query(topic, 1, r._id(), r._id(), r.caller, r.p, payload))
        return h.thaw_json(res.result)

    def records(self):
        """(kind, id, version, state, content hash, approval ref) of every current design record."""
        out = []
        with self.run.store.read() as rd:
            for kind, rid in (('brd', 'brd-main'), ('prd', 'prd-main'), ('adr', 'adr-slots'),
                              ('design', 'design-main'), ('plan', 'plan-main'), ('acceptance', 'acc-main')):
                rec = h.dw.current(rd, kind, self.run.p, rid)
                state = getattr(rec, 'state', None) or getattr(rec, 'status')
                out.append((kind, rec.id, rec.version, state.value, rec.content_hash,
                            rec.approval.ref if rec.approval is not None else None))
            base_ = rd.active_baseline(self.run.p)
        return out, base_


def document(build):
    obs = build.obs
    trace = build.query('design.trace')
    records, frozen = build.records()
    oracle_sha = hashlib.sha256(oracle_text().encode('utf-8')).hexdigest()
    out = ['# G05 design offered for acceptance: room booking (synthetic)', '',
           '- **Purpose:** "G05 design accepted" (MASTER_BLUEPRINT §10), P05 owner decision 3.',
           '- **Generated by:** `python -m tests.g05.design_g05`, through the real core facade on a fresh SQLite '
           'state with a fixed clock. Synthetic data only; no provider, no network.',
           '- **Approvals in this build** use the synthetic ref `TEST-G05`, which records no owner decision. The '
           "owner's acceptance is a separate record that binds the content hashes below.",
           '- **Project state:** %s. **Trace:** %s' % (obs['state'], trace_line(trace)),
           '- **Protected oracle:** `%s` (P03 slice), SHA-256 `%s` (UTF-8, LF line ends); %d of its %d tests are '
           'cited by the acceptance criteria.' % (ORACLE_PATH, oracle_sha, len(cited_tests()), len(oracle_tests())),
           '- **Active baseline:** HG-02 freeze number %d, content hash `%s`.' % (frozen.seq, frozen.content_hash), '',
           '## Records and content hashes', '',
           '| Kind | Id | Version | State | Content hash | Approval ref |', '|---|---|---|---|---|---|']
    out += ['| %s | %s | %d | %s | `%s` | %s |' % (k, i, v, s, c, a or '-') for k, i, v, s, c, a in records]
    out += ['', '## Node counts', '', '| Node kind | Count |', '|---|---|']
    out += ['| %s | %d |' % (k, n) for k, n in trace['node_counts']]
    out += ['']
    for kind in ('intent', 'requirements', 'interview', 'baseline'):
        payload = {'kind': kind}
        if kind == 'intent':
            payload['intent_hash'] = build.run.resolve('$hash:intent')
        out += [demote(build.query('intake.view', **payload)['markdown']), '']
    for kind, rid in (('brd', 'brd-main'), ('prd', 'prd-main'), ('adr', 'adr-slots'), ('design', 'design-main'),
                      ('backlog', 'plan-main')):
        out += [demote(build.query('design.view', kind=kind, record_id=rid)['markdown']), '']
    return '\n'.join(out).rstrip('\n') + '\n'


def trace_line(trace):
    """The trace summary: clean only when the report is ok and has no finding."""
    return '%s, requirements traced both ways %d/%d, %d edges, findings: %s.' % (
        'clean' if trace['ok'] and not trace['findings'] else 'NOT clean', trace['traced'], trace['total'],
        trace['edge_count'], len(trace['findings']) or 'none')


def demote(markdown):
    """Each view starts at heading level 1; inside this document it is a section (level 2 and below)."""
    return '\n'.join('#' + line if line.startswith('#') else line for line in markdown.splitlines())


def cited_tests():
    return sorted({o[1].split('.', 1)[1] for c in CRITERIA for o in c[6]})


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    b = Build()
    try:
        if b.obs['state'] != 'APPROVED' or b.run.broken:
            print('design build failed: %r %r' % (b.obs, b.run.broken), file=sys.stderr)
            return 1
        sys.stdout.write(document(b))
        return 0
    finally:
        b.close()


if __name__ == '__main__':
    sys.exit(main())
