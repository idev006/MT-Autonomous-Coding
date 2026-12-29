"""Headless CLI (blueprint §4.7: the shared Python CLI is the canonical command implementation; AES-001 headless).

Every command becomes exactly one ApplicationPort call (dispatch, query or events) with the caller supplied by the
composition root from the process's OS identity. Output is one JSON object per invocation on stdout (UTF-8);
errors carry a stable code and a safe message, never a stack trace. Exit codes:
  0 SUCCEEDED/ACCEPTED   2 usage   3 REJECTED   4 FAILED   5 UNKNOWN (reconcile, do not blindly retry)
  6 environment (store locked or unavailable)
Research and lesson subcommands (WP-P04-07) map one-to-one onto the `research.*` and `lesson.*` topics; `research
import` reads the named UTF-8 file in the shell and sends its text.
Design and project subcommands (WP-P05-07a) map one-to-one onto `design.*` and `project.transition`; `design record`
reads the named UTF-8 JSON file (one canonical record) in the shell and sends it; `design view` returns the Markdown
view inside the JSON result.
Intake and baseline subcommands (WP-P05-07b) map one-to-one onto `intake.*`, `baseline.freeze` and `baseline.reopen`;
`intake intent` and `intake question` read one canonical record from the named UTF-8 JSON file.
"""
import argparse
import hashlib
import json
from pathlib import Path

from mtac import __version__
from mtac.ports.messages import Command, ContractError, Query, ResultStatus, thaw_json

EXIT = {ResultStatus.SUCCEEDED: 0, ResultStatus.ACCEPTED: 0, ResultStatus.REJECTED: 3, ResultStatus.FAILED: 4,
        ResultStatus.UNKNOWN: 5}
PROTOCOL = '1.0'


MAX_DOCUMENT_BYTES = 4 * 1024 * 1024          # an imported document is read whole; the core bounds its characters


def _mutating(sp, name, help_text):
    """A subcommand that dispatches a command: project, expected revision and idempotency key."""
    c = sp.add_parser(name, help=help_text)
    c.add_argument('--project', required=True)
    c.add_argument('--expected-revision', required=True, type=int)
    c.add_argument('--key', required=True, help='idempotency key (reuse it to retry safely)')
    return c


def _pair(text):
    """`subject=version` -> {'subject', 'version'} (argparse type; a malformed pair is a usage error)."""
    subject, sep, version = text.partition('=')
    if not sep or not subject or not version:
        raise argparse.ArgumentTypeError('expected subject=version')
    return {'subject': subject, 'version': version}


def _span(text):
    """`source:start:end` -> {'source_id', 'start', 'end'} (argparse type)."""
    parts = text.rsplit(':', 2)
    if len(parts) != 3 or not parts[1].isdigit() or not parts[2].isdigit():
        raise argparse.ArgumentTypeError('expected source:start:end')
    return {'source_id': parts[0], 'start': int(parts[1]), 'end': int(parts[2])}


def _pairs(values):
    return list(values or ())


def _spans(values):
    return list(values or ())


