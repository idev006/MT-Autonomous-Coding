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
import shutil
import sys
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
    codex_home: Path = None   # MTAC-owned CODEX_HOME (ADR-007 / P01 T09); never the default ~/.codex
    trusted_root: Path = None  # one folder holding config/data/cache/logs/temp: it carries the sandbox Deny(R) (C-1)
    claude_home: Path = None  # MTAC-owned CLAUDE_CONFIG_DIR (CR-001 WP-P05A-03); never the default ~/.claude


TRUSTED_DIRS = ('config_dir', 'data_dir', 'cache_dir', 'logs_dir', 'temp_dir')
PROFILE_DIR_NAME = '.mtac'


def profile_base():
    """%USERPROFILE%/.mtac from the Profile known folder. Not MSIX-virtualized (WP-P03-10 L5-3 / P01 T09): a
    packaged shell would redirect writes under LocalAppData to a private copy the Codex sandbox and the user never
    see, so ACLs applied to the visible path would protect nothing."""
    return winfolders.known_folder(winfolders.FOLDERID_Profile) / PROFILE_DIR_NAME


def default_roots(workspace_root=None):
    """Bootstrap roots (before any config is read), G03 constraint C-1 / WP-P04-00:
    - trusted state (config, data, cache, logs, temp) under ONE folder, `trusted`, which the owner read-protects from
      the Codex sandbox identity (CodexSandboxUsers Deny(R), checked by the isolation preflight before provider runs);
    - untrusted workspaces in a sibling folder, never inside the trusted one;
    - the MTAC-owned Codex home beside them (unchanged from P03)."""
    base = profile_base()
    trusted = base / 'trusted'
    return Roots(app_dir=Path(__file__).resolve().parents[1], config_dir=trusted / 'config',
                 data_dir=trusted / 'data', cache_dir=trusted / 'cache', logs_dir=trusted / 'logs',
                 temp_dir=trusted / 'tmp',
                 workspace_root=Path(workspace_root) if workspace_root else base / 'workspaces',
                 codex_home=base / 'codex-home', trusted_root=trusted, claude_home=base / 'claude-home')


def default_claude_home():
    """The Claude CLI's default config folder (~/.claude). MTAC never uses it: it holds the owner's own hooks,
    plugins, skills, MCP servers, CLAUDE.md and transcripts, which would all load into a provider run."""
    return Path.home() / '.claude'


def default_codex_home():
    """The provider's default home (~/.codex). MTAC never uses it: P01 T09 showed it is readable by the sandbox."""
    return Path.home() / '.codex'


# Environment passed to provider processes (P01 TP-T09-06 layer 1; layer 2 is Codex inherit="core").
CHILD_ENV_ALLOW = ('SystemRoot', 'SystemDrive', 'windir', 'ComSpec', 'PATHEXT', 'PATH', 'TEMP', 'TMP',
                   'USERPROFILE', 'APPDATA', 'LOCALAPPDATA', 'HOMEDRIVE', 'HOMEPATH', 'USERNAME', 'USERDOMAIN',
                   'COMPUTERNAME', 'NUMBER_OF_PROCESSORS', 'PROCESSOR_ARCHITECTURE', 'OS', 'ProgramData',
                   'ALLUSERSPROFILE', 'PUBLIC', 'ProgramFiles', 'ProgramFiles(x86)', 'ProgramW6432',
                   'CommonProgramFiles', 'CommonProgramFiles(x86)', 'CommonProgramW6432')


def find_tool(name):
    """Absolute path of an external prerequisite on PATH (git, codex), or None. PATH lookup lives here, with the
    other environment-derived facts (blueprint §4.7: Git and Codex CLI are external prerequisites)."""
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9_.-]+', name):
        raise PathError('invalid_tool_name', name)
    found = shutil.which(name)
    return Path(found) if found else None


SHELL_LAUNCHERS = ('.cmd', '.bat')                 # run by cmd.exe: arguments would be shell-interpreted
NPM_CODEX_NATIVE = ('node_modules', '@openai', 'codex', 'node_modules', '@openai', 'codex-win32-x64', 'vendor',
                    'x86_64-pc-windows-msvc', 'bin', 'codex.exe')


def native_tool(name):
    """Like find_tool, but never a shell launcher. A `.cmd`/`.bat` on PATH would be run by cmd.exe, which
    re-parses every argument (quotes, `&`, `|`, `%`): the prompt could be mangled or even executed (WP-P03-10 L5-1
    finding). The npm `codex.cmd` shim is resolved to the native `codex.exe` it wraps; any other shell launcher, or a
    shim whose native binary is missing, gives None (fail closed)."""
    found = find_tool(name)
    if found is None or found.suffix.lower() not in SHELL_LAUNCHERS:
        return found
    if name.lower() == 'codex':
        native = found.parent.joinpath(*NPM_CODEX_NATIVE)
        if native.is_file():
            return native
    return None


CLAUDE_NATIVE = ('.local', 'bin', 'claude.exe')   # official native installer target (Claude Code setup docs)


