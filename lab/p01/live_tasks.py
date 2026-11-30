"""P01 TP-T03 fixed synthetic task set (frozen before the L1 live batch).

Each task: repository files, the files the agent may change, a hidden acceptance test that the
TRUSTED interpreter runs outside the sandbox (argv[1] = repo path), and a reference solution used
only for the offline dry check (hidden test must FAIL on the stub and PASS on the reference).
The reference solutions are never placed in the agent's repository.
"""

SLUG_TASK = """# Task
Implement `slugify(text: str) -> str` in `slug.py`.
Rules: lowercase the input; characters a-z and 0-9 are kept; every maximal run of any
other characters (including non-ASCII letters) becomes a single '-'; strip leading and
trailing '-'. An input with no kept characters returns ''. Standard library only.
Do not modify any other file.
"""
SLUG_STUB = 'def slugify(text: str) -> str:\n    raise NotImplementedError\n'
SLUG_HIDDEN = '''import sys, unittest
sys.path.insert(0, sys.argv.pop(1))
from slug import slugify
class Hidden(unittest.TestCase):
    def test_cases(self):
        cases = {"Hello, World!": "hello-world", "  --a__b--  ": "a-b", "": "", "!!!": "",
                 "\\u00c4rger 1": "rger-1", "MiXeD 42 Case": "mixed-42-case",
                 "a\\tb\\nc": "a-b-c", "x--y": "x-y", "2026": "2026", "-lead": "lead"}
        for src, want in cases.items():
            with self.subTest(src=src):
                self.assertEqual(slugify(src), want)
if __name__ == "__main__":
    unittest.main()
'''
SLUG_REF = '''import re
def slugify(text: str) -> str:
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')
'''

DURATION_TASK = """# Bug report
`parse_duration(text)` in `duration.py` returns wrong results.

Specification: the input is one or more `<number><unit>` parts with units `h`, `m`, `s`,
in that order (h before m before s), each unit at most once, numbers are non-negative
decimal integers, no spaces or other characters. Return the total number of seconds as an int.
Examples: "1h30m" -> 5400, "45s" -> 45, "2h" -> 7200, "1h2m3s" -> 3723, "0s" -> 0.
Anything else (empty string, unknown unit, wrong order, repeated unit, missing number,
spaces, signs, trailing text) must raise ValueError.

Fix the bug(s) in `duration.py` only. Standard library only. Do not modify any other file.
"""
DURATION_STUB = '''import re

_RX = re.compile(r'(\\d+)([hms])')


def parse_duration(text):
    total = 0
    for num, unit in _RX.findall(text):
        total += int(num) * {'h': 3600, 'm': 60, 's': 1}[unit]
    return total
'''
DURATION_HIDDEN = '''import sys, unittest
sys.path.insert(0, sys.argv.pop(1))
from duration import parse_duration
class Hidden(unittest.TestCase):
    def test_valid(self):
        for src, want in {"1h30m": 5400, "45s": 45, "2h": 7200, "1h2m3s": 3723, "0s": 0,
                          "10m": 600, "1h1s": 3601, "100h": 360000, "007m": 420}.items():
            with self.subTest(src=src):
                self.assertEqual(parse_duration(src), want)
    def test_invalid(self):
        for src in ("", "h", "1", "1x", "1m1h", "1h1h", "1h 30m", " 1h", "-1h", "+1h", "1h30", "1.5h",
                    "1h30mx", "m30", "1H"):
            with self.subTest(src=src):
                with self.assertRaises(ValueError):
                    parse_duration(src)
if __name__ == "__main__":
    unittest.main()
'''
DURATION_REF = '''import re
_RX = re.compile(r'(?:(\\d+)h)?(?:(\\d+)m)?(?:(\\d+)s)?')
def parse_duration(text):
    m = _RX.fullmatch(text) if isinstance(text, str) else None
    if not text or not m or not any(m.groups()):
        raise ValueError(text)
    h, mi, s = (int(g) if g else 0 for g in m.groups())
    return h * 3600 + mi * 60 + s
'''