def _research_parsers(sub):
    rs = sub.add_parser('research', help='research workflow (questions, sources, findings, knowledge)')
    sp = rs.add_subparsers(dest='action', required=True)
    c = _mutating(sp, 'open', 'open a research question with its budget')
    c.add_argument('--question-id', required=True)
    c.add_argument('--gap', required=True)
    c.add_argument('--question', required=True)
    c.add_argument('--max-iterations', required=True, type=int)
    c.add_argument('--max-seconds', required=True, type=int)
    c.add_argument('--max-sources', required=True, type=int)
    c.add_argument('--requirement', action='append', default=[])
    c = _mutating(sp, 'import', 'import a UTF-8 document as a source (owner)')
    c.add_argument('--question-id', required=True)
    c.add_argument('--source-id', required=True)
    c.add_argument('--document-ref', required=True)
    c.add_argument('--file', required=True, help='UTF-8 text file to import')
    c.add_argument('--declared-class', choices=['A', 'B', 'C', 'D', 'E'])
    c.add_argument('--declared-ref')
    c.add_argument('--license')
    c.add_argument('--version', dest='doc_version')
    c = _mutating(sp, 'fetch', 'fetch a URL through the trusted fetcher (offline replay)')
    c.add_argument('--question-id', required=True)
    c.add_argument('--source-id', required=True)
    c.add_argument('--url', required=True)
    c.add_argument('--license')
    c.add_argument('--version', dest='doc_version')
    c = _mutating(sp, 'finding', 'record a finding citing byte spans of sources')
    c.add_argument('--question-id', required=True)
    c.add_argument('--finding-id', required=True)
    c.add_argument('--claim', required=True)
    c.add_argument('--kind', required=True, choices=['FACT', 'INFERENCE'])
    c.add_argument('--span', action='append', default=[], type=_span, help='source:start:end (byte offsets)')
    c.add_argument('--based-on', action='append', default=[])
    c.add_argument('--limits')
    c.add_argument('--applicability')
    c = _mutating(sp, 'propose-knowledge', 'propose a knowledge record from the question\'s findings')
    c.add_argument('--question-id', required=True)
    c.add_argument('--record-id', required=True)
    c.add_argument('--statement', required=True)
    c.add_argument('--finding', action='append', required=True)
    c.add_argument('--valid-until', required=True, help='UTC, e.g. 2027-06-30T00:00:00Z')
    c.add_argument('--applies', action='append', default=[], type=_pair, help='subject=version')
    c = _mutating(sp, 'review', 'mark a knowledge record reviewed')
    c.add_argument('--record-id', required=True)
    c.add_argument('--review-ref', required=True)
    c = _mutating(sp, 'verify', 'verify a knowledge record with evidence')
    c.add_argument('--record-id', required=True)
    c.add_argument('--evidence-ref', help='verification:<id> (otherwise A/B support of every finding)')
    c.add_argument('--observed', action='append', default=[], type=_pair, help='subject=version observed now')
    c = _mutating(sp, 'approve', 'approve a verified knowledge record (owner)')
    c.add_argument('--record-id', required=True)
    c.add_argument('--approval-ref', required=True)
    c.add_argument('--observed', action='append', default=[], type=_pair, help='subject=version observed now')
    c = _mutating(sp, 'deprecate', 'deprecate a knowledge record (owner)')
    c.add_argument('--record-id', required=True)
    c.add_argument('--ref', required=True)
    c = _mutating(sp, 'revalidate', 'start a new version of stale knowledge')
    c.add_argument('--record-id', required=True)
    c.add_argument('--valid-until', required=True)
    c.add_argument('--applies', action='append', type=_pair, help='subject=version')
    c = _mutating(sp, 'close', 'close a question: KNOWLEDGE, ADR_INPUT or BLOCKER')
    c.add_argument('--question-id', required=True)
    c.add_argument('--outcome', required=True, choices=['KNOWLEDGE', 'ADR_INPUT', 'BLOCKER'])
    c.add_argument('--summary', required=True)
    c.add_argument('--record-id')
    c.add_argument('--finding', action='append', default=[])
    c.add_argument('--observed', action='append', default=[], type=_pair, help='subject=version observed now')
    c = sp.add_parser('show', help='a question with its usage, sources, findings, knowledge and outcome')
    c.add_argument('--project', required=True)
    c.add_argument('--question-id', required=True)
    c = sp.add_parser('search', help='search sources, findings and knowledge of a project')
    c.add_argument('--project', required=True)
    c.add_argument('--text', required=True)
    c.add_argument('--limit', type=int, default=20)


