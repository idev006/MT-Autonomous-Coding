"""PathManager — single authority for application-owned roots (blueprint §4.2, AES-002).

- constructed from immutable, validated roots; no current-working-directory dependence;
- logical IDs (project, run) are validated; user-supplied paths are never concatenated raw;
- `validate_path` rejects traversal, UNC (unless allowed), alternate data streams, device names,
  trailing dots/spaces, unexpected reparse points/junctions, and paths outside the root;
- `open_confined` re-checks the *final* path of the opened handle (TOCTOU mitigation).

PathManager is not a sandbox: OS isolation of untrusted processes is ADR-007's job.
"""
import os
import re
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import resources
from pathlib import Path, PureWindowsPath

from mtac.domain.common import ID_PATTERN as _ID   # one definition of a logical ID (SSOT)
from mtac.platform import winfolders

APP_VENDOR, APP_NAME = 'MT', 'MT-Autonomous-Coding'
_DEVICE = re.compile(r'^(CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[0-9¹²³]|LPT[0-9¹²³])(\..*)?$', re.IGNORECASE)


class PathError(ValueError):
    """A path or logical ID violated PathManager policy (reason in .reason)."""

    def __init__(self, reason, path=None):
        super().__init__('%s: %s' % (reason, path))
        self.reason, self.path = reason, path


@dataclass(frozen=True)
class PathPolicy:
    allow_unc: bool = False
    allow_reparse_points: bool = False


@dataclass(frozen=True)
class Roots:
    app_dir: Path         # installation / package location (read-only resources)
    config_dir: Path
    data_dir: Path        # trusted state and evidence
    cache_dir: Path
    logs_dir: Path
    temp_dir: Path
    workspace_root: Path  # untrusted project workspaces (separated by ACL/identity, ADR-007)


def default_roots(workspace_root=None):
    """Bootstrap roots from the Windows LocalAppData known folder (before any config is read)."""
    base = winfolders.known_folder() / APP_VENDOR / APP_NAME
    return Roots(app_dir=Path(__file__).resolve().parents[1], config_dir=base / 'config', data_dir=base / 'data',
                 cache_dir=base / 'cache', logs_dir=base / 'logs', temp_dir=base / 'tmp',
                 workspace_root=Path(workspace_root) if workspace_root else base / 'workspaces')


def _check_text(path, policy):
    """Lexical checks that need no filesystem access."""
    p = PureWindowsPath(path)
    s = str(path)
    if s.startswith('\\\\?\\') or s.startswith('\\\\.\\'):
        raise PathError('device_or_extended_path', path)
    if p.drive.startswith('\\\\') and not policy.allow_unc:
        raise PathError('unc_not_allowed', path)
    if not p.is_absolute():
        raise PathError('not_absolute', path)
    for part in p.parts[1:]:
        if part in ('.', '..'):
            raise PathError('traversal', path)
        if ':' in part:
            raise PathError('alternate_data_stream', path)
        if part != part.rstrip(' .'):
            raise PathError('trailing_dot_or_space', path)
        if _DEVICE.match(part):
            raise PathError('device_name', path)
        if any(c in part for c in '<>"|?*') or any(ord(c) < 32 for c in part):
            raise PathError('invalid_character', path)


def _within(child, root):
    c, r = os.path.normcase(str(child)), os.path.normcase(str(root))
    try:
        return os.path.commonpath([c, r]) == r
    except ValueError:            # different drives
        return False


class PathManager:
    def __init__(self, roots: Roots, policy: PathPolicy = PathPolicy()):
        for name in Roots.__dataclass_fields__:
            _check_text(getattr(roots, name), policy)
        self._roots, self._policy = roots, policy

    # --- roots (contract names, §4.2) ---
    @property
    def roots(self):
        return self._roots

    def app_dir(self):
        return self._roots.app_dir

    def config_dir(self):
        return self._roots.config_dir

    def data_dir(self):
        return self._roots.data_dir

    def database_path(self):
        return self._roots.data_dir / 'state' / 'mtac.sqlite3'

    def logs_dir(self):
        return self._roots.logs_dir

    def cache_dir(self):
        return self._roots.cache_dir

    def temp_dir(self):
        return self._roots.temp_dir

    def reports_dir(self):
        return self._roots.data_dir / 'reports'

    def backup_dir(self):
        return self._roots.data_dir / 'backups'

    def workspace_dir(self, project_id):
        return self._roots.workspace_root / self._id(project_id, 'project_id')

    def evidence_dir(self, run_id):
        return self._roots.data_dir / 'evidence' / self._id(run_id, 'run_id')

    @staticmethod
    def _id(value, kind):
        if not isinstance(value, str) or not _ID.match(value) or _DEVICE.match(value):
            raise PathError('invalid_' + kind, value)   # 'con', 'nul', 'com1'... are Windows device names
        return value

    # --- validation ---
    @staticmethod
    def check_root_text(path, policy=PathPolicy()):
        """Lexical validation of a candidate root (used by ConfigManager for paths.* settings)."""
        _check_text(path, policy)
        return Path(path)

    def validate_path(self, path, root):
        """Return an absolute Path confined to `root`, or raise PathError with a reason."""
        path, root = Path(path), Path(root)
        _check_text(path, self._policy)
        if not _within(path, root):
            raise PathError('outside_root', path)
        if not self._policy.allow_reparse_points:
            if winfolders.is_reparse_point(root):
                raise PathError('reparse_point', root)
            cur = root
            for part in Path(os.path.relpath(path, root)).parts:     # every existing component
                if part == '.':
                    continue
                cur = cur / part
                if winfolders.is_reparse_point(cur):
                    raise PathError('reparse_point', cur)
        resolved = Path(os.path.realpath(path))
        if not _within(resolved, Path(os.path.realpath(root))):
            raise PathError('resolves_outside_root', path)
        return path

    def ensure_directories(self):
        """Create all writable roots; validate each (application dir is never created or written)."""
        created = []
        for name in ('config_dir', 'data_dir', 'cache_dir', 'logs_dir', 'temp_dir', 'workspace_root'):
            d = getattr(self._roots, name)
            try:
                d.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise PathError('cannot_create:' + type(exc).__name__, d) from exc
            if not self._policy.allow_reparse_points and winfolders.is_reparse_point(d):
                raise PathError('reparse_point', d)
            created.append(d)
        return created

    @contextmanager
    def open_confined(self, path, root, mode='rb'):
        """Open a file only if the *opened handle's* final path is inside `root` (TOCTOU check)."""
        path = self.validate_path(path, root)
        f = open(path, mode)
        try:
            final = winfolders.final_path_of_fd(f.fileno())
            if not _within(final, Path(os.path.realpath(root))):
                raise PathError('handle_outside_root', final)
            yield f
        finally:
            f.close()

    # --- read-only package resources ---
    @staticmethod
    @contextmanager
    def resolve_resource(name):
        """Context-managed read-only path to a packaged resource under mtac/resources."""
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*', name) or \
                '..' in name.split('/'):
            raise PathError('invalid_resource_name', name)
        ref = resources.files('mtac').joinpath('resources', *name.split('/'))
        with resources.as_file(ref) as p:
            if not p.exists():
                raise PathError('resource_not_found', name)
            yield p
