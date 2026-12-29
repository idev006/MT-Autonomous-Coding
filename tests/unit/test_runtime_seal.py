"""WP-P07-06: runtime seal (TD-017 rev 2 + R1, R3, R4; SEC-T11; blueprint §8 "active runtime immutable").
Real checker over temporary roots; synthetic files only.

Oracles: an intact seal passes; a planted .pyc or .pth, a changed, removed or added file and a missing seal are each
findings; size-only packages still catch added, removed and resized files; `.pth` and loose site-root files are always
hashed; the seal carries labels and relative paths, never an absolute path.
"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from mtac.domain.common import DomainError
from mtac.domain.seal import MODIFIED, UNSEALED, RuntimeSeal, SealEntry, compare, size_only
from mtac.infrastructure.runtime_seal import (SEAL_FILE, UNSEALED_FOR_TESTS, PassingSealChecker, RuntimeSealChecker,
                                              interpreter_roots, make_checker, observe, seal_runtime)


class Roots:
    def __init__(self, test):
        self.base = Path(tempfile.mkdtemp(prefix='mtac seal ทดสอบ '))
        test.addCleanup(shutil.rmtree, self.base, True)
        self.app, self.site, self.std, self.exe = (self.base / n for n in ('app', 'site', 'std', 'exe'))
        self.write(self.app / 'core.py', 'x = 1\n')
        self.write(self.site / 'jsonschema' / '__init__.py', 'y = 2\n')
        self.write(self.site / 'PySide6' / 'QtCore.pyd', 'q' * 100)
        self.write(self.site / 'mtac-src.pth', 'src\n')
        self.write(self.std / 'os.py', 'import sys\n')
        self.write(self.std / 'site-packages' / 'other.py', 'not on path\n')
        self.write(self.exe / 'python.exe', 'MZ')
        self.write(self.exe / 'Lib' / 'not-exe-root.py', 'nested: not part of EXE')
        self.trusted = self.base / 'trusted'
        self.roots = (('APP', self.app, True, ()), ('SITE', self.site, True, ()),
                      ('STDLIB', self.std, True, (self.std / 'site-packages',)), ('EXE', self.exe, False, ()))

    @staticmethod
    def write(p, text):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding='utf-8')

    def checker(self):
        return RuntimeSealChecker(self.trusted, self.roots)


class SealTests(unittest.TestCase):
    def setUp(self):
        self.r = Roots(self)

    def sealed(self):
        seal = seal_runtime(self.r.trusted, self.r.roots)
        return seal, self.r.checker()

    def test_no_seal_is_unsealed(self):
        self.assertEqual(self.r.checker().check().reason, UNSEALED)
        self.assertIsNone(self.r.checker().seal_hash())

    def test_intact_seal_passes_and_carries_no_absolute_path(self):
        seal, chk = self.sealed()
        res = chk.check()
        self.assertTrue(res.ok)
        self.assertEqual((res.seal_hash, chk.seal_hash()), (seal.seal_hash, seal.seal_hash))
        text = (self.r.trusted / SEAL_FILE).read_text(encoding='ascii')
        self.assertNotIn(str(self.r.base.name), text)
        self.assertNotIn(':\\\\', text)
        rels = {(e.label, e.rel) for e in seal.entries}
        self.assertIn(('EXE', 'exe/python.exe'), rels)
        self.assertNotIn(('STDLIB', 'site-packages/other.py'), rels)                # excluded base site
        self.assertFalse(any('not-exe-root' in r for _, r in rels))                  # EXE is not recursive

    def assertFinding(self, mutate, **counts):
        self.sealed()
        mutate()
        res = self.r.checker().check()
        self.assertEqual(res.reason, MODIFIED)
        for k, v in counts.items():
            self.assertEqual(getattr(res, k), v, k)

    def test_planted_pyc_is_extra(self):
        self.assertFinding(lambda: self.r.write(self.r.std / '__pycache__' / 'os.cpython-313.pyc', 'evil'), extra=1)

    def test_planted_pth_is_extra(self):
        self.assertFinding(lambda: self.r.write(self.r.site / 'zz-evil.pth', 'import os'), extra=1)

    def test_changed_app_file(self):
        self.assertFinding(lambda: self.r.write(self.r.app / 'core.py', 'x = 2\n'), changed=1)

    def test_same_size_edit_is_still_changed(self):
        self.assertFinding(lambda: self.r.write(self.r.std / 'os.py', 'import os\n\n'[:11]), changed=1)

    def test_removed_file_is_missing(self):
        self.assertFinding(lambda: (self.r.app / 'core.py').unlink(), missing=1)

    def test_edited_pth_is_changed(self):                                          # R4: always hashed
        self.assertFinding(lambda: self.r.write(self.r.site / 'mtac-src.pth', 'evl\n'), changed=1)

    def test_size_only_package_catches_resize_and_add(self):
        self.assertFinding(lambda: self.r.write(self.r.site / 'PySide6' / 'QtCore.pyd', 'q' * 101), changed=1)
        self.assertFinding(lambda: self.r.write(self.r.site / 'PySide6' / 'extra.py', 'x'), extra=1)

    def test_size_only_same_size_edit_is_the_documented_limit(self):
        self.sealed()
        self.r.write(self.r.site / 'PySide6' / 'QtCore.pyd', 'z' * 100)
        self.assertTrue(self.r.checker().check().ok)                               # TD-017 item 1: by design

    def test_new_exe_is_extra(self):
        self.assertFinding(lambda: self.r.write(self.r.exe / 'python313.dll', 'MZ'), extra=1)

    def test_tampered_seal_file_is_unsealed_and_rewrite_changes_the_hash(self):
        seal, chk = self.sealed()
        path = self.r.trusted / SEAL_FILE
        path.write_text('{not json', encoding='ascii')
        self.assertEqual(chk.check().reason, UNSEALED)
        self.r.write(self.r.app / 'core.py', 'x = 3\n')
        again = seal_runtime(self.r.trusted, self.r.roots)                         # C-3: a rewrite is possible ...
        self.assertTrue(chk.check().ok)
        self.assertNotEqual(again.seal_hash, seal.seal_hash)                      # ... but the owner's hash differs

    def test_seal_needs_a_trusted_root(self):
        from mtac.ports.messages import ContractError
        with self.assertRaises(ContractError):
            seal_runtime(None, self.r.roots)
        self.assertEqual(RuntimeSealChecker(None, self.r.roots).check().reason, UNSEALED)


class SealModel(unittest.TestCase):
    def test_size_only_rules(self):
        self.assertTrue(size_only('SITE', 'PySide6/QtCore.pyd'))
        self.assertTrue(size_only('SITE', 'pip/__init__.py'))
        self.assertTrue(size_only('SITE', 'pip-25.1.dist-info/RECORD'))
        self.assertFalse(size_only('SITE', 'PySide6.pth'))                       # root files always hashed (R4)
        self.assertFalse(size_only('SITE', 'jsonschema/__init__.py'))
        self.assertFalse(size_only('STDLIB', 'pip/x.py'))

    def test_entries_must_be_relative_labelled_and_sorted(self):
        for bad in (('X', 'a', 1, None), ('APP', '/abs', 1, None), ('APP', 'C:/x', 1, None),
                    ('APP', 'a\\b', 1, None), ('APP', 'a', -1, None)):
            with self.subTest(bad=bad), self.assertRaises(DomainError):
                SealEntry(*bad)
        a, b = SealEntry('APP', 'a', 1, 'f' * 64), SealEntry('APP', 'b', 1, 'f' * 64)
        with self.assertRaises(DomainError):
            RuntimeSeal('3.13.5', (b, a))
        self.assertEqual(RuntimeSeal.from_json(RuntimeSeal('3.13.5', (a, b)).to_json()).entries, (a, b))
        with self.assertRaises(DomainError):
            RuntimeSeal.from_json(json.dumps({'version': 9}))

    def test_compare_counts(self):
        a, b, c = (SealEntry('APP', n, 1, 'f' * 64) for n in 'abc')
        seal = RuntimeSeal('3', (a, b))
        res = compare(seal, (SealEntry('APP', 'a', 2, 'f' * 64), c))
        self.assertEqual((res.reason, res.changed, res.missing, res.extra), (MODIFIED, 1, 1, 1))


class Composition(unittest.TestCase):
    def test_make_checker(self):                                                   # R3
        self.assertIsInstance(make_checker(UNSEALED_FOR_TESTS, None), PassingSealChecker)
        self.assertIsInstance(make_checker(None, None), RuntimeSealChecker)
        fake = PassingSealChecker()
        self.assertIs(make_checker(fake, None), fake)

    def test_interpreter_roots_are_labelled(self):
        labels = {r[0] for r in interpreter_roots()}
        self.assertTrue({'APP', 'SITE', 'STDLIB', 'EXE'} <= labels)


if __name__ == '__main__':
    unittest.main()