def _lesson_parsers(sub):
    ls = sub.add_parser('lesson', help='lessons: propose, promote with evidence, quarantine, reject')
    sp = ls.add_subparsers(dest='action', required=True)
    c = _mutating(sp, 'propose', 'propose a lesson')
    c.add_argument('--candidate-id', required=True)
    c.add_argument('--text', required=True)
    c.add_argument('--origin-ref', required=True)
    c.add_argument('--data-class', default='INTERNAL', choices=['PUBLIC', 'INTERNAL', 'CONFIDENTIAL'])
    c = _mutating(sp, 'promote', 'promote a lesson with evidence (owner)')
    c.add_argument('--candidate-id', required=True)
    c.add_argument('--evidence-kind', required=True, choices=['FINDING', 'KNOWLEDGE', 'VERIFICATION',
                                                              'OWNER_APPROVAL'])
    c.add_argument('--evidence-ref', required=True)
    c.add_argument('--memory-id', required=True)
    c.add_argument('--observed', action='append', default=[], type=_pair, help='subject=version observed now')
    c = _mutating(sp, 'quarantine', 'quarantine a lesson')
    c.add_argument('--candidate-id', required=True)
    c.add_argument('--reason', required=True)
    c = _mutating(sp, 'reject', 'reject a lesson (owner)')
    c.add_argument('--candidate-id', required=True)
    c.add_argument('--reason', required=True)
    c = sp.add_parser('show', help='a lesson with its state history')
    c.add_argument('--project', required=True)
    c.add_argument('--candidate-id', required=True)


DESIGN_KINDS = ['brd', 'prd', 'adr', 'design', 'plan', 'acceptance']


def _design_parsers(sub):
    ds = sub.add_parser('design', help='design records: record, approve, trace check, Markdown views')
    sp = ds.add_subparsers(dest='action', required=True)
    c = _mutating(sp, 'record', 'record a new design record or a revision of one (a canonical JSON file)')
    c.add_argument('--kind', required=True, choices=DESIGN_KINDS)
    c.add_argument('--file', required=True, help='UTF-8 JSON file holding one canonical record')
    c = _mutating(sp, 'approve', 'approve the exact revision of a record; for an ADR, accept, reject or supersede')
    c.add_argument('--kind', required=True, choices=DESIGN_KINDS)
    c.add_argument('--record-id', required=True)
    c.add_argument('--record-revision', required=True, type=int)
    c.add_argument('--approval-ref', required=True)
    c.add_argument('--decision', choices=['ACCEPT', 'REJECT', 'SUPERSEDE'])
    c.add_argument('--by', help='the ADR that supersedes this one')
    c = sp.add_parser('trace', help='trace.check: findings, coverage and the project state')
    c.add_argument('--project', required=True)
    c = sp.add_parser('view', help='the Markdown view of a record (backlog: a plan with its acceptance)')
    c.add_argument('--project', required=True)
    c.add_argument('--kind', required=True, choices=['brd', 'prd', 'adr', 'design', 'backlog'])
    c.add_argument('--record-id', required=True)
    pj = sub.add_parser('project', help='project state').add_subparsers(dest='action', required=True)
    c = _mutating(pj, 'transition', 'move the project along a gated edge (HG-02, HG-03, HG-08)')
    c.add_argument('--to', required=True, choices=['DISCOVERY', 'DESIGN', 'APPROVED'])
    c.add_argument('--approval-ref', required=True)


def _design(args, app, caller, new_id):
    """design and project subcommands: one dispatch or one query each."""
    if args.command == 'project':
        return _dispatch(app, caller, new_id, args, 'project.transition',
                         {'to': args.to, 'approval_ref': args.approval_ref})
    if args.action == 'trace':
        return _result(app.query(Query('design.trace', 1, new_id(), new_id(), caller, args.project, {})))
    if args.action == 'view':
        return _result(app.query(Query('design.view', 1, new_id(), new_id(), caller, args.project,
                                       {'kind': args.kind, 'record_id': args.record_id})))
    if args.action == 'record':
        return _dispatch(app, caller, new_id, args, 'design.record',
                         {'kind': args.kind, 'record': json.loads(_read_document(args.file))})
    return _dispatch(app, caller, new_id, args, 'design.approve',
                     _opt({'kind': args.kind, 'record_id': args.record_id, 'record_revision': args.record_revision,
                           'approval_ref': args.approval_ref}, decision=args.decision, by=args.by))


