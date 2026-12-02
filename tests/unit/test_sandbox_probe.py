"""Sandbox read isolation checks (WP-P03-10, L5-3 finding): icacls parsing and probe classification are pure; the
ACL read itself is exercised on a temporary folder (read-only, never modified)."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))

from mtac.infrastructure.sandbox_probe import classify, parse_deny, sandbox_read_denied   # noqa: E402

GROUP = 'BLACK\\CodexSandboxUsers'


class ParseDenyTests(unittest.TestCase):
    def test_explicit_inheritable_deny_read_on_the_folder(self):
        self.assertTrue(parse_deny('C:\\x\\p03-trusted %s:(OI)(CI)(DENY)(R)\n  NT AUTHORITY\\SYSTEM:(F)' % GROUP))

    def test_inherited_deny_on_a_child(self):
        self.assertTrue(parse_deny('C:\\x\\p03-trusted\\a %s:(I)(OI)(CI)(DENY)(R)' % GROUP))

    def test_deny_with_wider_rights_counts(self):
        self.assertTrue(parse_deny('X %s:(OI)(CI)(DENY)(F)' % GROUP))
        self.assertTrue(parse_deny('X %s:(OI)(CI)(DENY)(GR,GE)' % GROUP))

    def test_allow_only_is_not_a_deny(self):                       # the L5-3 state
        self.assertFalse(parse_deny('X %s:(I)(OI)(CI)(RX)' % GROUP))

    def test_deny_write_only_is_not_a_read_deny(self):
        self.assertFalse(parse_deny('X %s:(OI)(CI)(DENY)(W)' % GROUP))

    def test_deny_that_does_not_reach_files_and_folders(self):
        self.assertFalse(parse_deny('X %s:(DENY)(R)' % GROUP))        # this object only: new files not covered
        self.assertFalse(parse_deny('X %s:(CI)(DENY)(R)' % GROUP))

    def test_inherit_only_deny_does_not_cover_the_object(self):
        self.assertFalse(parse_deny('X %s:(OI)(CI)(IO)(DENY)(R)' % GROUP))

    def test_another_group_is_ignored(self):
        self.assertFalse(parse_deny('X BLACK\\Users:(OI)(CI)(DENY)(R)'))
        self.assertFalse(parse_deny(''))


class ClassifyTests(unittest.TestCase):
    def test_isolated_needs_control_read_and_target_access_denied(self):
        r = classify('CONTROL READ\nTARGET DENIED UnauthorizedAccessException\nDONE\n', 0)
        self.assertEqual(r.verdict, 'ISOLATED')

    def test_readable(self):                                        # the L5-3 / F: probe result
        self.assertEqual(classify('CONTROL READ\nTARGET READ\nDONE\n', 0).verdict, 'READABLE')

    def test_not_found_proves_nothing(self):                        # e.g. a virtualized path invisible to the sandbox
        self.assertEqual(classify('CONTROL READ\nTARGET DENIED FileNotFoundException\nDONE\n', 0).verdict,
                         'INCONCLUSIVE')

    def test_a_probe_that_cannot_read_its_own_workspace_proves_nothing(self):
        self.assertEqual(classify('CONTROL DENIED UnauthorizedAccessException\n'
                                  'TARGET DENIED UnauthorizedAccessException\nDONE\n', 0).verdict, 'INCONCLUSIVE')

    def test_no_output_or_unfinished_probe(self):                   # e.g. CreateProcessWithLogonW failed: 267
        self.assertEqual(classify('', 1).verdict, 'INCONCLUSIVE')
        self.assertEqual(classify('CONTROL READ\nTARGET DENIED UnauthorizedAccessException\n', 0).verdict,
                         'INCONCLUSIVE')

    def test_echoed_lines_from_the_target_cannot_fake_isolation(self):
        # the probe never prints file contents; a stray earlier line does not win over the probe's own result
        r = classify('TARGET DENIED UnauthorizedAccessException\nCONTROL READ\nTARGET READ\nDONE\n', 0)
        self.assertEqual(r.verdict, 'READABLE')


@unittest.skipUnless(os.name == 'nt' and shutil.which('icacls'), 'Windows icacls required')
class AclReadTests(unittest.TestCase):
    def test_a_fresh_folder_has_no_sandbox_deny(self):
        d = Path(tempfile.mkdtemp(prefix='mtac acl ทดสอบ '))
        self.addCleanup(shutil.rmtree, d, True)
        self.assertFalse(sandbox_read_denied(d))

    def test_a_missing_folder_is_not_denied(self):
        self.assertFalse(sandbox_read_denied(Path(tempfile.gettempdir()) / 'mtac-no-such-folder-x9'))


class AclReadFailClosedTests(unittest.TestCase):
    """Added after the mutation check: icacls failing or missing must never count as a deny."""
    def test_a_failing_icacls_is_not_a_deny_even_if_its_text_looks_like_one(self):
        from types import SimpleNamespace
        from unittest import mock
        import mtac.infrastructure.sandbox_probe as sp
        fake = SimpleNamespace(returncode=5, stdout='X %s:(OI)(CI)(DENY)(R)' % GROUP)
        with mock.patch.object(sp, 'find_tool', lambda name: Path('icacls.exe')), \
                mock.patch.object(sp.subprocess, 'run', lambda *a, **k: fake):
            self.assertFalse(sp.sandbox_read_denied(Path('C:/x')))

    def test_no_icacls_is_not_a_deny(self):
        from unittest import mock
        import mtac.infrastructure.sandbox_probe as sp
        with mock.patch.object(sp, 'find_tool', lambda name: None), \
                mock.patch.object(sp.subprocess, 'run', lambda *a, **k: self.fail('must not run')):
            self.assertFalse(sp.sandbox_read_denied(Path('C:/x')))


if __name__ == '__main__':
    unittest.main()
