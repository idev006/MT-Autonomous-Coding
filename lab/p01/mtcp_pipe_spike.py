"""P01 T08 probe: MT-CP-style framing + session authentication over a Windows named pipe.

Disposable feasibility code (standard library only). Builds on win_pipe_spike (DACL, anti-squat,
remote reject, OS-derived identity) and poc.decode_frame (size cap, duplicate keys, NaN).

Session model probed (trusted side = broker + server; the client is untrusted):
- the trusted broker issues (session id, 32-byte key) bound to the client's OS PID and SID and an
  expiry; the key reaches the legitimate client out of band (here: its stdin);
- every envelope carries a strictly increasing counter and HMAC-SHA256 over canonical JSON;
  the server checks frame -> version -> session -> expiry -> OS identity -> counter -> MAC;
- the hello reply proves the server holds the key (anti forged server), in addition to the
  client checking the server PID it was told out of band;
- replies are MAC'd with the session key; a server epoch forces resync after restart;
- per-connection error budget (rate limit), idle timeout, bounded instances, separate control lane.
Not MT-CP v1.0 conformance: no topic schemas, receipts or replay journal here.
"""
import ctypes
import hashlib
import hmac
import json
import os
import secrets
import struct
import sys
import threading
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from poc import decode_frame  # noqa: E402
from win_pipe_spike import (OPEN_EXISTING, PipeServer, client_open, client_server_pid,  # noqa: E402,F401
                            current_user_sid, k32, sddl_allow)
import ctypes.wintypes as w  # noqa: E402

VERSION = '1.0'
PIPE_FRAME_CAP = 64 * 1024
ERROR_BROKEN_PIPE, ERROR_PIPE_BUSY, ERROR_NO_DATA = 109, 231, 232


class Reject(Exception):
    """Server-side rejection; .reason goes to the audit log, the client sees a generic code."""

    def __init__(self, reason, public='denied', fatal=False):
        super().__init__(reason)
        self.reason, self.public, self.fatal = reason, public, fatal


class ForgedServer(Exception):
    pass


def canonical(env):
    return json.dumps({k: v for k, v in env.items() if k != 'mac'}, sort_keys=True, separators=(',', ':'),
                      ensure_ascii=False).encode('utf-8')


def sign(key, env):
    env = dict(env)
    env['mac'] = hmac.new(key, canonical(env), hashlib.sha256).hexdigest()
    return env


def frame(obj):
    data = json.dumps(obj, separators=(',', ':')).encode('utf-8')
    return struct.pack('>I', len(data)) + data


class Broker:
    """Trusted session issuer. Keys never travel over the pipe."""

    def __init__(self):
        self.sessions, self.lock = {}, threading.Lock()

    def issue(self, pid, os_sid, ttl_s=60.0, project='p-default'):
        sid, key = uuid.uuid4().hex, secrets.token_bytes(32)
        with self.lock:
            self.sessions[sid] = {'key': key, 'pid': pid, 'os_sid': os_sid, 'project': project,
                                  'expires': time.monotonic() + ttl_s, 'last_ctr': 0}
        return sid, key

    def get(self, sid):
        with self.lock:
            return self.sessions.get(sid)


