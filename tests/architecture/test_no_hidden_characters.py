"""WP-P04-03 (SEC-05): source files carry no invisible or bidirectional format characters.

These characters make code read differently from how it runs ("Trojan Source", CVE-2021-42574). Where code
needs one, it writes the escape sequence (for example a backslash-u escape), never the raw character. This
covers every Python file in the product, the tests, tools, lab and specs."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TREES = ('src', 'tests', 'tools', 'lab', 'specs')


def hidden(ch):
    o = ord(ch)
    return (0x200b <= o <= 0x200f or 0x202a <= o <= 0x202e or 0x2060 <= o <= 0x2069 or o == 0xfeff or
            0xe0000 <= o <= 0xe007f)


def findings(text):
    return [(n, hex(ord(c))) for n, line in enumerate(text.splitlines(), 1) for c in line if hidden(c)]


class HiddenCharacterTests(unittest.TestCase):
    def test_no_source_file_contains_hidden_characters(self):
        files, bad = 0, []
        for tree in TREES:
            for path in sorted((ROOT / tree).rglob('*.py')):
                files += 1
                for line, code in findings(path.read_text(encoding='utf-8', errors='replace')):
                    bad.append('%s:%d %s' % (path.relative_to(ROOT).as_posix(), line, code))
        self.assertGreater(files, 100)
        self.assertEqual(bad, [])

    def test_detector_sees_each_class(self):
        for code in (0x200b, 0x200f, 0x202a, 0x202e, 0x2060, 0x2066, 0x2069, 0xfeff, 0xe0041):
            self.assertEqual(findings('x = 1' + chr(code)), [(1, hex(code))])
        self.assertEqual(findings('plain text, ไทย, café'), [])


if __name__ == '__main__':
    unittest.main()
