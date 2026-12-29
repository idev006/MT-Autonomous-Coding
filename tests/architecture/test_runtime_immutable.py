"""ARCH (WP-P07-06): runtime immutability and no self-update (TD-017 rev 2 items 1, 5; R3; blueprint §4.7, §8).

- no product module imports pip, ensurepip or venv (no update path);
- urllib.request and http.client only in the fetcher adapter (there is none today: zero allowed);
- the trusted core never imports the size-only packages (PySide6, shiboken6, pip): only shells may import Qt;
- only the seal module itself names UNSEALED_FOR_TESTS (R3: product entry points never pass it);
- nothing in the product opens files under the application directory for writing (`app_dir()` is read-only).
"""
import ast
import unittest

from tests.architecture.test_imports import SRC, imports_of, layer_of, modules

SEAL_MODULE = 'infrastructure/runtime_seal.py'
FETCHER_ADAPTERS = frozenset()            # no live fetcher adapter in the product yet (research.fetch not offered)


def rel(p):
    return p.relative_to(SRC).as_posix()


class RuntimeImmutable(unittest.TestCase):
    def offenders(self, prefixes, allowed=frozenset(), layers=None):
        bad = []
        for p in modules():
            if rel(p) in allowed or (layers is not None and layer_of(p) not in layers):
                continue
            for name in imports_of(p):
                if any(name == x or name.startswith(x + '.') for x in prefixes):
                    bad.append((rel(p), name))
        return bad

    def test_no_update_path(self):
        self.assertEqual(self.offenders(('pip', 'ensurepip', 'venv')), [])

    def test_no_raw_http_outside_the_fetcher_adapter(self):
        self.assertEqual(self.offenders(('urllib.request', 'http.client'), FETCHER_ADAPTERS), [])

    def test_core_never_imports_size_only_packages(self):
        layers = {'domain', 'ports', 'communication', 'core', 'infrastructure', 'platform', 'engines', 'providers',
                  '<root>'}
        self.assertEqual(self.offenders(('PySide6', 'shiboken6', 'pip'), layers=layers), [])

    def test_only_the_seal_module_names_the_test_seam(self):
        named = sorted(rel(p) for p in modules() if 'UNSEALED_FOR_TESTS' in p.read_text(encoding='utf-8'))
        self.assertEqual(named, [SEAL_MODULE])

    def test_app_dir_is_never_a_write_target(self):
        bad = []
        for p in modules():
            tree = ast.parse(p.read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and \
                        node.func.attr in ('write_text', 'write_bytes', 'mkdir', 'touch', 'unlink', 'rename',
                                           'replace'):
                    src = ast.unparse(node.func.value)
                    if 'app_dir' in src:
                        bad.append((rel(p), src))
        self.assertEqual(bad, [])

    def test_control_the_rules_see_real_code(self):
        self.assertIn(SEAL_MODULE, [rel(p) for p in modules()])
        self.assertTrue(any('sqlite3' in imports_of(p) for p in modules()))


if __name__ == '__main__':
    unittest.main()
