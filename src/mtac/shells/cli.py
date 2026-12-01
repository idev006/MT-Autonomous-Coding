"""Headless CLI (blueprint §4.7: the shared Python CLI is the canonical command implementation; AES-001 headless).

Every command becomes exactly one ApplicationPort call (dispatch, query or events) with the caller supplied by the
composition root from the process's OS identity. Output is one JSON object per invocation on stdout (UTF-8);
errors carry a stable code and a safe message, never a stack trace. Exit codes:
  0 SUCCEEDED/ACCEPTED   2 usage   3 REJECTED   4 FAILED   5 UNKNOWN (reconcile, do not blindly retry)
  6 environment (store locked or unavailable)
"""
import argparse
import json

from mtac import __version__
from mtac.ports.messages import Command, ContractError, Query, ResultStatus, thaw_json

EXIT = {ResultStatus.SUCCEEDED: 0, ResultStatus.ACCEPTED: 0, ResultStatus.REJECTED: 3, ResultStatus.FAILED: 4,
        ResultStatus.UNKNOWN: 5}
PROTOCOL = '1.0'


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
    a = sub.add_parser('approve', help='approve an exact candidate for a run (bound to policy and expiry)')
    a.add_argument('--project', required=True)
    a.add_argument('--run', required=True)
    a.add_argument('--candidate', required=True, help='candidate commit SHA (40 hex)')
    a.add_argument('--policy', required=True, help='policy hash (64 hex)')
    a.add_argument('--expires', required=True, help='UTC expiry, e.g. 2026-12-31T00:00:00Z')
    a.add_argument('--expected-revision', required=True, type=int)
    a.add_argument('--key', required=True)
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
    return out, EXIT[res.status]


def _event(e):
    return {'sequence': e.sequence, 'topic': e.topic, 'timestamp': e.timestamp.isoformat(), 'run_id': e.run_id,
            'source': e.source, 'payload': thaw_json(e.payload)}


def execute(args, app, caller, new_id):
    """Map parsed arguments to one ApplicationPort call. Returns (json object, exit code)."""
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
    if args.command == 'events':
        try:
            evs = app.events(caller, 'project:' + args.project, args.after, args.limit)
        except ContractError as exc:
            code = 'auth.denied' if exc.reason == 'auth_denied' else 'events.' + exc.reason
            return {'status': 'REJECTED', 'error': {'code': code, 'class': 'POLICY_DENIED',
                                                    'message': 'Not allowed or invalid range.'}}, 3
        return {'status': 'SUCCEEDED', 'events': [_event(e) for e in evs]}, 0
    raise AssertionError('unreachable: argparse enforces the command set')


def main(argv, open_session, out):
    """`open_session()` -> (ApplicationPort, Caller, new_id, close); supplied by the composition root (or tests).
    Writes one JSON object to `out` and returns the exit code."""
    try:
        args = parser().parse_args(argv)
    except SystemExit as exc:
        return 2 if exc.code else 0
    if args.command == 'version':
        obj, code = {'status': 'SUCCEEDED', 'mtac': __version__, 'protocol': PROTOCOL}, 0
    else:
        try:
            app, caller, new_id, close = open_session()
        except ContractError as exc:
            obj = {'status': 'FAILED', 'error': {'code': 'store.' + exc.reason, 'class': 'BLOCKED',
                                                 'message': 'The MTAC state store is not available.'}}
            out.write(json.dumps(obj, ensure_ascii=False) + '\n')
            return 6
        try:
            obj, code = execute(args, app, caller, new_id)
        except Exception:                                   # noqa: BLE001 - never a stack trace to the user
            obj, code = {'status': 'FAILED', 'error': {'code': 'cli.internal_error', 'class': 'FATAL',
                                                       'message': 'The command failed.'}}, 4
        finally:
            close()
    out.write(json.dumps(obj, ensure_ascii=False, sort_keys=True) + '\n')
    return code