def claude_executable(home=None):
    """The native Claude CLI executable (CR-001 WP-P05A-01), or None. A native `claude.exe` on PATH wins; otherwise
    the official native installer's location under the user profile. An npm `claude.cmd` shim is never used (it is a
    shell launcher, see `native_tool`): without a native binary the answer is None (fail closed)."""
    found = native_tool('claude')
    if found is not None:
        return found
    native = Path(home if home is not None else Path.home()).joinpath(*CLAUDE_NATIVE)
    return native if native.is_file() else None


def trusted_interpreter():
    """The interpreter running MTAC itself: the trusted interpreter for the protected collector (WP-P03-09)."""
    return Path(sys.executable)


def child_environment(overrides=None, allow=CHILD_ENV_ALLOW):
    """Allowlisted copy of this process's environment for a child (case-insensitive on Windows), plus explicit
    overrides. Nothing outside the allowlist is passed: no tokens, *_SECRET names or proxies by accident.
    The Claude adapter also calls it with `allow=CREDENTIAL_ENV` to refuse a start when a credential variable is set
    (MAC-APP-025); that copy is never passed to a child or used as configuration."""
    allowed = {a.upper() for a in allow}
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    for k, v in (overrides or {}).items():
        if not isinstance(k, str) or not isinstance(v, str):
            raise PathError('invalid_environment', k)
        env[k] = v
    return env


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


def _overlap(a, b):
    return _within(a, b) or _within(b, a)


def _check_separation(roots):
    """Trusted state and untrusted workspaces never nest (§4.2 "separate trusted data and workspaces"; C-1): a
    workspace inside the trusted folder would be read-denied to the agent, and trusted state inside a workspace would
    be readable and writable by it. Every trusted root must lie inside `trusted_root` when one is set."""
    ws = roots.workspace_root
    for name in TRUSTED_DIRS:
        d = getattr(roots, name)
        if _overlap(d, ws):
            raise PathError('trusted_and_workspace_overlap', d)
        if roots.trusted_root is not None and not _within(d, roots.trusted_root):
            raise PathError('trusted_dir_outside_trusted_root', d)
    if roots.trusted_root is not None and _overlap(roots.trusted_root, ws):
        raise PathError('trusted_and_workspace_overlap', roots.trusted_root)
    if roots.codex_home is not None and roots.trusted_root is not None and _overlap(roots.codex_home,
                                                                                    roots.trusted_root):
        raise PathError('codex_home_and_trusted_overlap', roots.codex_home)
    if roots.claude_home is not None:
        for name, other in (('trusted', roots.trusted_root), ('workspace', ws), ('codex_home', roots.codex_home)):
            if other is not None and _overlap(roots.claude_home, other):
                raise PathError('claude_home_and_%s_overlap' % name, roots.claude_home)


class PathManager:
    def __init__(self, roots: Roots, policy: PathPolicy = PathPolicy()):
        for name in Roots.__dataclass_fields__:
            if getattr(roots, name) is not None:
                _check_text(getattr(roots, name), policy)
        _check_separation(roots)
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

    def codex_home(self):
        """MTAC-owned provider home; refused when unset or equal to the provider's default home."""
        home = self._roots.codex_home
        if home is None:
            raise PathError('codex_home_not_configured')
        if os.path.normcase(str(home)) == os.path.normcase(str(default_codex_home())):
            raise PathError('default_codex_home_forbidden', home)
        return home

    def claude_home(self):
        """MTAC-owned CLAUDE_CONFIG_DIR; refused when unset or equal to the CLI's default config folder."""
        home = self._roots.claude_home
        if home is None:
            raise PathError('claude_home_not_configured')
        if os.path.normcase(str(home)) == os.path.normcase(str(default_claude_home())):
            raise PathError('default_claude_home_forbidden', home)
        return home

    def claude_start_root(self):
        """Parent of the EMPTY start folders of Claude CLI PROPOSAL runs (CR-001 WP-P05A-04): beside the MTAC Claude
        home, never inside trusted state, a workspace, the Codex home or the Claude home itself."""
        root = self.claude_home().parent / 'claude-start'
        others = [self._roots.trusted_root, self._roots.workspace_root, self._roots.codex_home,
                  self._roots.claude_home] + [getattr(self._roots, n) for n in TRUSTED_DIRS]
        if any(o is not None and _overlap(root, o) for o in others):
            raise PathError('claude_start_root_overlap', root)
        return root

    def trusted_root(self):
        """The folder that must carry the sandbox read deny (None for ad-hoc roots, e.g. tests)."""
        return self._roots.trusted_root

    def workspace_root(self):
        return self._roots.workspace_root

    def workspace_dir(self, project_id):
        return self._roots.workspace_root / self._id(project_id, 'project_id')

    def evidence_dir(self, run_id):
        return self._roots.data_dir / 'evidence' / self._id(run_id, 'run_id')

    def verification_dir(self, project_id, verification_id):
        """Trusted verification area (WP-P03-09): candidate export + oracle copy + report, outside the
        workspace root, so the agent's sandbox (write-confined to its workspace, ADR-007) cannot reach it."""
        return self._roots.data_dir / 'verification' / self._id(project_id, 'project_id') /             self._id(verification_id, 'verification_id')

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
