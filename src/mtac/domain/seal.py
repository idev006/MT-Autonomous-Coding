"""Runtime seal model (TD-017 rev 2 + R1, R4; blueprint §8 "active runtime immutable"; §4.7 no self-update; SEC-T11).

A seal lists every file under the trusted process's import roots, by root LABEL and relative path (never an absolute
path, so it never carries a user path). Packages the core never imports are size-only (an added, removed or resized
file is still a finding); `.pth` files and loose `.py` files at a site root are always fully hashed (R4). Comparing
a seal with an observation gives counts only.
"""
import json
from dataclasses import dataclass

from mtac.domain.common import DomainError, canonical_hash

SEAL_VERSION = 1
LABELS = ('APP', 'SITE', 'STDLIB', 'DLLS', 'EXE')
SIZE_ONLY_PACKAGES = frozenset({'PySide6', 'shiboken6', 'pip'})    # TD-017 item 1; PySide6/shiboken6 full at P10 (R4)
UNSEALED, MODIFIED = 'runtime.unsealed', 'runtime.modified'


@dataclass(frozen=True)
class SealEntry:
    label: str
    rel: str                     # POSIX relative path under the labelled root
    size: int
    sha256: object               # hex, or None for a size-only entry

    def __post_init__(self):
        if self.label not in LABELS or not isinstance(self.rel, str) or not self.rel or self.rel.startswith('/') \
                or '\\' in self.rel or ':' in self.rel:
            raise DomainError('invalid_seal_entry', 'rel')
        if type(self.size) is not int or self.size < 0:
            raise DomainError('invalid_seal_entry', 'size')

    @property
    def key(self):
        return self.label, self.rel


def size_only(label, rel):
    """True when a SITE file belongs to a package the core never imports (R4: .pth and root .py are never)."""
    if label != 'SITE':
        return False
    top = rel.split('/', 1)[0]
    if '/' not in rel:                                      # a loose file at the site root: always hashed
        return False
    name = top.split('-', 1)[0] if top.endswith(('.dist-info', '.data')) else top
    return name in SIZE_ONLY_PACKAGES


@dataclass(frozen=True)
class RuntimeSeal:
    python: str                  # interpreter version string, for the reader
    entries: tuple               # SealEntry, sorted by key
    version: int = SEAL_VERSION

    def __post_init__(self):
        keys = [e.key for e in self.entries]
        if keys != sorted(keys) or len(set(keys)) != len(keys):
            raise DomainError('invalid_seal', 'entries')

    def canonical(self):
        return {'version': self.version, 'python': self.python,
                'entries': [[e.label, e.rel, e.size, e.sha256] for e in self.entries]}

    @property
    def seal_hash(self):
        return canonical_hash(self.canonical())

    def to_json(self):
        return json.dumps(self.canonical(), ensure_ascii=True, separators=(',', ':'))

    @staticmethod
    def from_json(text):
        try:
            d = json.loads(text)
            if d.get('version') != SEAL_VERSION:
                raise DomainError('invalid_seal', 'version')
            return RuntimeSeal(d['python'], tuple(SealEntry(*row) for row in d['entries']))
        except (ValueError, TypeError, KeyError):
            raise DomainError('invalid_seal', 'json') from None


@dataclass(frozen=True)
class SealCheck:
    reason: object               # None (sealed and intact), UNSEALED or MODIFIED
    changed: int = 0
    missing: int = 0
    extra: int = 0
    seal_hash: object = None

    @property
    def ok(self):
        return self.reason is None


def compare(seal, observed):
    """Counts of changed, missing and extra files of `observed` (SealEntry iterable) against `seal`."""
    want = {e.key: e for e in seal.entries}
    got = {e.key: e for e in observed}
    changed = sum(1 for k, e in want.items() if k in got and (got[k].size, got[k].sha256) != (e.size, e.sha256))
    missing = sum(1 for k in want if k not in got)
    extra = sum(1 for k in got if k not in want)
    reason = MODIFIED if changed or missing or extra else None
    return SealCheck(reason, changed, missing, extra, seal.seal_hash)