REQUIREMENT_TARGETS = ['RESEARCH_REQUIRED', 'DECISION_REQUIRED', 'CONFIRMED', 'APPROVED', 'CONFLICTED', 'DEFERRED',
                       'REJECTED', 'SUPERSEDED', 'CAPTURED']


def _intake_parsers(sub):
    it = sub.add_parser('intake', help='intake: intent model, requirements, interview, readiness and views')
    sp = it.add_subparsers(dest='action', required=True)
    c = _mutating(sp, 'intent', 'record an intent model snapshot (a canonical JSON file)')
    c.add_argument('--file', required=True, help='UTF-8 JSON file holding one canonical intent model')
    c = _mutating(sp, 'requirement', 'record a requirement traced to intent items, or revise it')
    c.add_argument('--requirement-id', required=True)
    c.add_argument('--statement', required=True)
    c.add_argument('--intent-hash', required=True)
    c.add_argument('--intent-id', required=True, action='append', dest='intent_ids')
    c = _mutating(sp, 'decide', "the owner's decision on the exact revision of a requirement")
    c.add_argument('--requirement-id', required=True)
    c.add_argument('--to', required=True, choices=REQUIREMENT_TARGETS)
    c.add_argument('--requirement-revision', required=True, type=int)
    c.add_argument('--decision-ref', required=True)
    c.add_argument('--conflict-id')
    c = _mutating(sp, 'question', 'record an interview question (a canonical JSON file)')
    c.add_argument('--file', required=True, help='UTF-8 JSON file holding one canonical question')
    c = _mutating(sp, 'answer', "the owner's answer to a recorded question")
    c.add_argument('--question-id', required=True)
    c.add_argument('--value', required=True)
    c.add_argument('--answer-ref', required=True)
    c = sp.add_parser('status', help='HG-02 readiness, the interview plan, requirements and the active baseline')
    c.add_argument('--project', required=True)
    c.add_argument('--prd-id', help='also check conflicts in the intent model behind this PRD')
    c = sp.add_parser('view', help='the Markdown view of the intent model, requirements, interview or baseline')
    c.add_argument('--project', required=True)
    c.add_argument('--kind', required=True, choices=['intent', 'requirements', 'interview', 'baseline'])
    c.add_argument('--intent-hash')
    bs = sub.add_parser('baseline', help='the HG-02 baseline freeze and the HG-08 reopen')
    sp = bs.add_subparsers(dest='action', required=True)
    c = _mutating(sp, 'freeze', 'HG-02: freeze the baseline of a PRD, its BRD and intent model and requirements')
    c.add_argument('--prd-id', required=True)
    c.add_argument('--approval-ref', required=True)
    c = _mutating(sp, 'reopen', 'HG-08: reopen the active baseline for a governed change')
    c.add_argument('--change-ref', required=True)
    c.add_argument('--reason', required=True)


