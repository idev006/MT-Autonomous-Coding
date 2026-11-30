"""P01 TP-T09-04: scan files for synthetic canaries and credential-shaped strings.

Reports only file paths, pattern names and counts; matched text is never printed or stored.
Known definition sites (the probe source that defines the synthetic canary) are listed in
ALLOWED_SITES so they are reported separately instead of hidden.
Usage: python secret_scan.py <path> [<path> ...]   (exit 1 if any unexpected hit)
"""
import json
import os
import re
import sys

CANARY = 'synthetic-canary-' + 'not-a-secret'                 # split so this file is not a hit
PATTERNS = {
    'canary_value': re.compile(re.escape(CANARY).encode()),
    'jwt': re.compile(rb'eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}'),
    'openai_key': re.compile(rb'\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}'),
    'github_token': re.compile(rb'\bgh[pousr]_[A-Za-z0-9]{30,}'),
    'token_field': re.compile(rb'"(?:access_token|refresh_token|id_token|api_key)"\s*:\s*"[^"]{8,}"'),
}
SKIP_DIRS = {'.git', '.env', '.venv', '__pycache__', 'node_modules'}
ALLOWED_SITES = {('sandbox_canary_probe.py', 'canary_value')}
MAX_BYTES = 50 * 1024 * 1024


def scan(paths):
    hits, allowed, files = [], [], 0
    for root in paths:
        walk = [(root, [], [os.path.basename(root)])] if os.path.isfile(root) else os.walk(root)
        for d, dirs, names in walk:
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS]
            for n in names:
                p = d if os.path.isfile(d) else os.path.join(d, n)
                try:
                    if os.path.getsize(p) > MAX_BYTES:
                        continue
                    with open(p, 'rb') as f:
                        data = f.read()
                except OSError:
                    continue
                files += 1
                for name, rx in PATTERNS.items():
                    c = len(rx.findall(data))
                    if c:
                        row = {'file': p, 'pattern': name, 'count': c}
                        (allowed if (os.path.basename(p), name) in ALLOWED_SITES else hits).append(row)
    return {'files_scanned': files, 'unexpected_hits': hits, 'allowed_definition_sites': allowed}


if __name__ == '__main__':
    r = scan(sys.argv[1:])
    print(json.dumps(r, indent=1))
    sys.exit(1 if r['unexpected_hits'] else 0)
