"""ARCH-01 subset for the domain and ports layers (blueprint §3: 'Domain imports no Qt, provider, database or
filesystem adapters'). The domain may import only an allowlist of pure standard-library modules and
mtac.domain itself, and must not read the clock, filesystem or environment (time is passed in).
Ports (P03) follow the same rule; they may also use `math` and `threading` (cancellation token) and import
mtac.domain and mtac.ports only."""
import ast
import tempfile
import unittest
from pathlib import Path

DOMAIN = Path(__file__).resolve().parents[2] / 'src' / 'mtac' / 'domain'
PORTS = DOMAIN.parent / 'ports'
PORTS_EXTRA = {'math', 'threading'}
COMMUNICATION = DOMAIN.parent / 'communication'
COMMUNICATION_EXTRA = {'math', 'struct'}
CORE = DOMAIN.parent / 'core'
CORE_EXTRA = {'threading'}
ALLOWED = {'dataclasses', 'enum', 'hashlib', 'json', 're', 'typing', 'datetime', 'types', 'collections',
           'functools', 'unicodedata', '__future__',
           'ast'}   # WP-P03-09: parse (never import or run) protected test sources to derive the expected set
FORBIDDEN_CALLS = {'now', 'utcnow', 'today', 'time', 'open', 'monotonic', 'perf_counter', 'getenv', 'urandom'}


def problems(path, extra=frozenset(), own=('mtac.domain',)):
    tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module or ''] if node.level == 0 else []
        else:
            names = []
        for n in names:
            if not (n.split('.')[0] in ALLOWED | extra or any(n == o or n.startswith(o + '.') for o in own)):
                out.append(('import', n))
        if isinstance(node, ast.Call):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None
            if name in FORBIDDEN_CALLS:
                out.append(('call', name))
    return out


class DomainPurity(unittest.TestCase):
    def test_domain_exists(self):
        self.assertGreaterEqual(len(list(DOMAIN.glob('*.py'))), 6)

    def test_domain_is_pure(self):
        bad = [(p.name, k, d) for p in sorted(DOMAIN.glob('*.py')) for k, d in problems(p)]
        self.assertEqual(bad, [])

    def test_ports_are_pure(self):
        self.assertGreaterEqual(len(list(PORTS.glob('*.py'))), 4)
        bad = [(p.name, k, d) for p in sorted(PORTS.glob('*.py'))
               for k, d in problems(p, PORTS_EXTRA, ('mtac.domain', 'mtac.ports'))]
        self.assertEqual(bad, [])

    def test_communication_is_pure(self):                        # bytes in, typed objects out; no I/O
        self.assertGreaterEqual(len(list(COMMUNICATION.glob('*.py'))), 3)
        bad = [(p.name, k, d) for p in sorted(COMMUNICATION.glob('*.py'))
               for k, d in problems(p, COMMUNICATION_EXTRA, ('mtac.domain', 'mtac.ports', 'mtac.communication'))]
        self.assertEqual(bad, [])

    def test_core_reads_no_clock_filesystem_or_environment(self):   # time and ids are injected
        self.assertGreaterEqual(len(list(CORE.glob('*.py'))), 4)
        own = ('mtac.domain', 'mtac.ports', 'mtac.communication', 'mtac.core')
        bad = [(p.name, k, d) for p in sorted(CORE.glob('*.py')) for k, d in problems(p, CORE_EXTRA, own)]
        self.assertEqual(bad, [])

    def test_checker_detects_violations(self):                    # negative control
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'bad.py'
            f.write_text('import os\nimport sqlite3\nfrom mtac.platform import paths\nfrom datetime import datetime\n'
                         'x = datetime.now()\ny = open("f")\n', encoding='utf-8')
            self.assertEqual(sorted(problems(f)), [('call', 'now'), ('call', 'open'), ('import', 'mtac.platform'),
                                                   ('import', 'os'), ('import', 'sqlite3')])


if __name__ == '__main__':
    unittest.main()
