"""CFG-01..05 (WP-P02-03) for mtac.platform.config, plus the PATH-06 bootstrap order.
Temporary roots only; the real LocalAppData is never written."""
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'src'))

WINDOWS = os.name == 'nt'
if WINDOWS:
    from mtac import bootstrap
    from mtac.platform import config as cfgmod
    from mtac.platform.config import ConfigConflict, ConfigError, ConfigManager
    from mtac.platform.paths import PathManager, Roots

SECRET = 'sk-THIS-MUST-NEVER-APPEAR'


def make_roots(base):
    return Roots(app_dir=ROOT / 'src' / 'mtac', config_dir=base / 'config', data_dir=base / 'data',
                 cache_dir=base / 'cache', logs_dir=base / 'logs', temp_dir=base / 'tmp',
                 workspace_root=base / 'workspaces')


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='mtac cfg ทดสอบ '))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.pm = PathManager(make_roots(self.tmp))
        self.pm.ensure_directories()
        self.cm = ConfigManager(self.pm)

    def write(self, text):
        self.cm.settings_file.write_text(text, encoding='utf-8')

    def reason(self, fn, *a, **kw):
        with self.assertRaises(ConfigError) as cm:
            fn(*a, **kw)
        self.assertNotIn(SECRET, str(cm.exception))
        return cm.exception.reason

    # --- CFG-01 precedence and origin ---
    def test_defaults_when_no_file(self):
        s = self.cm.load()
        self.assertEqual(s.appearance.locale, 'th-TH')
        self.assertEqual(s.execution.max_workers, 1)
        self.assertEqual(s.origin('ai', 'provider'), 'default')
        self.assertEqual(s.revision, 0)
        self.assertFalse(self.cm.settings_file.exists())           # loading never creates files

    def test_precedence_default_user_project_run(self):
        self.write('schema_version = 1\nrevision = 4\n[appearance]\ntheme = "dark"\n'
                   '[ai]\nreasoning_preference = "medium"\n[execution]\nmax_attempts_per_task = 3\n')
        s = self.cm.load(project_layer={'ai': {'reasoning_preference': 'low'}},
                         run_layer={'execution': {'max_attempts_per_task': 2}})
        self.assertEqual((s.appearance.theme, s.origin('appearance', 'theme')), ('dark', 'user'))
        self.assertEqual((s.ai.reasoning_preference, s.origin('ai', 'reasoning_preference')), ('low', 'project'))
        self.assertEqual((s.execution.max_attempts_per_task, s.origin('execution', 'max_attempts_per_task')),
                         (2, 'run'))
        self.assertEqual(s.origin('appearance', 'locale'), 'default')
        self.assertEqual(s.revision, 4)

    def test_merge_is_deterministic(self):
        self.write('schema_version = 1\n[appearance]\ntheme = "light"\n')
        a = self.cm.load(project_layer={'ai': {'reasoning_preference': 'low'}})
        b = ConfigManager(self.pm).load(project_layer={'ai': {'reasoning_preference': 'low'}})
        self.assertEqual(a.hash, b.hash)
        self.assertNotEqual(a.hash, self.cm.load().hash)

    # --- CFG-02 malformed, strict types, migration rollback ---
    def test_malformed_and_invalid_files_rejected(self):
        cases = {
            'schema_version = 1\n[appearance\n': 'malformed_settings_file',
            '[appearance]\ntheme = "dark"\n': 'unsupported_schema_version',
            'schema_version = 99\n': 'unsupported_schema_version',
            'schema_version = 1\n[bogus]\nx = 1\n': 'unknown_section',
            'schema_version = 1\n[appearance]\ncolour = "red"\n': 'unknown_key',
            'schema_version = 1\n[execution]\nmax_attempts_per_task = "3"\n': 'wrong_type',
            'schema_version = 1\n[execution]\nmax_attempts_per_task = true\n': 'wrong_type',   # bool is not int
            'schema_version = 1\n[execution]\nmax_attempts_per_task = 9\n': 'out_of_range',
            'schema_version = 1\n[appearance]\ntheme = "neon"\n': 'invalid_choice',
            'schema_version = 1\nappearance = 3\n': 'section_not_a_table',
        }
        for text, want in cases.items():
            with self.subTest(want=want, text=text):
                self.write(text)
                self.assertEqual(self.reason(self.cm.load), want)

    def test_failed_migration_keeps_last_known_good(self):
        good = 'schema_version = 1\nrevision = 2\n[appearance]\ntheme = "dark"\n'
        self.write(good)
        orig_version, orig_migrations = cfgmod.SCHEMA_VERSION, dict(cfgmod.MIGRATIONS)
        self.addCleanup(setattr, cfgmod, 'SCHEMA_VERSION', orig_version)
        self.addCleanup(setattr, cfgmod, 'MIGRATIONS', orig_migrations)
        cfgmod.SCHEMA_VERSION = 2
        cfgmod.MIGRATIONS = {1: lambda d: (_ for _ in ()).throw(RuntimeError('boom'))}
        self.assertEqual(self.reason(self.cm.load), 'migration_failed')
        self.assertEqual(self.reason(self.cm.update, {'appearance': {'theme': 'light'}}, 2), 'migration_failed')
        self.assertEqual(self.cm.settings_file.read_text(encoding='utf-8'), good)    # untouched

    def test_successful_migration(self):
        self.write('schema_version = 1\n[appearance]\ntheme = "dark"\n')
        orig_version, orig_migrations = cfgmod.SCHEMA_VERSION, dict(cfgmod.MIGRATIONS)
        self.addCleanup(setattr, cfgmod, 'SCHEMA_VERSION', orig_version)
        self.addCleanup(setattr, cfgmod, 'MIGRATIONS', orig_migrations)
        cfgmod.SCHEMA_VERSION = 2
        cfgmod.MIGRATIONS = {1: lambda d: {**d, 'schema_version': 2}}
        self.assertEqual(self.cm.load().appearance.theme, 'dark')

    # --- CFG-03 concurrent update ---
    def test_cas_rejects_stale_revision(self):
        other = ConfigManager(self.pm)
        self.cm.update({'appearance': {'theme': 'dark'}}, expected_revision=0)
        with self.assertRaises(ConfigConflict):
            other.update({'appearance': {'theme': 'light'}}, expected_revision=0)
        s = self.cm.load()
        self.assertEqual((s.appearance.theme, s.revision), ('dark', 1))

    def test_concurrent_writers_lose_no_update(self):
        n_threads, per_thread, errors = 4, 5, []

        def worker(i):
            cm = ConfigManager(self.pm, lock_timeout_s=30)
            done = 0
            while done < per_thread:
                rev = cm.load().revision
                try:
                    cm.update({'appearance': {'theme': ('dark', 'light')[(i + done) % 2]}}, rev)
                    done += 1
                except ConfigConflict:
                    continue
                except Exception as exc:                    # noqa: BLE001 - recorded, fails the test
                    errors.append(exc)
                    return
        threads = [threading.Thread(target=worker, args=(i,)) for i in range(n_threads)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        self.assertEqual(errors, [])
        self.assertEqual(self.cm.load().revision, n_threads * per_thread)
        self.assertFalse(self.cm.settings_file.with_name('settings.toml.tmp').exists())
        self.assertTrue(self.cm.settings_file.with_name('settings.toml.bak').exists())

    def test_lock_timeout_is_a_conflict(self):
        holder, release = ConfigManager(self.pm), threading.Event()
        entered = threading.Event()

        def hold():
            with holder._lock():
                entered.set()
                release.wait(10)
        t = threading.Thread(target=hold)
        t.start()
        self.assertTrue(entered.wait(5))
        try:
            with self.assertRaises(ConfigConflict) as cm:
                ConfigManager(self.pm, lock_timeout_s=0.2).update({'appearance': {'theme': 'dark'}}, 0)
            self.assertEqual(cm.exception.reason, 'lock_timeout')
        finally:
            release.set()
            t.join(10)

    def test_update_round_trips_unicode_and_writes_backup(self):
        self.write('schema_version = 1\n[paths]\nworkspace_root = ""\n')
        target = str(self.tmp / "งาน 'q' ws")          # backslashes, Thai, quote: TOML escaping round trip
        s = self.cm.update({'paths': {'workspace_root': target}}, 0)
        self.assertEqual(s.paths.workspace_root, target)
        self.assertEqual(self.cm.load().paths.workspace_root, target)
        self.assertIn('workspace_root = ""', self.cm.settings_file.with_name('settings.toml.bak')
                      .read_text(encoding='utf-8'))

    # --- CFG-04 frozen run contract ---
    def test_snapshot_is_immutable_and_hash_frozen(self):
        s = self.cm.load()
        h = s.hash
        with self.assertRaises(AttributeError):
            s.appearance.theme = 'dark'
        with self.assertRaises(TypeError):
            s._values['appearance']['theme'] = 'dark'
        self.cm.update({'appearance': {'theme': 'dark'}}, 0)
        self.assertEqual((s.appearance.theme, s.hash), ('system', h))        # old snapshot unchanged
        self.assertNotEqual(self.cm.load().hash, h)

    def test_only_live_fields_may_change_mid_run(self):
        base = self.cm.load()
        theme = self.cm.update({'appearance': {'theme': 'dark'}}, 0)
        self.assertTrue(ConfigManager.live_changes_allowed(base, theme))
        attempts = self.cm.update({'execution': {'max_attempts_per_task': 2}}, 1)
        self.assertFalse(ConfigManager.live_changes_allowed(theme, attempts))

    # --- CFG-05 credentials and policy overrides ---
    def test_credentials_rejected_and_never_echoed(self):
        self.write('schema_version = 1\n[ai]\napi_key = "%s"\n' % SECRET)
        self.assertEqual(self.reason(self.cm.load), 'unknown_key')
        self.write('schema_version = 1\n')
        self.assertEqual(self.reason(self.cm.update, {'ai': {'token': SECRET}}, 0), 'unknown_key')
        self.assertEqual(self.reason(self.cm.update, {'ai': {'model_selection': 7}}, 0), 'wrong_type')
        self.assertNotIn(SECRET, self.cm.settings_file.read_text(encoding='utf-8'))

    def test_security_ceilings_hold_in_every_layer(self):
        for section, key, bad in (('security', 'auto_merge', True), ('security', 'production_deploy', True),
                                  ('security', 'workspace_network_access', True),
                                  ('security', 'unattended_runs', True), ('ai', 'auto_paid_fallback', True),
                                  ('quality', 'require_test_evidence', False),
                                  ('quality', 'require_independent_review', False)):
            with self.subTest(key=key):
                layer = {section: {key: bad}}
                self.assertEqual(self.reason(self.cm.load, project_layer=layer), 'security_ceiling')
                self.assertEqual(self.reason(self.cm.update, layer, 0), 'security_ceiling')
                self.write('schema_version = 1\n[%s]\n%s = %s\n' % (section, key, str(bad).lower()))
                self.assertEqual(self.reason(self.cm.load), 'security_ceiling')
                self.cm.settings_file.unlink()

    def test_run_layer_limited_to_run_overridable_fields(self):
        self.assertEqual(self.reason(self.cm.load, run_layer={'execution': {'max_workers': 1}}),
                         'not_run_overridable')
        self.assertEqual(self.reason(self.cm.load, run_layer={'paths': {'workspace_root': str(self.tmp)}}),
                         'not_run_overridable')
        self.assertEqual(self.reason(self.cm.load, run_layer={'execution': {'max_runtime_seconds': 99999}}),
                         'out_of_range')

    def test_workspace_root_validated_by_path_policy(self):
        for bad in (r'\\server\share\ws', 'relative\\ws', str(self.tmp / '..' / 'x'), str(self.tmp / 'a:b')):
            with self.subTest(bad=bad):
                self.assertTrue(self.reason(self.cm.update, {'paths': {'workspace_root': bad}}, 0)
                                .startswith('invalid_path:'))


@unittest.skipUnless(WINDOWS, 'Windows target (ADR-026)')
class BootstrapOrderTests(unittest.TestCase):                             # PATH-06
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='mtac boot '))
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_default_workspace_without_settings(self):
        p = bootstrap.build_platform(make_roots(self.tmp))
        self.assertEqual(p.paths.roots.workspace_root, self.tmp / 'workspaces')
        self.assertEqual(p.settings.origin('paths', 'workspace_root'), 'default')

    def test_workspace_root_from_settings_reaches_path_manager(self):
        roots = make_roots(self.tmp)
        PathManager(roots).ensure_directories()
        ws = self.tmp / 'chosen ws'
        ConfigManager(PathManager(roots)).update({'paths': {'workspace_root': str(ws)}}, 0)
        p = bootstrap.build_platform(roots)
        self.assertEqual(p.paths.workspace_dir('demo'), ws / 'demo')
        self.assertEqual(p.config.settings_file, roots.config_dir / 'settings.toml')
        self.assertEqual(p.settings.origin('paths', 'workspace_root'), 'user')


if __name__ == '__main__':
    unittest.main()
