"""ConfigManager — the single source of truth for settings (blueprint §4.3, AES-003).

- SCHEMA below is the *only* place a setting, its type, default, limits and security ceiling exist.
- Layers merge deterministically per field: packaged defaults < user preferences (settings file)
  < approved project overrides < explicitly allowed run overrides. Hard security ceilings dominate:
  a layer that tries to cross one is rejected, never silently coerced.
- Unknown keys and wrong types are rejected; the origin of every effective value is recorded.
- The settings file lives only in PathManager.config_dir(); writes are atomic (temp + replace)
  with revision CAS, a lock, and a backup; failed migration keeps the last known good file.
- Credentials are never stored here (unknown keys are rejected and values are never echoed).
- Snapshots are immutable and hashable (frozen run contract); edits produce a new snapshot.
No module other than this one parses configuration or reads environment variables.
"""
import contextlib
import hashlib
import json
import msvcrt
import os
import time
import tomllib
from dataclasses import dataclass
from types import MappingProxyType

from mtac.platform.paths import PathError, PathManager

SCHEMA_VERSION = 1


@dataclass(frozen=True)
class Field:
    type: type
    default: object
    choices: tuple = ()
    minimum: int = None
    maximum: int = None
    ceiling: object = None          # hard security value: any other value is rejected in every layer
    live: bool = False              # may change during a run (UI-only, harmless)
    run_override: bool = False      # may be set by an explicit run override


SCHEMA = {
    'appearance': {
        'locale': Field(str, 'th-TH', choices=('th-TH', 'en-US'), live=True),
        'theme': Field(str, 'system', choices=('system', 'light', 'dark'), live=True),
        'numeral_system': Field(str, 'latn', ceiling='latn', live=True),        # ASCII digits (AES-011)
        'ui_font': Field(str, 'Leelawadee UI', live=True),                      # ADR-013 / STARTUP evidence
    },
    'paths': {
        'workspace_root': Field(str, ''),       # '' = approved default under PathManager, never CWD
    },
    'ai': {
        'provider': Field(str, 'codex', choices=('codex',)),                   # ADR-003
        'model_selection': Field(str, 'auto'),
        'reasoning_preference': Field(str, 'high', choices=('low', 'medium', 'high'), run_override=True),
        'auto_paid_fallback': Field(bool, False, ceiling=False),               # ADR-017 / MAC-APP-007
    },
    'execution': {
        'max_workers': Field(int, 1, minimum=1, maximum=1),                    # ADR-015 single worker
        'max_attempts_per_task': Field(int, 3, minimum=1, maximum=3, run_override=True),
        'max_runtime_seconds': Field(int, 28800, minimum=60, maximum=28800, run_override=True),
        'cancel_deadline_seconds': Field(int, 5, minimum=1, maximum=5),        # ADR-027
    },
    'resources': {
        'core_memory_budget_mb': Field(int, 300, minimum=64, maximum=300),     # AES-009
        'memory_reserve_mb': Field(int, 1536, minimum=1536, maximum=65536),    # AES-009
    },
    'security': {
        'workspace_network_access': Field(bool, False, ceiling=False),
        'auto_merge': Field(bool, False, ceiling=False),
        'production_deploy': Field(bool, False, ceiling=False),
        'unattended_runs': Field(bool, False, ceiling=False),                  # ADR-007 / MAC-APP-008
        'audit_burst': Field(int, 60, minimum=1, maximum=600),                 # TD-014: audit rows/principal/min
    },
    'quality': {
        'require_test_evidence': Field(bool, True, ceiling=True),
        'require_independent_review': Field(bool, True, ceiling=True),
    },
}

# Schema migrations: {from_version: function(dict) -> dict}. Version 1 is the first schema.
MIGRATIONS = {}


class ConfigError(ValueError):
    def __init__(self, reason, key=None):
        super().__init__(reason + (' (%s)' % key if key else ''))   # values are never echoed
        self.reason, self.key = reason, key


class ConfigConflict(ConfigError):
    pass


class Section:
    """Read-only typed view of one section."""

    def __init__(self, values):
        object.__setattr__(self, '_v', MappingProxyType(dict(values)))

    def __getattr__(self, name):
        try:
            return self._v[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name, value):
        raise AttributeError('settings are read-only')


class Snapshot:
    """Immutable effective settings for one scope, with per-value origin and a content hash."""

    def __init__(self, values, origins, revision):
        self._values = MappingProxyType({s: MappingProxyType(dict(v)) for s, v in values.items()})
        self._origins = MappingProxyType(dict(origins))
        self.revision = revision
        canonical = json.dumps({s: dict(v) for s, v in values.items()}, sort_keys=True, separators=(',', ':'))
        self.hash = hashlib.sha256(canonical.encode()).hexdigest()
        for s, v in values.items():
            object.__setattr__(self, s, Section(v))

    def origin(self, section, key):
        return self._origins['%s.%s' % (section, key)]

    def get(self, section, key):
        return self._values[section][key]

    def as_dict(self):
        return {s: dict(v) for s, v in self._values.items()}


def _validate_value(section, key, value):
    spec = SCHEMA[section][key]
    if type(value) is not spec.type:                    # strict: bool is not int, int is not str
        raise ConfigError('wrong_type', '%s.%s' % (section, key))
    if spec.ceiling is not None and value != spec.ceiling:
        raise ConfigError('security_ceiling', '%s.%s' % (section, key))
    if spec.choices and value not in spec.choices:
        raise ConfigError('invalid_choice', '%s.%s' % (section, key))
    if spec.minimum is not None and value < spec.minimum or spec.maximum is not None and value > spec.maximum:
        raise ConfigError('out_of_range', '%s.%s' % (section, key))
    if (section, key) == ('paths', 'workspace_root') and value:
        try:
            PathManager.check_root_text(value)
        except PathError as exc:
            raise ConfigError('invalid_path:' + exc.reason, 'paths.workspace_root') from None


