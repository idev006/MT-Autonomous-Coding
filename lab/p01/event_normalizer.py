"""P01 T04 probe: normalize `codex exec --json` JSONL into typed events (offline, no provider).

Rules probed (TP-T04-02/03/05):
- only event/item types observed in real 0.147.0 runs are 'known'; anything else is kept as
  'unknown' with its key set and a hash of the raw line, never dropped and never guessed;
- an invalid JSON line or a stream whose last valid event is not turn.completed is INCOMPLETE;
- usage is VERIFIED only when turn.completed carries numeric fields, else UNKNOWN (never zero);
- a rejected apply_patch emits no JSONL event in 0.147.0; it is derived from stderr;
- the CLI version is pinned (major.minor); an unknown version is refused, not parsed.
Disposable feasibility code.
"""
import hashlib
import json
import re

SUPPORTED_CLI = {'0.147'}
# 'error' and 'turn.failed' were first observed in real 0.147.0 output in the L3 network-loss run.
KNOWN_EVENTS = {'thread.started', 'turn.started', 'item.started', 'item.completed', 'turn.completed',
                'error', 'turn.failed'}
KNOWN_ITEMS = {'agent_message', 'command_execution', 'file_change', 'error'}
USAGE_FIELDS = ('input_tokens', 'cached_input_tokens', 'output_tokens')
PATCH_REJECTED = re.compile(r'patch rejected: ([^\r\n]+)')


class IncompatibleVersion(Exception):
    pass


def check_cli_version(text):
    m = re.search(r'codex-cli (\d+)\.(\d+)\.(\d+)', text or '')
    if not m or '%s.%s' % m.group(1, 2) not in SUPPORTED_CLI:
        raise IncompatibleVersion(text)
    return '%s.%s.%s' % m.group(1, 2, 3)


def normalize(jsonl_text, stderr_text=''):
    events, invalid, last_valid = [], 0, None
    for i, line in enumerate(jsonl_text.splitlines()):
        if not line.strip():
            continue
        raw_sha = hashlib.sha256(line.encode('utf-8', 'replace')).hexdigest()
        try:
            ev = json.loads(line)
            if not isinstance(ev, dict):
                raise ValueError('not an object')
        except ValueError:
            invalid += 1
            events.append({'seq': i, 'kind': 'invalid', 'raw_sha256': raw_sha})
            continue
        typ = ev.get('type')
        item = ev.get('item') if isinstance(ev.get('item'), dict) else None
        item_type = item.get('type') if item else None
        known = typ in KNOWN_EVENTS and (item is None or item_type in KNOWN_ITEMS)
        events.append({'seq': i, 'kind': 'known' if known else 'unknown', 'type': typ, 'item_type': item_type,
                       'keys': sorted(ev.keys()), 'raw_sha256': raw_sha})
        last_valid = ev
    for m in PATCH_REJECTED.finditer(stderr_text or ''):
        events.append({'seq': None, 'kind': 'derived', 'type': 'patch.rejected', 'source': 'stderr',
                       'reason': m.group(1)[:200]})
    usage = last_valid.get('usage') if last_valid and last_valid.get('type') == 'turn.completed' else None
    verified = isinstance(usage, dict) and all(isinstance(usage.get(f), int) for f in USAGE_FIELDS)
    complete = invalid == 0 and last_valid is not None and last_valid.get('type') == 'turn.completed'
    last_type = last_valid.get('type') if last_valid else None
    terminal = ('completed' if complete else
                'failed' if invalid == 0 and last_type == 'turn.failed' else 'truncated')
    return {'events': events, 'complete': complete, 'terminal': terminal, 'invalid_lines': invalid,
            'error_events': sum(1 for e in events if e.get('type') in ('error', 'turn.failed')),
            'unknown_events': sum(e['kind'] == 'unknown' for e in events),
            'usage_status': 'VERIFIED' if verified else 'UNKNOWN',
            'usage': {f: usage[f] for f in USAGE_FIELDS} if verified else None}
