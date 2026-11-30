"""Fitness functions for two owner rules (2026-11-30, P02):
1. All paths go through PathManager. Outside mtac/platform/paths.py and winfolders.py, no module may
   use os.environ / os.getenv / os.getcwd / Path.cwd / Path.home / expanduser / expandvars / tempfile,
   or contain hard-coded drive, profile or AppData path literals.
2. Settings have a single source of truth (ConfigManager, blueprint §4.3). Outside
   mtac/platform/config.py, no module may parse configuration (tomllib/configparser) or name the
   settings file; nobody reads environment variables as undocumented overrides.
"""
import ast
import re
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / 'src' / 'mtac'
PATH_AUTHORITIES = {'platform/paths.py', 'platform/winfolders.py'}
CONFIG_AUTHORITY = {'platform/config.py'}
PATH_LITERAL = re.compile(r'^[A-Za-z]:[\\/]|\\Users\\|/Users/|AppData|LOCALAPPDATA|%[A-Z]+%', re.IGNORECASE)


def rel(p):
    return p.relative_to(SRC).as_posix()


def violations(path):
    """(kind, detail) pairs for one module, from its AST."""
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute):
            base = node.value.id if isinstance(node.value, ast.Name) else (
                node.value.attr if isinstance(node.value, ast.Attribute) else None)
            pair = '%s.%s' % (base, node.attr)
            if pair in ('os.environ', 'os.getenv', 'os.getcwd', 'os.getcwdb', 'Path.cwd', 'Path.home',
                        'path.expanduser', 'path.expandvars', 'os.putenv'):
                out.append(('path_or_env', pair))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] + ([node.module] if isinstance(node, ast.ImportFrom) and node.module
                                                    else [])
            for n in names:
                if n and n.split('.')[0] in ('tempfile',):
                    out.append(('path_or_env', 'import ' + n))
                if n and n.split('.')[0] in ('tomllib', 'configparser', 'tomli'):
                    out.append(('config_parse', 'import ' + n))
                if n in ('environ', 'getenv'):
                    out.append(('path_or_env', 'from os import ' + n))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            if PATH_LITERAL.search(node.value):
                out.append(('path_literal', node.value[:60]))
            if 'settings.toml' in node.value:
                out.append(('config_file_literal', node.value[:60]))
    return out


def scan():
    return [(rel(p), k, d) for p in sorted(SRC.rglob('*.py')) if '__pycache__' not in p.parts
            for k, d in violations(p)]


class CentralPathsAndConfig(unittest.TestCase):
    def test_paths_and_env_only_in_path_authority(self):
        bad = [v for v in scan() if v[1] in ('path_or_env', 'path_literal') and v[0] not in PATH_AUTHORITIES]
        self.assertEqual(bad, [])

    def test_no_environment_variables_anywhere(self):            # §4.3: no env vars as hidden overrides
        bad = [v for v in scan() if v[1] == 'path_or_env' and ('environ' in v[2] or 'getenv' in v[2]
                                                               or 'putenv' in v[2])]
        self.assertEqual(bad, [])

    def test_config_parsed_only_by_config_manager(self):
        bad = [v for v in scan() if v[1] in ('config_parse', 'config_file_literal') and v[0] not in CONFIG_AUTHORITY]
        self.assertEqual(bad, [])

    def test_checker_detects_each_violation_kind(self):           # negative control
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'bad.py'
            f.write_text('import os, tempfile, tomllib\nfrom pathlib import Path\n'
                         'a = os.environ["X"]\nb = Path.home()\nc = os.getcwd()\n'
                         'd = "C:\\\\data"\ne = "settings.toml"\nf = os.path.expanduser("~")\n', encoding='utf-8')
            kinds = {k for k, _ in violations(f)}
            self.assertEqual(kinds, {'path_or_env', 'path_literal', 'config_parse', 'config_file_literal'})
            details = {dd for _, dd in violations(f)}
            for want in ('os.environ', 'Path.home', 'os.getcwd', 'path.expanduser', 'import tempfile'):
                self.assertIn(want, details)


if __name__ == '__main__':
    unittest.main()