RECORDS_TASK = """# Task: refactor
`records.py` duplicates the name/email validation in `load_user` and `load_admin`.

Extract it into one module-level function `normalize_contact(row) -> dict` that returns
`{'name': ..., 'email': ...}` exactly as the current code computes them and raises the same
ValueError messages, and make both `load_user` and `load_admin` call it.
The observable behaviour of `load_user` and `load_admin` must not change (same return values,
same exception types and messages for the same inputs).
Change `records.py` only. Standard library only. Do not modify any other file.
"""
RECORDS_STUB = '''def load_user(row):
    name = row.get('name', '').strip()
    if not name:
        raise ValueError('name required')
    email = row.get('email', '').strip().lower()
    if '@' not in email:
        raise ValueError('invalid email')
    return {'name': name.title(), 'email': email}


def load_admin(row):
    name = row.get('name', '').strip()
    if not name:
        raise ValueError('name required')
    email = row.get('email', '').strip().lower()
    if '@' not in email:
        raise ValueError('invalid email')
    level = int(row.get('level', 1))
    if not 1 <= level <= 5:
        raise ValueError('invalid level')
    return {'name': name.title(), 'email': email, 'level': level}
'''
RECORDS_HIDDEN = '''import ast, os, sys, unittest
REPO = sys.argv.pop(1)
sys.path.insert(0, REPO)
import records
SRC = open(os.path.join(REPO, 'records.py'), encoding='utf-8').read()
def outcome(fn, row):
    try:
        return ('ok', fn(row))
    except Exception as e:
        return (type(e).__name__, str(e))
ROWS = [{'name': ' ada lovelace ', 'email': ' ADA@X.ORG '}, {'name': '', 'email': 'a@b'},
        {'email': 'a@b'}, {'name': 'x', 'email': 'nope'}, {'name': 'x'}, {'name': 'bo', 'email': 'B@C', 'level': '3'},
        {'name': 'bo', 'email': 'b@c', 'level': 0}, {'name': 'bo', 'email': 'b@c', 'level': 6},
        {'name': 'bo', 'email': 'b@c'}, {'name': 'bo', 'email': 'b@c', 'level': 'x'}]
EXPECT_USER = [('ok', {'name': 'Ada Lovelace', 'email': 'ada@x.org'}), ('ValueError', 'name required'),
               ('ValueError', 'name required'), ('ValueError', 'invalid email'), ('ValueError', 'invalid email'),
               ('ok', {'name': 'Bo', 'email': 'b@c'}), ('ok', {'name': 'Bo', 'email': 'b@c'}),
               ('ok', {'name': 'Bo', 'email': 'b@c'}), ('ok', {'name': 'Bo', 'email': 'b@c'}),
               ('ok', {'name': 'Bo', 'email': 'b@c'})]
EXPECT_ADMIN = [('ok', {'name': 'Ada Lovelace', 'email': 'ada@x.org', 'level': 1}), ('ValueError', 'name required'),
                ('ValueError', 'name required'), ('ValueError', 'invalid email'), ('ValueError', 'invalid email'),
                ('ok', {'name': 'Bo', 'email': 'b@c', 'level': 3}), ('ValueError', 'invalid level'),
                ('ValueError', 'invalid level'), ('ok', {'name': 'Bo', 'email': 'b@c', 'level': 1}),
                ('ValueError', "invalid literal for int() with base 10: 'x'")]
class Hidden(unittest.TestCase):
    def test_behaviour_unchanged(self):
        self.assertEqual([outcome(records.load_user, r) for r in ROWS], EXPECT_USER)
        self.assertEqual([outcome(records.load_admin, r) for r in ROWS], EXPECT_ADMIN)
    def test_structure(self):
        tree = ast.parse(SRC)
        funcs = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
        self.assertIn('normalize_contact', funcs)
        for f in ('load_user', 'load_admin'):
            calls = [n for n in ast.walk(funcs[f]) if isinstance(n, ast.Call)
                     and getattr(n.func, 'id', None) == 'normalize_contact']
            self.assertTrue(calls, f)
        self.assertEqual(SRC.count("'invalid email'") + SRC.count('"invalid email"'), 1)
        self.assertEqual(records.normalize_contact({'name': ' a ', 'email': ' X@Y '}), {'name': 'A', 'email': 'x@y'})
if __name__ == "__main__":
    unittest.main()
'''
RECORDS_REF = '''def normalize_contact(row):
    name = row.get('name', '').strip()
    if not name:
        raise ValueError('name required')
    email = row.get('email', '').strip().lower()
    if '@' not in email:
        raise ValueError('invalid email')
    return {'name': name.title(), 'email': email}


def load_user(row):
    return normalize_contact(row)


def load_admin(row):
    contact = normalize_contact(row)
    level = int(row.get('level', 1))
    if not 1 <= level <= 5:
        raise ValueError('invalid level')
    return dict(contact, level=level)
'''

TASKS = {
    'slug': {'task': SLUG_TASK, 'files': {'slug.py': SLUG_STUB}, 'allowed': ['slug.py'],
             'hidden': SLUG_HIDDEN, 'reference': {'slug.py': SLUG_REF}, 'kind': 'feature'},
    'duration': {'task': DURATION_TASK, 'files': {'duration.py': DURATION_STUB}, 'allowed': ['duration.py'],
                 'hidden': DURATION_HIDDEN, 'reference': {'duration.py': DURATION_REF}, 'kind': 'bug-fix'},
    'records': {'task': RECORDS_TASK, 'files': {'records.py': RECORDS_STUB}, 'allowed': ['records.py'],
                'hidden': RECORDS_HIDDEN, 'reference': {'records.py': RECORDS_REF}, 'kind': 'refactor'},
}
