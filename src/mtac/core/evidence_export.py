"""Evidence export (TD-015 rev 2 item 5 + R9; SEC-T16; EVIDENCE_PROTOCOL).

The document holds the run's persisted evidence manifests (TD-016) and the run's events from an allowlist of topics.
Before it leaves the core it is scanned with the ALL secret patterns, the registered canaries and the local-path and
e-mail patterns of `domain/untrusted`; any hit refuses the whole export (deny, not redact). CONFIDENTIAL and RESTRICTED
data never appear because no allowlisted topic carries them.
"""
import hashlib
import json

from mtac.domain.chain import verify_chain
from mtac.domain.evidence import manifest_from_canonical
from mtac.domain.untrusted import EMAIL, LOCAL_PATH

EXPORT_VERSION = 1
ALLOWED_PREFIXES = ('run.', 'task.', 'gate.')
ALLOWED_TOPICS = frozenset({'candidate.created', 'test.started', 'test.completed', 'evidence.recorded',
                            'security.policy_violation'})


def allowed(topic):
    return topic in ALLOWED_TOPICS or topic.startswith(ALLOWED_PREFIXES)


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _strings(v)


def export_findings(document, guard):
    """Sorted finding names for `document`: secret pattern names, 'canary', 'local_path', 'email'."""
    found = set(guard.trusted(document))
    for text in _strings(document):
        if LOCAL_PATH.search(text):
            found.add('local_path')
        if EMAIL.search(text):
            found.add('email')
    return tuple(sorted(found))


def build_export(r, project_id, run_id, thaw):
    """The export document from a read view `r` (no scan). Events are this run's, allowlisted, in order; a
    `security.policy_violation` is included when it names this run or, project-scoped, follows its start."""
    stream, after, started, events = 'project:' + project_id, 0, False, []
    while True:
        batch = r.events_after(stream, after, 1000)
        for e in batch:
            if e.topic == 'run.started' and e.run_id == run_id:
                started = True
            if not started:                              # review pass 2: only the range integrity_findings verifies
                continue
            mine = e.run_id == run_id or (e.topic == 'security.policy_violation' and e.run_id is None)
            if mine and allowed(e.topic):
                events.append({'seq': e.sequence, 'topic': e.topic, 'schema_version': e.schema_version,
                               'source': e.source, 'occurred_at': e.timestamp.isoformat(),
                               'task_id': e.task_id, 'attempt_id': e.attempt_id, 'payload': thaw(e.payload)})
        if len(batch) < 1000:
            break
        after = batch[-1].sequence
    manifests = [{'manifest_hash': h, 'manifest': m} for h, m in r.evidence_manifests(project_id, run_id)]
    return {'export_version': EXPORT_VERSION, 'project_id': project_id, 'run_id': run_id,
            'manifests': manifests, 'events': events}


def integrity_findings(r, project_id, document):
    """TD-016 item 2 (review MAJOR-B): what an export carries must still be what the gate recorded. Sorted finding
    names: 'chain_broken' (the project chain from the run's start to the head does not verify, or the run has no
    start), 'manifest_hash_mismatch' (a stored manifest no longer hashes to its key), 'manifest_unrecorded' (no
    `evidence.recorded` event names the manifest with the same chain position), 'chain_head_mismatch' (the chain
    entry at the manifest's chain_seq no longer hashes to its chain_head)."""
    stream, found = 'project:' + project_id, set()
    starts = [e['seq'] for e in document['events'] if e['topic'] == 'run.started']
    if not starts:
        found.add('chain_broken')
    else:
        first = starts[0]
        if verify_chain(r.chain_rows(stream, first), r.last_sequence(stream), r.chain_anchor(stream, first - 1),
                        first):
            found.add('chain_broken')
    recorded = {(e['payload'].get('manifest_hash'), e['payload'].get('chain_seq'), e['payload'].get('chain_head'))
                for e in document['events'] if e['topic'] == 'evidence.recorded'}
    for item in document['manifests']:
        h, m = item['manifest_hash'], item['manifest']
        try:
            ok = manifest_from_canonical(m).manifest_hash == h
        except Exception:                                # a field edited out of shape is a mismatch
            ok = False
        if not ok:
            found.add('manifest_hash_mismatch')
            continue
        if (h, m['chain_seq'], m['chain_head']) not in recorded:
            found.add('manifest_unrecorded')
        if r.chain_anchor(stream, m['chain_seq']) != m['chain_head']:
            found.add('chain_head_mismatch')
    return tuple(sorted(found))


def document_sha256(document):
    text = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(text.encode('utf-8')).hexdigest()
