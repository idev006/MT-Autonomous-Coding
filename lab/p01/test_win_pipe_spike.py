"""P01 T08 named-pipe probes (same identity). Skipped (not passed) on non-Windows hosts."""
import json
import os
import subprocess
import sys
import threading
import unittest

WINDOWS = os.name == 'nt'
if WINDOWS:
    from win_pipe_spike import PipeServer, client_open, current_user_sid, sddl_allow

SYSTEM_SID = 'S-1-5-18'
HERE = os.path.dirname(os.path.abspath(__file__))
# The venv python.exe is a redirector (extra PID); use the real interpreter for PID checks.
BASE_PY = getattr(sys, '_base_executable', sys.executable)

CLIENT = r'''
import json, os, sys
sys.path.insert(0, sys.argv[1])
from win_pipe_spike import client_open, client_send_recv, client_server_pid
h, err = client_open(sys.argv[2])
if h is None:
    print(json.dumps({"error": err})); sys.exit(0)
server_pid = client_server_pid(h)          # verify the server end BEFORE sending anything
forged = json.dumps({"source": "core", "principal": "S-1-5-18", "topic": "gate.passed"}).encode()
reply = client_send_recv(h, forged)
print(json.dumps({"pid": os.getpid(), "server_pid": server_pid, "reply": reply.decode()}))
'''


def run_client(path):
    out = subprocess.run([BASE_PY, '-I', '-c', CLIENT, HERE, path], capture_output=True, text=True, timeout=30)
    lines = out.stdout.strip().splitlines()
    if not lines:
        raise AssertionError('client produced no result: ' + out.stderr[-800:])
    return json.loads(lines[-1])


@unittest.skipUnless(WINDOWS, 'Windows only probe')
class NamedPipeTests(unittest.TestCase):
    def setUp(self):
        self.me = current_user_sid()

    def serve(self, server, policy, results):
        ident = server.accept(timeout_s=15)
        results['ident'] = ident
        if ident:
            msg = server.recv()
            results['payload'] = msg
            ok = ident['client_sid'] in policy                  # authorize on OS identity only
            server.send(b'ALLOW' if ok else b'DENY')
            server.disconnect()

    def test_identity_comes_from_os_not_payload(self):
        server = PipeServer(sddl_allow(self.me, SYSTEM_SID))
        self.addCleanup(server.close)
        results = {}
        t = threading.Thread(target=self.serve, args=(server, {self.me}, results))
        t.start()
        got = run_client(server.path)
        t.join(20)
        self.assertNotIn('error', got)
        self.assertEqual(got['server_pid'], os.getpid())          # client can verify the server end
        self.assertEqual(results['ident']['client_pid'], got['pid'])
        self.assertEqual(results['ident']['client_sid'], self.me)
        self.assertIn(b'S-1-5-18', results['payload'])            # forged principal was sent...
        self.assertNotEqual(results['ident']['client_sid'], SYSTEM_SID)   # ...and ignored
        self.assertEqual(got['reply'], 'ALLOW')

    def test_first_instance_flag_blocks_name_squatting(self):
        server = PipeServer(sddl_allow(self.me), max_instances=4)
        self.addCleanup(server.close)
        # Control: without the flag a second instance of the same name IS creatable,
        # so the denial below is caused by FILE_FLAG_FIRST_PIPE_INSTANCE, not by limits.
        second = PipeServer(sddl_allow(self.me), name=server.name, first_instance=False, max_instances=4)
        second.close()
        with self.assertRaises(OSError) as cm:
            PipeServer(sddl_allow(self.me), name=server.name, first_instance=True, max_instances=4)
        self.assertEqual(cm.exception.winerror, 5)                # ERROR_ACCESS_DENIED

    def test_dacl_without_operator_denies_operator(self):
        server = PipeServer(sddl_allow(SYSTEM_SID))              # operator not listed
        self.addCleanup(server.close)
        h, err = client_open(server.path)
        self.assertIsNone(h)
        self.assertEqual(err, 5)
        self.assertIsNone(server.accept(timeout_s=0.5))

    def test_remote_path_rejected(self):
        # Control: without the flag, the SMB loopback path must really connect, otherwise
        # the negative result would prove nothing.
        control = PipeServer(sddl_allow(self.me, SYSTEM_SID), reject_remote=False)
        self.addCleanup(control.close)
        remote = '\\\\127.0.0.1\\pipe\\' + control.name
        h, err = client_open(remote)
        if h is None:
            self.skipTest('SMB loopback control could not connect (winerror %s); inconclusive' % err)
        from win_pipe_spike import k32
        k32.CloseHandle(h)
        server = PipeServer(sddl_allow(self.me, SYSTEM_SID), reject_remote=True)
        self.addCleanup(server.close)
        h, err = client_open('\\\\127.0.0.1\\pipe\\' + server.name)
        self.assertIsNone(h, 'remote client accepted despite PIPE_REJECT_REMOTE_CLIENTS')
        self.assertIsNotNone(err)
        self.assertIsNone(server.accept(timeout_s=0.5))


if __name__ == '__main__':
    unittest.main()
