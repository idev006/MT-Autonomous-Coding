"""Protected manifests (blueprint §8 SEC-07; ADV-10 active-policy edit, ADV-11 acceptance-test edit).

A manifest lists every file of a protected tree (security policy, acceptance suite, approved SSOT) with its
SHA-256. The approved manifest is held by the trusted store; a run contract binds its hash. `compare` reports any
changed, missing or extra file: one difference is a violation (no tolerance), and an unreadable tree (e.g. a
reparse point inside it) is a violation too. Paths are relative POSIX, case-insensitively unique (Windows).
"""
import re
from dataclasses import dataclass
from enum import Enum

from mtac.domain.common import HEX64, DomainError, canonical_hash, check_id

REL_PATH = re.compile(r'^(?!.*(^|/)\.\.?(/|$))[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*$')
SCHEME = 'mtac-manifest-v1'


class ManifestKind(Enum):
    POLICY = 'POLICY'
    ACCEPTANCE = 'ACCEPTANCE'
    SSOT = 'SSOT'


def check_rel_path(value):
    if not isinstance(value, str) or len(value) > 400 or not REL_PATH.match(value):
        raise DomainError('invalid_relative_path', 'path')
    return value


@dataclass(frozen=True)
class Manifest:
    project_id: str
    kind: ManifestKind
    entries: tuple                   # ((relative path, sha256), ...)

    def __post_init__(self):
        check_id(self.project_id, 'project_id')
        if not isinstance(self.kind, ManifestKind):
            raise DomainError('invalid_kind', 'kind')
        if not isinstance(self.entries, tuple) or not self.entries:
            raise DomainError('empty_manifest', 'entries')
        seen = set()
        for entry in self.entries:
            if not isinstance(entry, tuple) or len(entry) != 2:
                raise DomainError('invalid_entry', 'entries')
            path, digest = entry
            check_rel_path(path)
            if not isinstance(digest, str) or not HEX64.match(digest):
                raise DomainError('invalid_hash', 'entries')
            if path.casefold() in seen:
                raise DomainError('duplicate_path', 'entries')
            seen.add(path.casefold())
        object.__setattr__(self, 'entries', tuple(sorted(self.entries)))

    @property
    def hash(self):
        return canonical_hash({'scheme': SCHEME, 'project_id': self.project_id, 'kind': self.kind.value,
                               'entries': [list(e) for e in self.entries]})


@dataclass(frozen=True)
class Findings:
    changed: tuple = ()
    missing: tuple = ()
    extra: tuple = ()
    unreadable: str = None           # reason code when the tree could not be read safely

    @property
    def ok(self):
        return not (self.changed or self.missing or self.extra or self.unreadable)


def compare(manifest, observed):
    """Approved manifest vs. observed {relative path: sha256}; exact, case-sensitive, no tolerance."""
    if not isinstance(observed, dict):
        raise DomainError('invalid_observation', 'observed')
    approved = dict(manifest.entries)
    changed = tuple(sorted(p for p in approved if p in observed and observed[p] != approved[p]))
    missing = tuple(sorted(p for p in approved if p not in observed))
    extra = tuple(sorted(p for p in observed if p not in approved))
    return Findings(changed, missing, extra)


def manifest_from(project_id, kind, observed):
    """Build a manifest from an observed tree (used when the owner approves a new policy/acceptance version)."""
    return Manifest(project_id, kind, tuple(sorted(observed.items())))