def _intake(args, app, caller, new_id):
    """intake and baseline subcommands: one dispatch or one query each."""
    def query(topic, payload):
        return _result(app.query(Query(topic, 1, new_id(), new_id(), caller, args.project, payload)))
    a = args.action
    if args.command == 'baseline':
        if a == 'freeze':
            return _dispatch(app, caller, new_id, args, 'baseline.freeze',
                             {'prd_id': args.prd_id, 'approval_ref': args.approval_ref})
        return _dispatch(app, caller, new_id, args, 'baseline.reopen',
                         {'change_ref': args.change_ref, 'reason': args.reason})
    if a == 'status':
        return query('intake.status', _opt({}, prd_id=args.prd_id))
    if a == 'view':
        return query('intake.view', _opt({'kind': args.kind}, intent_hash=args.intent_hash))
    if a in ('intent', 'question'):
        return _dispatch(app, caller, new_id, args, 'intake.' + a,
                         {'model' if a == 'intent' else 'question': json.loads(_read_document(args.file))})
    if a == 'requirement':
        return _dispatch(app, caller, new_id, args, 'intake.requirement',
                         {'requirement_id': args.requirement_id, 'statement': args.statement,
                          'intent_hash': args.intent_hash, 'intent_ids': args.intent_ids})
    if a == 'decide':
        return _dispatch(app, caller, new_id, args, 'intake.decide',
                         _opt({'requirement_id': args.requirement_id, 'to': args.to,
                               'requirement_revision': args.requirement_revision, 'decision_ref': args.decision_ref},
                              conflict_id=args.conflict_id))
    return _dispatch(app, caller, new_id, args, 'intake.answer',
                     {'question_id': args.question_id, 'value': args.value, 'answer_ref': args.answer_ref})


def _opt(payload, **values):
    """Add optional fields that were given."""
    payload.update({k: v for k, v in values.items() if v is not None})
    return payload


def _read_document(path):
    with open(path, 'rb') as fh:
        data = fh.read(MAX_DOCUMENT_BYTES + 1)
    if len(data) > MAX_DOCUMENT_BYTES:
        raise ValueError('document_too_large')
    return data.decode('utf-8')


def _research_payload(a):
    """(topic, payload) for a mutating research subcommand."""
    if a.action == 'open':
        return 'research.open_question', _opt({
            'question_id': a.question_id, 'gap': a.gap, 'question': a.question, 'max_iterations': a.max_iterations,
            'max_seconds': a.max_seconds, 'max_sources': a.max_sources}, requirement_ids=a.requirement or None)
    if a.action == 'import':
        return 'research.import_document', _opt({
            'question_id': a.question_id, 'source_id': a.source_id, 'document_ref': a.document_ref,
            'content': _read_document(a.file)}, declared_class=a.declared_class, declared_ref=a.declared_ref,
            license=a.license, version=a.doc_version)
    if a.action == 'fetch':
        return 'research.fetch', _opt({'question_id': a.question_id, 'source_id': a.source_id, 'url': a.url},
                                      license=a.license, version=a.doc_version)
    if a.action == 'finding':
        return 'research.add_finding', _opt({
            'question_id': a.question_id, 'finding_id': a.finding_id, 'claim': a.claim, 'kind': a.kind},
            spans=_spans(a.span) or None, based_on=a.based_on or None, limits=a.limits,
            applicability=a.applicability)
    if a.action == 'propose-knowledge':
        return 'research.propose_knowledge', _opt({
            'question_id': a.question_id, 'record_id': a.record_id, 'statement': a.statement,
            'finding_ids': a.finding, 'valid_until': a.valid_until}, applies_to=_pairs(a.applies) or None)
    if a.action == 'review':
        return 'research.review_knowledge', {'record_id': a.record_id, 'review_ref': a.review_ref}
    if a.action == 'verify':
        return 'research.verify_knowledge', _opt({'record_id': a.record_id}, evidence_ref=a.evidence_ref,
                                                 observed_versions=_pairs(a.observed) or None)
    if a.action == 'approve':
        return 'research.approve_knowledge', _opt({'record_id': a.record_id, 'approval_ref': a.approval_ref},
                                                  observed_versions=_pairs(a.observed) or None)
    if a.action == 'deprecate':
        return 'research.deprecate_knowledge', {'record_id': a.record_id, 'deprecation_ref': a.ref}
    if a.action == 'revalidate':
        return 'research.revalidate_knowledge', _opt({'record_id': a.record_id, 'valid_until': a.valid_until},
                                                     applies_to=_pairs(a.applies) if a.applies else None)
    if a.action == 'close':
        return 'research.close_question', _opt({
            'question_id': a.question_id, 'outcome': a.outcome, 'summary': a.summary}, record_id=a.record_id,
            finding_ids=a.finding or None, observed_versions=_pairs(a.observed) or None)
    raise AssertionError('unreachable: argparse enforces the research actions')


