"""WP-P02-04 composition root / DI fitness (AES-001, AES-004; ARCH-R4-01, AR4-03, AR4-04, AR4-09), by AST over
src/mtac plus behaviour of mtac.bootstrap:

- no relative imports (they would bypass the AST import rules) and an acyclic mtac import graph;
- PathManager / ConfigManager are constructed only in the composition root (mtac/bootstrap.py);
- no module-level manager instances, no `global` statements, nothing imports mtac.bootstrap (no service locator);
- the *transitive* import closure of the inner layers (domain, ports, core) reaches no Qt, SQLite, provider,
  engine, infrastructure, shell or platform code (ARCH-R4-01: transitive forbidden imports);
- build_platform gives immutable, independent platforms per root set (scoped, no hidden global state).
"""
import ast
import dataclasses
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SRC = REPO / 'src' / 'mtac'
MANAGERS = {'PathManager', 'ConfigManager', 'SQLiteStore', 'CoreFacade', 'Governor', 'IntegrityGuard',
            'FsTreeHasher', 'JobObjectRunner', 'GitCandidates', 'AIGateway', 'CodexCliProvider', 'TrustedVerifier',
            'ProtectedOracleRunner', 'AttemptRunner'}
ROOT_FACTORIES = MANAGERS | {'build_platform', 'default_roots', 'known_folder'}
COMPOSITION_ROOT = 'mtac.bootstrap'
ENTRY_POINTS = {'mtac.__main__'}             # the process entry is the one module allowed to call the root
INNER = ('mtac.domain', 'mtac.ports', 'mtac.communication', 'mtac.core')
INNER_FORBIDDEN = ('PySide6', 'shiboken6', 'sqlite3', 'mtac.providers', 'mtac.engines', 'mtac.infrastructure',
                   'mtac.shells', 'mtac.platform', 'mtac.application', 'mtac.bootstrap')


def module_name(path, src=SRC):
    rel = path.relative_to(src.parent).with_suffix('')
    parts = list(rel.parts)
    if parts[-1] == '__init__':
        parts.pop()
    return '.'.join(parts)


def scan(src=SRC):
    """{module: (tree, imported mtac module names, relative-import lines, all imported names)}"""
    files = sorted(p for p in src.rglob('*.py') if '__pycache__' not in p.parts)
    known = {module_name(p, src) for p in files}
    out = {}
    for p in files:
        tree = ast.parse(p.read_text(encoding='utf-8'), filename=str(p))
        deps, relative, raw = set(), [], set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    relative.append(node.lineno)
                    continue
                names = [node.module] + ['%s.%s' % (node.module, a.name) for a in node.names]
            else:
                continue
            raw.update(names)
            for n in names:
                while n and n not in known:
                    n = n.rpartition('.')[0]
                if n and n != module_name(p, src):
                    deps.add(n)
        out[module_name(p, src)] = (tree, deps, relative, raw)
    return out


def find_cycle(graph):
    state, stack = {}, []

    def visit(n):
        state[n] = 1
        stack.append(n)
        for d in sorted(graph.get(n, ())):
            if state.get(d) == 1:
                return stack[stack.index(d):] + [d]
            if d not in state:
                c = visit(d)
                if c:
                    return c
        stack.pop()
        state[n] = 2
        return None

    for n in sorted(graph):
        if n not in state:
            c = visit(n)
            if c:
                return c
    return None


def violations(src=SRC):
    mods = scan(src)
    bad = []
    for name, (tree, deps, relative, _) in mods.items():
        bad += [('relative_import', name, line) for line in relative]
        if COMPOSITION_ROOT in deps and name not in ENTRY_POINTS:
            bad.append(('imports_composition_root', name, COMPOSITION_ROOT))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Global, ast.Nonlocal)):
                bad.append(('global_state', name, node.lineno))
            if isinstance(node, ast.Call):
                f = node.func
                called = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
                if called in MANAGERS and name != COMPOSITION_ROOT:
                    bad.append(('manager_constructed_outside_root', name, node.lineno))
        for stmt in tree.body:                               # module level only
            value = stmt.value if isinstance(stmt, (ast.Assign, ast.AnnAssign)) else None
            if isinstance(value, ast.Call):
                f = value.func
                called = f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None
                if called in ROOT_FACTORIES:
                    bad.append(('module_level_instance', name, stmt.lineno))
    cycle = find_cycle({n: m[1] for n, m in mods.items()})
    if cycle:
        bad.append(('import_cycle', ' -> '.join(cycle), None))
    for name in mods:
        if not name.startswith(INNER):
            continue
        seen, todo = set(), [name]
        while todo:                                          # transitive closure over the mtac graph
            n = todo.pop()
            if n in seen or n not in mods:
                continue
            seen.add(n)
            todo += mods[n][1]
        for n in sorted(seen):
            for imp in sorted(mods[n][3]):
                if any(imp == f or imp.startswith(f + '.') for f in INNER_FORBIDDEN):
                    bad.append(('inner_layer_reaches_forbidden', name, '%s via %s' % (imp, n)))
    return bad