def _validate_layer(layer, name, allow_only_run=False):
    if not isinstance(layer, dict):
        raise ConfigError('layer_not_a_table', name)
    for section, values in layer.items():
        if section == 'schema_version' or section == 'revision':
            continue
        if section not in SCHEMA:
            raise ConfigError('unknown_section', section)
        if not isinstance(values, dict):
            raise ConfigError('section_not_a_table', section)
        for key, value in values.items():
            if key not in SCHEMA[section]:
                raise ConfigError('unknown_key', '%s.%s' % (section, key))
            if allow_only_run and not SCHEMA[section][key].run_override:
                raise ConfigError('not_run_overridable', '%s.%s' % (section, key))
            _validate_value(section, key, value)


def _dump_toml(data):
    """Minimal writer for this schema: top-level ints, tables of str/int/bool."""
    def scalar(v):
        if isinstance(v, bool):
            return 'true' if v else 'false'
        if isinstance(v, int):
            return str(v)
        return json.dumps(v, ensure_ascii=False)        # JSON string escaping is valid TOML basic string
    lines = ['schema_version = %d' % data['schema_version'], 'revision = %d' % data['revision']]
    for section, values in data.items():
        if isinstance(values, dict) and values:
            lines.append('')
            lines.append('[%s]' % section)
            lines += ['%s = %s' % (k, scalar(v)) for k, v in values.items()]
    return '\n'.join(lines) + '\n'


class ConfigManager:
    def __init__(self, paths: PathManager, lock_timeout_s=5.0):
        self._paths, self._lock_timeout = paths, lock_timeout_s

    @property
    def settings_file(self):
        """The one settings file location: inside PathManager.config_dir() (config SSOT, §4.3)."""
        return self._paths.config_dir() / 'settings.toml'

    # --- reading ---
    def _read_user_layer(self):
        f = self.settings_file
        if not f.exists():
            return {'schema_version': SCHEMA_VERSION, 'revision': 0}
        try:
            data = tomllib.loads(f.read_text(encoding='utf-8'))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError):
            raise ConfigError('malformed_settings_file') from None
        version = data.get('schema_version')
        if not isinstance(version, int) or version > SCHEMA_VERSION or version < 1:
            raise ConfigError('unsupported_schema_version')
        while version < SCHEMA_VERSION:
            try:
                data = MIGRATIONS[version](dict(data))
            except Exception:                            # noqa: BLE001 - failed migration keeps file as is
                raise ConfigError('migration_failed', 'v%d' % version) from None
            version = data['schema_version']
        if not isinstance(data.get('revision', 0), int):
            raise ConfigError('wrong_type', 'revision')
        return data

    def load(self, project_layer=None, run_layer=None):
        """Merge defaults < user < project < run into one immutable Snapshot."""
        user = self._read_user_layer()
        _validate_layer(user, 'user')
        layers = [('user', user)]
        if project_layer is not None:
            _validate_layer(project_layer, 'project')
            layers.append(('project', project_layer))
        if run_layer is not None:
            _validate_layer(run_layer, 'run', allow_only_run=True)
            layers.append(('run', run_layer))
        values = {s: {k: spec.default for k, spec in fields.items()} for s, fields in SCHEMA.items()}
        origins = {'%s.%s' % (s, k): 'default' for s, fields in SCHEMA.items() for k in fields}
        for name, layer in layers:
            for section, kv in layer.items():
                if isinstance(kv, dict):
                    for k, v in kv.items():
                        values[section][k] = v
                        origins['%s.%s' % (section, k)] = name
        return Snapshot(values, origins, user.get('revision', 0))

    # --- writing (user preferences only) ---
    @contextlib.contextmanager
    def _lock(self):
        self._paths.config_dir().mkdir(parents=True, exist_ok=True)
        lock_path = self.settings_file.with_name('settings.lock')
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        deadline = time.monotonic() + self._lock_timeout
        try:
            while True:
                try:
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() > deadline:
                        raise ConfigConflict('lock_timeout') from None
                    time.sleep(0.02)
            yield
        finally:
            try:
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            os.close(fd)

    def update(self, changes, expected_revision):
        """Apply validated user-preference changes atomically if the revision still matches (CAS)."""
        with self._lock():
            current = self._read_user_layer()
            if current.get('revision', 0) != expected_revision:
                raise ConfigConflict('stale_revision')
            _validate_layer(changes, 'user change')
            new = {k: (dict(v) if isinstance(v, dict) else v) for k, v in current.items()}
            for section, kv in changes.items():
                new.setdefault(section, {}).update(kv)
            new['schema_version'], new['revision'] = SCHEMA_VERSION, expected_revision + 1
            _validate_layer(new, 'user')
            target = self.settings_file
            tmp = target.with_name('settings.toml.tmp')
            tmp.write_text(_dump_toml(new), encoding='utf-8')
            tomllib.loads(tmp.read_text(encoding='utf-8'))            # never install an unreadable file
            if target.exists():
                bak = target.with_name('settings.toml.bak')
                bak.write_bytes(target.read_bytes())
            os.replace(tmp, target)
            return self.load()

    @staticmethod
    def live_changes_allowed(old: Snapshot, new: Snapshot):
        """True if every difference between two snapshots is in a field marked live (safe mid-run)."""
        for s, fields in SCHEMA.items():
            for k, spec in fields.items():
                if old.get(s, k) != new.get(s, k) and not spec.live:
                    return False
        return True