def _lesson_payload(a):
    if a.action == 'propose':
        return 'lesson.propose', {'candidate_id': a.candidate_id, 'text': a.text, 'origin_ref': a.origin_ref,
                                  'data_class': a.data_class}
    if a.action == 'promote':
        return 'lesson.promote', _opt({'candidate_id': a.candidate_id, 'evidence_kind': a.evidence_kind,
                                       'evidence_ref': a.evidence_ref, 'memory_id': a.memory_id},
                                      observed_versions=_pairs(a.observed) or None)
    if a.action in ('quarantine', 'reject'):
        return 'lesson.' + a.action, {'candidate_id': a.candidate_id, 'reason': a.reason}
    raise AssertionError('unreachable: argparse enforces the lesson actions')


def _dispatch(app, caller, new_id, args, topic, payload):
    payload.update({'expected_revision': args.expected_revision, 'idempotency_key': args.key})
    return _result(app.dispatch(Command(topic, 1, new_id(), new_id(), caller, args.project, payload,
                                        args.expected_revision, args.key)))


def _workflow(args, app, caller, new_id):
    """research and lesson subcommands: one dispatch or one query each."""
    if args.action == 'show':
        if args.command == 'research':
            return _result(app.query(Query('research.get_question', 1, new_id(), new_id(), caller, args.project,
                                           {'question_id': args.question_id})))
        return _result(app.query(Query('lesson.get', 1, new_id(), new_id(), caller, args.project,
                                       {'candidate_id': args.candidate_id})))
    if args.action == 'search':
        return _result(app.query(Query('research.search', 1, new_id(), new_id(), caller, args.project,
                                       {'text': args.text, 'limit': args.limit})))
    topic, payload = (_research_payload if args.command == 'research' else _lesson_payload)(args)
    return _dispatch(app, caller, new_id, args, topic, payload)


def parser():
    p = argparse.ArgumentParser(prog='mtac', description='MT Autonomous Coding - headless client')
    sub = p.add_subparsers(dest='command', required=True)
    sub.add_parser('version', help='print versions (no state is opened)')
    run = sub.add_parser('run', help='run commands').add_subparsers(dest='action', required=True)
    s = run.add_parser('start', help='start a run from an approved frozen contract')
    s.add_argument('--project', required=True)
    s.add_argument('--contract', required=True, help='approved contract hash (64 hex)')
    s.add_argument('--expected-revision', required=True, type=int)
    s.add_argument('--key', required=True, help='idempotency key (reuse it to retry safely)')
    st = run.add_parser('status', help='show a run')
    st.add_argument('--project', required=True)
    st.add_argument('--run', required=True)
    r = sub.add_parser('receipt', help='look up your receipt for an idempotency key (after a lost reply)')
    r.add_argument('--project', required=True)
    r.add_argument('--topic', required=True)
    r.add_argument('--key', required=True)
    e = sub.add_parser('events', help='durable project events after a sequence number')
    e.add_argument('--project', required=True)
    e.add_argument('--after', type=int, default=0)
    e.add_argument('--limit', type=int, default=100)
    rt = sub.add_parser('runtime', help='runtime seal (after an approved install; owner only)')
    rt.add_subparsers(dest='action', required=True).add_parser(
        'seal', help='hash every file of the active runtime into the trusted root; record the printed hash')
    ev = sub.add_parser('evidence', help='evidence export (manifests and allowlisted events, scanned by the core)')
    x = ev.add_subparsers(dest='action', required=True).add_parser('export', help='write one run\'s evidence to a file')
    x.add_argument('--project', required=True)
    x.add_argument('--run', required=True)
    x.add_argument('--out', required=True, help='new file outside the MTAC trusted root and the workspace root')
    a = sub.add_parser('approve', help='approve an exact candidate for a run (bound to policy and expiry)')
    a.add_argument('--project', required=True)
    a.add_argument('--run', required=True)
    a.add_argument('--candidate', required=True, help='candidate commit SHA (40 hex)')
    a.add_argument('--policy', required=True, help='policy hash (64 hex)')
    a.add_argument('--expires', required=True, help='UTC expiry, e.g. 2026-12-31T00:00:00Z')
    a.add_argument('--expected-revision', required=True, type=int)
    a.add_argument('--key', required=True)
    _research_parsers(sub)
    _lesson_parsers(sub)
    _design_parsers(sub)
    _intake_parsers(sub)
    return p