class CompositionRootFitness(unittest.TestCase):
    def test_rules_apply_to_real_code(self):                                # control
        mods = scan()
        self.assertIn(COMPOSITION_ROOT, mods)
        self.assertIn('mtac.platform.paths', mods[COMPOSITION_ROOT][1])
        self.assertIn('mtac.domain.common', mods['mtac.platform.paths'][1])   # from-import resolved to module
        self.assertTrue(any(n.startswith(INNER) for n in mods))              # inner-layer rule is not vacuous

    def test_no_violations(self):
        self.assertEqual(violations(), [])

    def test_checker_detects_each_violation_kind(self):                    # negative control
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / 'mtac'
            (src / 'core').mkdir(parents=True)
            (src / 'util').mkdir()
            files = {
                '__init__.py': '',
                'bootstrap.py': 'from mtac.core import a\nPM = None\n',
                'core/__init__.py': '',
                'core/a.py': ('from . import b\nfrom mtac import bootstrap\nfrom mtac.core.b import x\n'
                              'from mtac.platform.paths import PathManager\nPM = PathManager(None)\n'
                              'def f():\n    global PM\n    return ConfigManager(PM)\n'),
                'core/b.py': 'import mtac.core.a\nimport mtac.util.helper\nx = 1\n',
                'util/__init__.py': '',
                'util/helper.py': 'import sqlite3\n',                  # reached by core only transitively
            }
            for rel, text in files.items():
                (src / rel).write_text(text, encoding='utf-8')
            found = violations(src)
            kinds = {v[0] for v in found}
        self.assertIn(('inner_layer_reaches_forbidden', 'mtac.core.b', 'sqlite3 via mtac.util.helper'), found)
        self.assertEqual(kinds, {'relative_import', 'imports_composition_root', 'global_state',
                                 'manager_constructed_outside_root', 'module_level_instance', 'import_cycle',
                                 'inner_layer_reaches_forbidden'})


@unittest.skipUnless(os.name == 'nt', 'Windows target (ADR-026)')
class CompositionRootBehaviour(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(REPO / 'src'))
        self.addCleanup(sys.path.remove, str(REPO / 'src'))
        from mtac import bootstrap
        from mtac.platform.paths import Roots
        self.bootstrap, self.Roots = bootstrap, Roots

    def roots(self, tag):
        base = Path(tempfile.mkdtemp(prefix='mtac di %s ทดสอบ ' % tag))
        self.addCleanup(shutil.rmtree, base, True)
        return self.Roots(app_dir=SRC, config_dir=base / 'config', data_dir=base / 'data', cache_dir=base / 'cache',
                          logs_dir=base / 'logs', temp_dir=base / 'tmp', workspace_root=base / 'ws')

    def test_platforms_are_immutable_and_independent(self):
        a_roots, b_roots = self.roots('a'), self.roots('b')
        b_roots.config_dir.mkdir(parents=True)
        (b_roots.config_dir / 'settings.toml').write_text(
            'schema_version = 1\nrevision = 1\n\n[appearance]\ntheme = "dark"\n', encoding='utf-8')
        a, b = self.bootstrap.build_platform(a_roots), self.bootstrap.build_platform(b_roots)
        self.assertNotEqual(a.settings.appearance.theme, b.settings.appearance.theme)
        self.assertEqual(b.settings.origin('appearance', 'theme'), 'user')
        self.assertNotEqual(a.paths.config_dir(), b.paths.config_dir())
        self.assertEqual(a.config.settings_file.parent, a.paths.config_dir())
        with self.assertRaises(dataclasses.FrozenInstanceError):
            a.paths = b.paths
        with self.assertRaises(dataclasses.FrozenInstanceError):
            a.paths.roots.config_dir = b_roots.config_dir
        with self.assertRaises(AttributeError):
            a.settings.appearance.theme = 'light'                          # typed read-only view (AR4-04)
        self.assertFalse(a_roots.config_dir.exists())                       # bootstrap creates nothing
        again = self.bootstrap.build_platform(a_roots)
        self.assertIsNot(again.paths, a.paths)                              # no cached global instance
        self.assertEqual(again.settings.hash, a.settings.hash)


if __name__ == '__main__':
    unittest.main()
