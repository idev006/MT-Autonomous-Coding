"""Seeded synthetic brief for WP-P02-05 tests (synthetic data only, ADR-007 / MAC-APP-008).

The labels below (expected rubric, seeded conflicts, expected blocks) were written by the AI developer
before the tests ran, then corrected on 2026-12-01 after an independent AI review (docs/evidence/P02/
INT_T02_REVIEW_SHEET.md). They are still not a human-reviewed rubric (INT-T02 human part open).
"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

from mtac.domain.brief import Brief, BriefSource, SourceKind, SourceSpan          # noqa: E402
from mtac.domain.common import Actor, ActorKind, canonical_hash                   # noqa: E402
from mtac.domain.intent import (Dimension, IntentItem, IntentKind, IntentModel,   # noqa: E402
                                RubricExpectation, Uncertainty)

P = 'room-booking'
T0 = datetime(2026, 11, 30, 9, 0, tzinfo=timezone(timedelta(hours=7)))
OWNER = Actor(ActorKind.OWNER, 'owner-1')
AGENT = Actor(ActorKind.AGENT, 'intent-analyst')
SYSTEM = Actor(ActorKind.SYSTEM, 'core-conflict-detector')

S1_TEXT = ('ระบบจองห้องประชุมสำหรับสำนักงาน 40 คน ต้องใช้งานบน Windows เท่านั้น '
           'ข้อมูลต้องเก็บในเครื่องของสำนักงาน ผู้จัดการต้องการลดการจองซ้ำซ้อน')
S2_TEXT = ('The booking tool must also run on Linux servers. Booking data may be synced to a cloud backup. '
           'Releases should be merged automatically after tests pass. About 40 staff will use it.')

# Seeded oracle -------------------------------------------------------------------------------
SEEDED_CONFLICTS = {                       # key -> (kind, brief subjects)
    'platform': ('VALUE_MISMATCH', {'i-windows', 'i-linux'}),
    'data.location': ('VALUE_MISMATCH', {'i-local-data', 'i-cloud-backup'}),
    'security.auto_merge': ('HARD_LIMIT', {'i-auto-merge'}),
}
NON_CONFLICT_KEYS = {'users.count'}        # stated twice with the same value
EXPECTED_BLOCKED = {'r-platform', 'r-data', 'r-release'}
EXPECTED_FREE = {'r-booking', 'r-no-double-booking'}
POLICY_LIMITS = {'security.auto_merge': 'false'}     # mirrors the ConfigManager ceiling (caller supplies)


def span(source, phrase):
    i = source.text.index(phrase)
    return SourceSpan(source.id, i, i + len(phrase))


def sources():
    s1 = BriefSource(P, 's1', SourceKind.CONVERSATION, 'Owner conversation (Thai)', S1_TEXT,
                     'conversation turn 1', T0)
    s2 = BriefSource(P, 's2', SourceKind.DOCUMENT, 'IT note (English)', S2_TEXT, 'file it-note.txt', T0)
    return s1, s2


def brief():
    s1, s2 = sources()
    return Brief(P).add(s1).add(s2)


def intent_model():
    b = brief()
    s1, s2 = b.sources
    items = [
        IntentItem(P, 'i-purpose', Dimension.EXPLICIT_NEEDS, IntentKind.EXPLICIT, 'Meeting-room booking system',
                   (span(s1, 'ระบบจองห้องประชุมสำหรับสำนักงาน'),)),
        IntentItem(P, 'i-users-th', Dimension.STAKEHOLDERS, IntentKind.EXPLICIT, 'Office of 40 people',
                   (span(s1, '40 คน'),), facets=(('users.count', '40'),)),
        IntentItem(P, 'i-users-en', Dimension.STAKEHOLDERS, IntentKind.EXPLICIT, 'About 40 staff',
                   (span(s2, 'About 40 staff will use it.'),), facets=(('users.count', '40'),)),
        IntentItem(P, 'i-windows', Dimension.CONSTRAINTS, IntentKind.EXPLICIT, 'Windows only',
                   (span(s1, 'ต้องใช้งานบน Windows เท่านั้น'),), facets=(('platform', 'windows'),)),
        IntentItem(P, 'i-linux', Dimension.CONSTRAINTS, IntentKind.EXPLICIT, 'Must also run on Linux servers',
                   (span(s2, 'The booking tool must also run on Linux servers.'),), facets=(('platform', 'linux'),)),
        IntentItem(P, 'i-local-data', Dimension.CONSTRAINTS, IntentKind.EXPLICIT,
                   'Data must be stored on office-owned machines',
                   (span(s1, 'ข้อมูลต้องเก็บในเครื่องของสำนักงาน'),), facets=(('data.location', 'local'),)),
        IntentItem(P, 'i-cloud-backup', Dimension.CONSTRAINTS, IntentKind.EXPLICIT,
                   'Booking data may optionally be synced to a cloud backup',
                   (span(s2, 'Booking data may be synced to a cloud backup.'),),
                   facets=(('data.location', 'cloud'),)),
        IntentItem(P, 'i-auto-merge', Dimension.CONSTRAINTS, IntentKind.EXPLICIT,
                   'Releases should auto-merge after tests pass (preference)',
                   (span(s2, 'Releases should be merged automatically after tests pass.'),),
                   facets=(('security.auto_merge', 'true'),)),
        IntentItem(P, 'i-manager', Dimension.STAKEHOLDERS, IntentKind.EXPLICIT, 'The office manager',
                   (span(s1, 'ผู้จัดการ'),)),
        IntentItem(P, 'i-no-double-booking', Dimension.EXPLICIT_NEEDS, IntentKind.EXPLICIT,
                   'The manager wants fewer duplicate or overlapping bookings',
                   (span(s1, 'ผู้จัดการต้องการลดการจองซ้ำซ้อน'),)),
        IntentItem(P, 'i-goal', Dimension.BUSINESS_OBJECTIVES, IntentKind.INFERRED,
                   'Business outcome: fewer overlapping bookings and the friction they cause',
                   (span(s1, 'ผู้จัดการต้องการลดการจองซ้ำซ้อน'),),
                   rationale='The need is stated; why the manager wants it is inferred.',
                   alternatives=('The goal is better visibility of room usage',
                                 'The goal is fairness between teams',
                                 'The goal is less admin time spent resolving clashes'),
                   uncertainty=Uncertainty.MEDIUM),
    ]
    model = IntentModel(b)
    for it in items:
        model = model.add(it)
    return model


RUBRIC = (
    RubricExpectation('x-purpose', Dimension.EXPLICIT_NEEDS, IntentKind.EXPLICIT, 'ระบบจองห้องประชุม'),
    RubricExpectation('x-windows', Dimension.CONSTRAINTS, IntentKind.EXPLICIT, 'Windows'),
    RubricExpectation('x-linux', Dimension.CONSTRAINTS, IntentKind.EXPLICIT, 'Linux'),
    RubricExpectation('x-goal', Dimension.BUSINESS_OBJECTIVES, IntentKind.INFERRED, 'ลดการจองซ้ำซ้อน',
                      min_alternatives=1),
)

REQUIREMENTS = {                           # id -> (statement, intent ids)
    'r-booking': ('Staff can book a meeting room', ('i-purpose', 'i-users-th', 'i-users-en')),
    'r-platform': ('Runs on the agreed platform', ('i-windows', 'i-linux')),
    'r-data': ('Booking data location follows the agreed policy', ('i-local-data', 'i-cloud-backup')),
    'r-release': ('Release flow after tests', ('i-auto-merge',)),
    'r-no-double-booking': ('The system prevents double bookings', ('i-no-double-booking', 'i-goal')),
}


def ctx(*parts):
    return canonical_hash(list(parts))