def _result(res):
    out = {'status': res.status.value}
    if res.result is not None:
        out['result'] = thaw_json(res.result)
    if getattr(res, 'receipt_id', None):
        out['receipt_id'] = res.receipt_id
    if getattr(res, 'as_of_sequence', None) is not None:
        out['as_of_sequence'] = res.as_of_sequence
    if res.error is not None:
        out['error'] = {'code': res.error.code, 'class': res.error.error_class.value,
                        'message': res.error.safe_message}
        if res.error.details:
            out['error']['details'] = [{'subject': d[0], 'reason': d[1]} for d in res.error.details]
    return out, EXIT[res.status]


def _event(e):
    return {'sequence': e.sequence, 'topic': e.topic, 'timestamp': e.timestamp.isoformat(), 'run_id': e.run_id,
            'source': e.source, 'payload': thaw_json(e.payload)}


def _refused(code, message, exit_code=3):
    return {'status': 'REJECTED', 'error': {'code': code, 'class': 'POLICY_DENIED', 'message': message}}, exit_code


def _export(args, app, caller, new_id, path_check):
    """TD-015 item 5 + R9: the core builds and scans the document; the shell checks the path and writes the exact
    bytes the core's SHA-256 covers. The answer names the file, never its folder (no user path on stdout)."""
    if path_check is None:
        return _refused('cli.export_unavailable', 'Evidence export needs the product composition.')
    out = Path(args.out)
    reason = path_check(out)
    if reason is not None:
        return _refused('cli.' + reason, 'The out path is not allowed (inside MTAC roots, or the file exists).')
    obj, code = _result(app.query(Query('evidence.export', 1, new_id(), new_id(), caller, args.project, {},
                                        args.run)))
    if code != 0:
        return obj, code
    doc = obj['result']['document']
    data = json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    if hashlib.sha256(data).hexdigest() != obj['result']['sha256']:
        return {'status': 'FAILED', 'error': {'code': 'cli.export_mismatch', 'class': 'FATAL',
                                              'message': 'The export did not match its digest; nothing written.'}}, 4
    with open(out, 'xb') as f:                              # never overwrite
        f.write(data)
    return {'status': 'SUCCEEDED', 'file': out.name, 'sha256': obj['result']['sha256'],
            'manifests': len(doc['manifests']), 'events': len(doc['events'])}, 0


