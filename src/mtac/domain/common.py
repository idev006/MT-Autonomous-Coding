"""Shared domain primitives: logical IDs, references, actors, hashing, revision and scope checks."""
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

# The one definition of a logical ID (project, run, entity). PathManager reuses it (SSOT).
ID_PATTERN = re.compile(r'^[a-z0-9][a-z0-9-]{0,62}$')
_REF = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._:/#-]{0,127}$')
HEX64 = re.compile(r'^[0-9a-f]{64}$')


class DomainError(ValueError):
    """A domain rule was violated. `reason` is a stable code; `subject` names the field, never a value. A refusal
    because a record or gate is blocked also carries every finding as (subject, reason) pairs of ids and codes."""

    def __init__(self, reason, subject=None, findings=()):
        super().__init__(reason + (' (' + subject + ')' if subject else ''))
        self.reason, self.subject, self.findings = reason, subject, tuple(findings)


def check_id(value, kind):
    if not isinstance(value, str) or not ID_PATTERN.match(value):
        raise DomainError('invalid_id', kind)
    return value


def check_ref(value, kind):
    if not isinstance(value, str) or not _REF.match(value):
        raise DomainError('invalid_ref', kind)
    return value


def check_text(value, kind, max_len=20000):
    if not isinstance(value, str) or not value.strip() or len(value) > max_len:
        raise DomainError('invalid_text', kind)
    return value


def check_aware(value, kind):
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise DomainError('naive_or_missing_time', kind)
    return value


def canonical_hash(obj):
    """SHA-256 of canonical JSON (sorted keys, no whitespace, UTF-8). Version 1 of the hash scheme."""
    data = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


class ActorKind(Enum):
    OWNER = 'OWNER'      # the human Product Owner: the only approval authority
    AGENT = 'AGENT'      # an AI role: may propose, flag and draft, never confirm or approve
    SYSTEM = 'SYSTEM'    # trusted deterministic core logic (e.g. conflict detector)


@dataclass(frozen=True)
class Actor:
    kind: ActorKind
    id: str

    def __post_init__(self):
        if not isinstance(self.kind, ActorKind):
            raise DomainError('invalid_actor_kind', 'actor')
        check_ref(self.id, 'actor.id')


def require_owner(actor, action):
    if not isinstance(actor, Actor) or actor.kind is not ActorKind.OWNER:
        raise DomainError('owner_required', action)


def check_revision(current, expected):
    if expected != current:
        raise DomainError('stale_revision')


def check_same_project(actual, expected, what):
    if actual != expected:
        raise DomainError('cross_project', what)


class DataClass(Enum):
    """Blueprint §8 data classes; the one definition (the provider port re-exports it)."""
    PUBLIC = 'PUBLIC'
    INTERNAL = 'INTERNAL'            # project approval
    CONFIDENTIAL = 'CONFIDENTIAL'    # minimize/redact, explicit authorization
    RESTRICTED = 'RESTRICTED'        # external provider denied by default