class MtcpServer:
    def __init__(self, broker, sddl, name=None, instances=1, cap=PIPE_FRAME_CAP, max_errors=8, idle_s=5.0,
                 handler=None):
        self.broker, self.cap, self.max_errors, self.idle_s = broker, cap, max_errors, idle_s
        self.name = name or 'mtac-p01-mtcp-' + uuid.uuid4().hex
        self.path = '\\\\.\\pipe\\' + self.name
        self.epoch = uuid.uuid4().hex
        self.handler = handler or (lambda typ, body, sess_id: {'op': 'pong', 'sid': sess_id, 'echo': body})
        self.audit, self.handled, self.lock = [], 0, threading.Lock()
        self.stop_flag = threading.Event()
        self.events, self.events_cv = {}, threading.Condition()   # project -> [(seq, payload)]
        self.instances = [PipeServer(sddl, name=self.name, first_instance=(i == 0), max_instances=instances)
                          for i in range(instances)]
        self.threads = [threading.Thread(target=self._serve, args=(ps,), daemon=True) for ps in self.instances]

    def start(self):
        for t in self.threads:
            t.start()
        return self

    def stop(self):
        self.stop_flag.set()
        for t in self.threads:
            t.join(5)
        for ps in self.instances:
            ps.close()

    def _log(self, **kw):
        with self.lock:
            self.audit.append(kw)

    def publish(self, project, payload):
        """Trusted side appends a durable-in-memory event and wakes subscribers of that project."""
        with self.events_cv:
            log = self.events.setdefault(project, [])
            log.append((len(log) + 1, payload))
            self.events_cv.notify_all()
            return len(log)

    def _push(self, ps, sess, sid, project, after):
        """Push mode for a subscribed connection: replay events after the cursor, then live ones.
        Every frame is MAC'd with the session key; ends when the client goes away or on stop."""
        cursor = after
        while not self.stop_flag.is_set():
            with self.events_cv:
                pending = [e for e in self.events.get(project, []) if e[0] > cursor]
                if not pending:
                    self.events_cv.wait(0.2)
                    continue
            for seq, payload in pending:
                try:
                    ps.send(frame(sign(sess['key'], {'v': VERSION, 'sid': sid, 'type': 'event', 'project': project,
                                                     'seq': seq, 'body': payload})))
                except OSError:
                    return                               # subscriber disconnected
                cursor = seq

    # --- server-side stream helpers over the overlapped PipeServer ---
    def _read_exact(self, ps, n, timeout):
        buf = b''
        while len(buf) < n:
            try:
                chunk = ps.recv(timeout_s=timeout, limit=n - len(buf))
            except OSError as exc:
                raise EOFError(getattr(exc, 'winerror', None)) from exc
            if chunk is None:
                raise TimeoutError('idle')
            if not chunk:
                raise EOFError(0)
            buf += chunk
        return buf

    def _send(self, ps, obj):
        try:
            ps.send(frame(obj))
        except OSError:
            pass

    def _serve(self, ps):
        while not self.stop_flag.is_set():
            ident = ps.accept(timeout_s=0.2)
            if ident is None:
                continue
            self._connection(ps, ident)
            ps.disconnect()

    def _connection(self, ps, ident):
        errors = 0
        while not self.stop_flag.is_set():
            try:
                header = self._read_exact(ps, 4, self.idle_s)
            except TimeoutError:
                self._log(event='idle_disconnect', pid=ident['client_pid'])
                return
            except EOFError:
                return
            n = struct.unpack('>I', header)[0]
            if not 0 < n <= self.cap:
                self._log(event='reject', reason='length', pid=ident['client_pid'])
                self._send(ps, {'type': 'error', 'code': 'invalid_frame'})
                return                                   # stream cannot be resynchronised
            try:
                body = self._read_exact(ps, n, self.idle_s)
            except (TimeoutError, EOFError):
                self._log(event='reject', reason='truncated', pid=ident['client_pid'])
                return
            try:
                reply = self._process(header + body, ident)
            except Reject as rej:
                errors += 1
                self._log(event='reject', reason=rej.reason, pid=ident['client_pid'])
                self._send(ps, {'type': 'error', 'code': rej.public})
                if errors >= self.max_errors:
                    self._log(event='rate_limited', pid=ident['client_pid'])
                    return
                continue
            push = reply.pop('_push', None)
            self._send(ps, reply)
            if push:                                     # connection switches to push mode
                self._push(ps, *push)
                return

    def _process(self, raw, ident):
        try:
            env = decode_frame(raw)
        except ValueError as exc:
            raise Reject('frame:' + str(exc), 'invalid_frame')
        if not isinstance(env.get('v'), str) or env['v'].split('.')[0] != VERSION.split('.')[0]:
            raise Reject('unsupported_version', 'unsupported_version')
        sess = self.broker.get(env.get('sid')) if isinstance(env.get('sid'), str) else None
        if sess is None:
            raise Reject('unknown_session')
        if time.monotonic() > sess['expires']:
            raise Reject('expired')
        if ident['client_pid'] != sess['pid'] or ident['client_sid'] != sess['os_sid']:
            raise Reject('identity_mismatch')
        ctr, mac = env.get('ctr'), env.get('mac')
        if not isinstance(ctr, int) or isinstance(ctr, bool) or not isinstance(mac, str):
            raise Reject('malformed_envelope')
        if not hmac.compare_digest(hmac.new(sess['key'], canonical(env), hashlib.sha256).hexdigest(), mac):
            raise Reject('bad_mac')
        with self.broker.lock:
            if ctr <= sess['last_ctr']:
                raise Reject('replay')
            sess['last_ctr'] = ctr
        typ, sid = env.get('type'), env['sid']
        self._log(event='accept', type=typ, pid=ident['client_pid'], sid_os=ident['client_sid'])
        base = {'v': VERSION, 'sid': sid, 'ctr': ctr}
        if typ == 'hello':
            challenge = bytes.fromhex(str(env.get('body', {}).get('challenge', '')))
            proof = hmac.new(sess['key'], b'server:' + challenge, hashlib.sha256).hexdigest()
            return sign(sess['key'], dict(base, type='welcome', body={'epoch': self.epoch, 'proof': proof}))
        if typ == 'resume':
            if env.get('body', {}).get('epoch') != self.epoch:
                raise Reject('stale_epoch', 'resync_required')
            return sign(sess['key'], dict(base, type='resumed', body={'epoch': self.epoch}))
        body = env.get('body') if isinstance(env.get('body'), dict) else {}
        if 'project' in body and body['project'] != sess['project']:     # COM-013: cross-project deny
            raise Reject('cross_project')
        if typ == 'subscribe':
            if body.get('epoch') not in (None, self.epoch):
                raise Reject('stale_epoch', 'resync_required')
            after = body.get('after', 0)
            if not isinstance(after, int) or isinstance(after, bool) or after < 0:
                raise Reject('malformed_envelope')
            reply = sign(sess['key'], dict(base, type='subscribed', body={'epoch': self.epoch, 'after': after}))
            reply['_push'] = (sess, sid, sess['project'], after)              # internal, removed before send
            return reply
        with self.lock:
            self.handled += 1
        return sign(sess['key'], dict(base, type='reply', body=self.handler(typ, env.get('body'), sid)))