def execute(args, app, caller, new_id, export_path_check=None):
    """Map parsed arguments to one ApplicationPort call. Returns (json object, exit code)."""
    if args.command == 'evidence':
        return _export(args, app, caller, new_id, export_path_check)
    if args.command == 'run' and args.action == 'start':
        payload = {'contract_hash': args.contract, 'expected_revision': args.expected_revision,
                   'idempotency_key': args.key}
        return _result(app.dispatch(Command('run.start', 1, new_id(), new_id(), caller, args.project, payload,
                                             args.expected_revision, args.key)))
    if args.command == 'approve':
        payload = {'candidate_sha': args.candidate, 'policy_hash': args.policy, 'expires_at': args.expires,
                   'expected_revision': args.expected_revision, 'idempotency_key': args.key}
        return _result(app.dispatch(Command('approval.submit', 1, new_id(), new_id(), caller, args.project, payload,
                                             args.expected_revision, args.key, args.run)))
    if args.command == 'run' and args.action == 'status':
        return _result(app.query(Query('run.get_status', 1, new_id(), new_id(), caller, args.project, {},
                                       args.run)))
    if args.command == 'receipt':
        return _result(app.query(Query('command.get_receipt', 1, new_id(), new_id(), caller, args.project,
                                       {'topic': args.topic, 'idempotency_key': args.key})))
    if args.command in ('research', 'lesson', 'design', 'project', 'intake', 'baseline'):
        handler = _design if args.command in ('design', 'project') else \
            _intake if args.command in ('intake', 'baseline') else _workflow
        try:
            return handler(args, app, caller, new_id)
        except (OSError, ValueError):                      # unreadable, oversized or non-UTF-8 document
            return {'status': 'REJECTED', 'error': {'code': 'cli.unreadable_document', 'class': 'FATAL',
                                                    'message': 'The file could not be read as UTF-8 text (or JSON).'}}, 2
    if args.command == 'events':
        try:
            evs = app.events(caller, 'project:' + args.project, args.after, args.limit)
        except ContractError as exc:
            code = 'auth.denied' if exc.reason == 'auth_denied' else 'events.' + exc.reason
            return {'status': 'REJECTED', 'error': {'code': code, 'class': 'POLICY_DENIED',
                                                    'message': 'Not allowed or invalid range.'}}, 3
        return {'status': 'SUCCEEDED', 'events': [_event(e) for e in evs]}, 0
    raise AssertionError('unreachable: argparse enforces the command set')


def _runtime_seal(sealer):
    if sealer is None:
        return _refused('cli.seal_unavailable', 'Sealing needs the product composition.')
    try:
        seal_hash, files = sealer()
    except ContractError as exc:
        code = 'auth.denied' if exc.reason == 'auth_denied' else 'seal.' + exc.reason.replace('seal.', '')
        return _refused(code, 'The runtime was not sealed.')
    return {'status': 'SUCCEEDED', 'seal_sha256': seal_hash, 'files': files,
            'note': 'Record this hash outside MTAC (e.g. with the install receipt).'}, 0


def main(argv, open_session, out, export_path_check=None, runtime_sealer=None):
    """`open_session()` -> (ApplicationPort, Caller, new_id, close); supplied by the composition root (or tests).
    `export_path_check(path)` -> None or a refusal reason (composition root; R9). Writes one JSON object to `out`
    and returns the exit code."""
    try:
        args = parser().parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    if args.command == 'version':
        obj, code = {'status': 'SUCCEEDED', 'mtac': __version__, 'protocol': PROTOCOL}, 0
    elif args.command == 'runtime':
        try:
            obj, code = _runtime_seal(runtime_sealer)
        except Exception:                                   # noqa: BLE001 - never a stack trace to the user
            obj, code = {'status': 'FAILED', 'error': {'code': 'cli.internal_error', 'class': 'FATAL',
                                                       'message': 'The command failed.'}}, 4
    else:
        try:
            app, caller, new_id, close = open_session()
        except ContractError as exc:
            obj = {'status': 'FAILED', 'error': {'code': 'store.' + exc.reason, 'class': 'BLOCKED',
                                                 'message': 'The MTAC state store is not available.'}}
            out.write(json.dumps(obj, ensure_ascii=False) + '\n')
            return 6
        try:
            obj, code = execute(args, app, caller, new_id, export_path_check)
        except Exception:                                   # noqa: BLE001 - never a stack trace to the user
            obj, code = {'status': 'FAILED', 'error': {'code': 'cli.internal_error', 'class': 'FATAL',
                                                       'message': 'The command failed.'}}, 4
        finally:
            close()
    out.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + '\n')
    return code
