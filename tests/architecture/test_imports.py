"""ARCH-01 (subset, WP-P02-01): static import rules over src/mtac, checked with the AST.

- no module under src/mtac imports lab code (disposable P01 spikes);
- only shells may import Qt (PySide6/shiboken6);
- domain, ports and core import no Qt, SQLite or provider/engine implementations;
- platform does not import application, core or shells (no upward dependency).
"""
import ast
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / 'src' / 'mtac'


def imports_of(path):
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
    return names


def layer_of(path):
    parts = path.relative_to(SRC).parts
    return parts[0] if len(parts) > 1 else '<root>'


def modules():
    return sorted(p for p in SRC.rglob('*.py') if '__pycache__' not in p.parts)


class ImportRules(unittest.TestCase):
    def test_src_exists_and_has_modules(self):                       # control: rules apply to real code
        self.assertTrue(SRC.is_dir())
        self.assertGreaterEqual(len(modules()), 2)

    def check(self, forbidden_for):
        bad = []
        for p in modules():
            layer = layer_of(p)
            for name in imports_of(p):
                for prefix in forbidden_for(layer):
                    if name == prefix or name.startswith(prefix + '.'):
                        bad.append((str(p.relative_to(SRC)), name))
        return bad

    def test_no_lab_imports_anywhere(self):
        self.assertEqual(self.check(lambda layer: ['lab', 'win_job_spike', 'mtcp_pipe_spike', 'poc',
                                                   'codex_live_probe', 'launch_policy']), [])

    def test_qt_only_in_shells(self):
        self.assertEqual(self.check(lambda layer: [] if layer == 'shells' else ['PySide6', 'shiboken6']), [])

    def test_inner_layers_free_of_infrastructure(self):
        inner = {'domain', 'ports', 'communication', 'core'}
        self.assertEqual(self.check(lambda layer: ['sqlite3', 'PySide6', 'mtac.providers', 'mtac.infrastructure',
                                                   'mtac.engines', 'mtac.shells'] if layer in inner else []), [])

    def test_shells_reach_only_ports(self):                         # engine-boundaries.json shell_forbidden
        self.assertTrue(any(layer_of(p) == 'shells' for p in modules()))
        self.assertEqual(self.check(lambda layer: ['mtac.core', 'mtac.infrastructure', 'mtac.platform',
                                                   'mtac.bootstrap', 'mtac.engines', 'mtac.providers',
                                                   'mtac.communication', 'sqlite3', 'subprocess', 'git']
                                    if layer == 'shells' else []), [])

    def test_providers_sit_behind_ports(self):                        # gateway adapters: no core/shell reach
        self.assertTrue(any(layer_of(p) == 'providers' for p in modules()))
        self.assertEqual(self.check(lambda layer: ['mtac.core', 'mtac.shells', 'mtac.infrastructure',
                                                   'mtac.bootstrap', 'mtac.engines', 'sqlite3']
                                    if layer == 'providers' else []), [])

    def test_infrastructure_depends_on_ports_not_core(self):        # adapters sit behind ports
        self.assertEqual(self.check(lambda layer: ['mtac.core', 'mtac.application', 'mtac.shells', 'mtac.engines',
                                                   'mtac.bootstrap'] if layer == 'infrastructure' else []), [])

    def test_engines_import_only_ports_domain_and_stdlib(self):     # TD-005 item 4; engine_forbidden
        import sys
        engines = [p for p in modules() if layer_of(p) == 'engines' or p.parent.parent == SRC / 'engines']
        self.assertTrue(engines)                                     # control: the rule applies to real code
        bad = []
        for p in engines:
            for name in imports_of(p):
                top = name.split('.')[0]
                if top == 'mtac':
                    if not any(name == m or name.startswith(m + '.') for m in ('mtac.ports', 'mtac.domain',
                                                                                'mtac.engines')):
                        bad.append((str(p.relative_to(SRC)), name))
                elif top not in sys.stdlib_module_names or top in ('sqlite3', 'subprocess', 'socket', 'ctypes'):
                    bad.append((str(p.relative_to(SRC)), name))
        self.assertEqual(bad, [])

    def test_only_bootstrap_reads_the_engine_registry(self):         # TD-005 item 5
        readers = sorted(str(p.relative_to(SRC)) for p in modules() if layer_of(p) != 'engines'
                         and any(n == 'mtac.engines' or n.startswith('mtac.engines.') for n in imports_of(p)))
        self.assertEqual(readers, ['bootstrap.py'])

    def test_platform_has_no_upward_dependency(self):
        self.assertEqual(self.check(lambda layer: ['mtac.application', 'mtac.core', 'mtac.shells']
                                    if layer == 'platform' else []), [])

    def test_no_network_client_until_live_egress_is_approved(self):     # WP-P04-04; owner decision 2 (WP-08)
        self.assertEqual(self.check(lambda layer: ['socket', 'ssl', 'http', 'urllib', 'requests', 'httpx', 'aiohttp',
                                                   'urllib3', 'ftplib', 'smtplib', 'websocket', 'websockets']), [])

    def test_sources_compile_without_syntax_warnings(self):
        import warnings
        for p in modules():
            with self.subTest(str(p.relative_to(SRC))), warnings.catch_warnings():
                warnings.simplefilter('error')                      # e.g. invalid escape sequences
                compile(p.read_text(encoding='utf-8'), str(p), 'exec')

    def test_rule_checker_detects_a_violation(self):                 # negative control for the checker
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'x.py'
            f.write_text('import PySide6.QtCore\nfrom lab.p01 import poc\n', encoding='utf-8')
            self.assertEqual(imports_of(f), {'PySide6.QtCore', 'lab.p01'})


if __name__ == '__main__':
    unittest.main()
