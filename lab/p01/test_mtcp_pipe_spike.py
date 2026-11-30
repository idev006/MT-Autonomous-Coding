"""P01 T08 MT-CP framing + session auth over a Windows named pipe (TP-T08-01..07).

Every rejection is judged from the SERVER audit log and handler counter (trusted side), not
from what the client reports. Each negative case has a positive control in the same test.
"""
import json
import os
import socket
import struct
import subprocess
import sys
import threading
import time
import unittest

WINDOWS = os.name == 'nt'
if WINDOWS:
    from mtcp_pipe_spike import (Broker, ForgedServer, MtcpClient, MtcpServer, frame)
    from win_pipe_spike import current_user_sid, sddl_allow

HERE = os.path.dirname(os.path.abspath(__file__))
SPIKE = os.path.join(HERE, 'mtcp_pipe_spike.py')
BASE_PY = getattr(sys, '_base_executable', sys.executable)


@unittest.skipUnless(WINDOWS, 'Windows only probe')
class MtcpPipeTests(unittest.TestCase):
    def setUp(self):
        self.me, self.pid = current_user_sid(), os.getpid()
        self.broker = Broker()

    def server(self, **kw):
        s = MtcpServer(self.broker, sddl_allow(self.me), **kw).start()
        self.addCleanup(s.stop)
        return s

    def client(self, s, ttl=30.0, pid=None):
        sid, key = self.broker.issue(pid or self.pid, self.me, ttl)
        c = MtcpClient(s.path, self.pid, sid, key).connect()
        self.addCleanup(c.close)
        return c

    def reasons(self, s):
        return [a.get('reason') for a in s.audit if a['event'] == 'reject']

    def test_authenticated_roundtrip_identity_from_os(self):
        s = self.server()
        c = self.client(s)
        self.assertEqual(c.hello()['type'], 'welcome')
        r = c.call('ping', {'principal': 'S-1-5-18'})                # forged identity claim in payload
        self.assertEqual(r['type'], 'reply')
        acc = [a for a in s.audit if a['event'] == 'accept' and a['type'] == 'ping']
        self.assertEqual(acc[0]['pid'], self.pid)
        self.assertEqual(acc[0]['sid_os'], self.me)                    # from the OS, not the payload
        self.assertEqual(s.handled, 1)

    def test_malformed_frames_rejected_before_handler(self):           # COM-002 subset
        s = self.server()
        c = self.client(s)
        c.hello()
        bad = [b'{"v":"1.0","v":"1.0"}', b'{"v":"1.0","x":NaN}', b'[1,2]', b'\xff\xfe', b'{"v":' + b'[' * 40 + b']' * 40 + b'}']
        for payload in bad:
            c.send_raw(struct.pack('>I', len(payload)) + payload)
            self.assertEqual(c.recv()['code'], 'invalid_frame')
        self.assertEqual(c.call('ping', {})['type'], 'reply')           # control: stream still in sync
        self.assertEqual(s.handled, 1)
        c.send_raw(struct.pack('>I', 10 * 1024 * 1024))                # oversized header -> disconnect
        self.assertEqual(c.recv()['code'], 'invalid_frame')
        with self.assertRaises((EOFError, OSError)):
            c.recv()
        self.assertIn('length', self.reasons(s))

    def test_mac_replay_expiry_session_version(self):
        s = self.server(instances=2)                                    # second client below needs a free instance
        c = self.client(s)
        c.hello()
        self.assertEqual(c.call('ping', {}, tamper=True)['code'], 'denied')      # body changed after MAC
        ok = c.call('ping', {'n': 1})
        self.assertEqual(ok['type'], 'reply')                                     # control
        self.assertEqual(c.call('ping', {'n': 2}, ctr=c.ctr)['code'], 'denied')  # replayed counter
        stranger = MtcpClient(s.path, self.pid, 'nonexistent', b'k' * 32)
        stranger.h = c.h
        self.assertEqual(stranger.call('ping', {})['code'], 'denied')            # unknown session
        env = c.envelope('ping', {})
        env['v'] = '2.0'
        c.send_raw(frame(env))
        self.assertEqual(c.recv()['code'], 'unsupported_version')
        short = self.client(s, ttl=0.3)
        short.hello()
        time.sleep(0.5)
        self.assertEqual(short.call('ping', {})['code'], 'denied')               # expired
        for reason in ('bad_mac', 'replay', 'unknown_session', 'unsupported_version', 'expired'):
            self.assertIn(reason, self.reasons(s))
        self.assertEqual(s.handled, 1)

    def run_child(self, s, bind_to_child):
        p = subprocess.Popen([BASE_PY, '-I', SPIKE, 'client', s.path, str(self.pid)], stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, text=True, cwd=HERE)
        self.addCleanup(p.stdin.close)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait, 10)
        child_pid = int(p.stdout.readline().split()[1])
        sid, key = self.broker.issue(child_pid if bind_to_child else self.pid, self.me)
        p.stdin.write(json.dumps({'sid': sid, 'key': key.hex()}) + '\n')
        p.stdin.flush()
        return json.loads(p.stdout.readline())

    def test_session_bound_to_os_process(self):                        # stolen key is useless
        s = self.server()
        self.assertEqual(self.run_child(s, bind_to_child=True), {'hello': 'welcome', 'code': None, 'call': 'reply'})
        stolen = self.run_child(s, bind_to_child=False)
        self.assertEqual(stolen.get('code'), 'denied')
        self.assertIn('identity_mismatch', self.reasons(s))

    def test_forged_server_detected_before_and_after_send(self):     # COM-020 forged server
        name = 'mtac-p01-squat-' + os.urandom(6).hex()
        sq = subprocess.Popen([BASE_PY, '-I', SPIKE, 'squat', name], stdout=subprocess.PIPE, text=True, cwd=HERE)
        self.addCleanup(sq.stdout.close)
        self.addCleanup(sq.wait, 15)
        squat_pid = int(sq.stdout.readline().split()[1])
        sid, key = self.broker.issue(self.pid, self.me)
        path = '\\\\.\\pipe\\' + name
        with self.assertRaises(ForgedServer):                          # layer 1: server PID check
            MtcpClient(path, self.pid, sid, key).connect()
        c = MtcpClient(path, squat_pid, sid, key).connect()            # pretend PID check was fooled
        self.addCleanup(c.close)
        with self.assertRaises(ForgedServer):                          # layer 2: key-based proof
            c.hello()

    def test_concurrent_clients_no_cross_talk_and_epoch(self):
        s = self.server(instances=3)
        results, errors = {}, []

        def worker(i):
            try:
                c = self.client(s)
                c.hello()
                for n in range(20):
                    r = c.call('ping', {'i': i, 'n': n})
                    assert r['body']['sid'] == c.sid and r['body']['echo'] == {'i': i, 'n': n}
                results[i] = c.sid
                c.close()                                               # frees the instance for reuse
            except Exception as exc:  # noqa: BLE001
                errors.append(repr(exc))
        ts = [threading.Thread(target=worker, args=(i,)) for i in range(3)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(30)
        self.assertEqual(errors, [])
        self.assertEqual(len(set(results.values())), 3)
        self.assertEqual(s.handled, 60)
        c = self.client(s)
        c.hello()
        self.assertEqual(c.call('resume', {'epoch': c.epoch})['type'], 'resumed')          # control
        self.assertEqual(c.call('resume', {'epoch': 'old-epoch'})['code'], 'resync_required')

    def test_flood_rate_limited_control_lane_responsive_instances_bounded(self):  # COM-029 subset
        s = self.server(max_errors=8)
        ctl = self.server()                                             # separate control lane
        c = self.client(s)
        c.hello()
        junk = struct.pack('>I', 3) + b'{x}'
        lat = []
        for i in range(50):
            try:
                c.send_raw(junk)
                c.recv()
            except (EOFError, OSError):
                break
            if i % 5 == 0:
                k = self.client(ctl)
                t0 = time.perf_counter()
                k.hello()
                lat.append(time.perf_counter() - t0)
                k.close()
        self.assertIn('rate_limited', [a['event'] for a in s.audit])
        self.assertEqual(len([r for r in self.reasons(s) if r and r.startswith('frame:')]), 8)
        self.assertLess(max(lat), 1.0, lat)
        one = self.server(instances=1, idle_s=3.0)
        held = self.client(one)                                         # occupies the only instance
        sid, key = self.broker.issue(self.pid, self.me)
        with self.assertRaises(OSError) as cm:
            MtcpClient(one.path, self.pid, sid, key).connect(retries=5)
        self.assertEqual(cm.exception.args[0], 231)                     # ERROR_PIPE_BUSY: bounded clients
        held.close()

    def test_cross_project_query_and_subscription_denied(self):         # COM-013 (T08 runbook)
        s = self.server(instances=2)
        sid, key = self.broker.issue(self.pid, self.me, project='alpha')
        c = MtcpClient(s.path, self.pid, sid, key).connect()
        self.addCleanup(c.close)
        c.hello()
        self.assertEqual(c.call('query', {'project': 'alpha'})['type'], 'reply')      # control
        self.assertEqual(c.call('query', {'project': 'beta'})['code'], 'denied')
        self.assertEqual(c.call('subscribe', {'project': 'beta', 'after': 0})['code'], 'denied')
        self.assertEqual(self.reasons(s).count('cross_project'), 2)
        self.assertEqual(s.handled, 1)

    def test_push_then_reconnect_replays_missed_events_and_epoch_resync(self):
        s = self.server(instances=2)
        sid, key = self.broker.issue(self.pid, self.me, project='alpha')
        s.publish('beta', {'secret': 'other project'})                  # must never reach alpha
        c = MtcpClient(s.path, self.pid, sid, key).connect()
        c.hello()
        self.assertEqual(c.call('subscribe', {'project': 'alpha', 'after': 0})['type'], 'subscribed')
        for i in (1, 2, 3):
            s.publish('alpha', {'n': i})
        got = [c._verified(c.recv()) for _ in range(3)]                  # server push, MAC-verified
        self.assertEqual([(e['type'], e['seq'], e['body']['n']) for e in got],
                         [('event', 1, 1), ('event', 2, 2), ('event', 3, 3)])
        last, ctr, epoch = got[-1]['seq'], c.ctr, c.epoch
        c.close()                                                        # disconnect
        time.sleep(0.4)
        s.publish('alpha', {'n': 4})                                     # missed while offline
        s.publish('alpha', {'n': 5})
        r = MtcpClient(s.path, self.pid, sid, key).connect()             # reconnect, same session
        self.addCleanup(r.close)
        r.ctr = ctr                                                      # counter continues (replay guard)
        self.assertEqual(r.call('subscribe', {'project': 'alpha', 'after': last, 'epoch': epoch})['type'],
                         'subscribed')
        s.publish('alpha', {'n': 6})                                     # live after resume
        got2 = [r._verified(r.recv()) for _ in range(3)]
        self.assertEqual([e['seq'] for e in got2], [4, 5, 6])            # no gap, no duplicate
        self.assertTrue(all(e['project'] == 'alpha' for e in got + got2))
        stale = MtcpClient(s.path, self.pid, sid, key).connect()         # control: stale epoch
        self.addCleanup(stale.close)
        stale.ctr = r.ctr + 10
        self.assertEqual(stale.call('subscribe', {'project': 'alpha', 'after': 0, 'epoch': 'old'})['code'],
                         'resync_required')

    def test_idle_connection_dropped(self):
        s = self.server(idle_s=0.5)
        c = self.client(s)
        time.sleep(1.2)
        with self.assertRaises((EOFError, OSError)):
            c.hello()
        self.assertIn('idle_disconnect', [a['event'] for a in s.audit])


class LoopbackTcpComparison(unittest.TestCase):
    """TP-T08-07 (ADR-020 input): loopback TCP accepts any local process before authentication and
    yields no OS identity (only an address), unlike the pipe's DACL + client PID/SID."""

    def test_tcp_accepts_unauthenticated_local_peer_without_identity(self):
        srv = socket.socket()
        srv.bind(('127.0.0.1', 0))
        srv.listen(1)
        self.addCleanup(srv.close)
        port = srv.getsockname()[1]
        p = subprocess.Popen([BASE_PY, '-I', '-c', 'import socket,sys; s=socket.create_connection(("127.0.0.1",%d)); '
                              's.sendall(b"hi"); s.recv(1)' % port])
        self.addCleanup(p.wait, 10)
        srv.settimeout(10)
        conn, peer = srv.accept()
        self.addCleanup(conn.close)
        self.assertEqual(conn.recv(2), b'hi')             # accepted and read before any auth
        self.assertEqual(peer[0], '127.0.0.1')            # identity available: an address only
        self.assertFalse(hasattr(conn, 'getpeercred'))
        conn.sendall(b'x')


if __name__ == '__main__':
    unittest.main()