class MtcpClient:
    """Untrusted-side client using a synchronous pipe handle; every blocking read has a watchdog."""

    def __init__(self, path, expected_server_pid, sid=None, key=None, timeout=5.0):
        self.path, self.expected_pid, self.sid, self.key, self.timeout = path, expected_server_pid, sid, key, timeout
        self.ctr, self.h, self.epoch = 0, None, None

    def connect(self, retries=50):
        for _ in range(retries):
            h, err = client_open(self.path)
            if h:
                break
            if err != ERROR_PIPE_BUSY:
                raise OSError(err, 'open pipe')
            time.sleep(0.02)
        else:
            raise OSError(ERROR_PIPE_BUSY, 'all instances busy')
        self.h = h
        if client_server_pid(h) != self.expected_pid:     # check BEFORE sending anything
            self.close()
            raise ForgedServer('server pid mismatch')
        return self

    def _write(self, data):
        n = w.DWORD()
        if not k32.WriteFile(self.h, data, len(data), ctypes.byref(n), None):
            raise OSError(ctypes.get_last_error(), 'WriteFile')

    def _read_exact(self, size):
        out = b''
        timer = threading.Timer(self.timeout, lambda: k32.CancelIoEx(self.h, None))
        timer.start()
        try:
            while len(out) < size:
                buf, n = ctypes.create_string_buffer(size - len(out)), w.DWORD()
                if not k32.ReadFile(self.h, buf, size - len(out), ctypes.byref(n), None):
                    raise OSError(ctypes.get_last_error(), 'ReadFile')
                if n.value == 0:
                    raise EOFError
                out += buf.raw[:n.value]
        finally:
            timer.cancel()
        return out

    def send_raw(self, data):
        self._write(data)

    def recv(self):
        n = struct.unpack('>I', self._read_exact(4))[0]
        if not 0 < n <= PIPE_FRAME_CAP:
            raise ValueError('reply length')
        return json.loads(self._read_exact(n))

    def envelope(self, typ, body, ctr=None):
        self.ctr = self.ctr + 1 if ctr is None else ctr
        return sign(self.key, {'v': VERSION, 'sid': self.sid, 'ctr': self.ctr, 'type': typ, 'body': body})

    def _verified(self, reply):
        if reply.get('type') == 'error':
            return reply
        mac = reply.get('mac', '')
        if not hmac.compare_digest(hmac.new(self.key, canonical(reply), hashlib.sha256).hexdigest(), mac):
            raise ForgedServer('reply mac invalid')
        return reply

    def hello(self):
        challenge = secrets.token_bytes(16)
        self._write(frame(self.envelope('hello', {'challenge': challenge.hex()})))
        reply = self.recv()
        if reply.get('type') != 'welcome':
            return reply
        self._verified(reply)
        want = hmac.new(self.key, b'server:' + challenge, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(want, reply['body'].get('proof', '')):
            raise ForgedServer('server proof invalid')
        self.epoch = reply['body']['epoch']
        return reply

    def call(self, typ, body, ctr=None, tamper=False):
        env = self.envelope(typ, body, ctr)
        if tamper:
            env['body'] = {'tampered': True}
        self._write(frame(env))
        return self._verified(self.recv())

    def close(self):
        if self.h:
            k32.CloseHandle(self.h)
            self.h = None


def _child_client(path, server_pid):
    """Subprocess mode: prove PID-bound sessions. Reads {sid,key} from stdin after printing its PID."""
    print('PID %d' % os.getpid(), flush=True)
    cred = json.loads(sys.stdin.readline())
    c = MtcpClient(path, int(server_pid), cred['sid'], bytes.fromhex(cred['key']))
    try:
        c.connect()
        r = c.hello()
        out = {'hello': r.get('type'), 'code': r.get('code')}
        if r.get('type') == 'welcome':
            out['call'] = c.call('ping', {'n': 1}).get('type')
    except Exception as exc:  # noqa: BLE001 - reported to the test
        out = {'error': type(exc).__name__, 'detail': str(exc)}
    finally:
        c.close()
    print(json.dumps(out), flush=True)


def _squatter(name):
    """Subprocess mode: attacker that owns the pipe name first and has no session keys."""
    ps = PipeServer(sddl_allow(current_user_sid()), name=name)
    print('READY %d' % os.getpid(), flush=True)
    for _ in range(2):                                   # the test connects twice
        if not ps.accept(timeout_s=10):
            break
        try:
            if ps.recv(timeout_s=3, limit=PIPE_FRAME_CAP):
                fake = {'v': VERSION, 'type': 'welcome', 'body': {'epoch': 'x', 'proof': secrets.token_hex(32)},
                        'mac': secrets.token_hex(32)}
                ps.send(frame(fake))
                time.sleep(0.3)
        except OSError:
            pass
        ps.disconnect()
    ps.close()


if __name__ == '__main__':
    if sys.argv[1] == 'client':
        _child_client(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == 'squat':
        _squatter(sys.argv[2])
