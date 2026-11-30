"""Benign process-tree fixture for win_job_spike. Synthetic; touches no files or network.

Modes:
  tree N     spawn a sleeper plus a subtree of depth N-1, relay 'PID n' lines, print READY, sleep
  sleep      print own PID and READY, then sleep
  breakaway  try to start a child with CREATE_BREAKAWAY_FROM_JOB; print DENIED <err> or
             BREAKAWAY_CREATED <pid>
  supervise  own a JobTree, start 'tree 2', relay PIDs and READY, then hard-exit (os._exit)
  hang       start a sleeper, print READY, then block forever reading stdin (hung parent, ADV-20)
  flood      start a sleeper, print READY, then write telemetry lines to stdout without pause
  writehandle H  write b'X' to inherited handle value H if it is a pipe; print WROTE/NOT_PIPE/INVALID <err>
"""
import os
import subprocess
import sys
import time

SLEEP_S = 120
CREATE_BREAKAWAY_FROM_JOB = 0x01000000


def emit(line):
    sys.stdout.write(line + '\n')
    sys.stdout.flush()


def spawn(*args, **kw):
    return subprocess.Popen([sys.executable, '-I', os.path.abspath(__file__), *args],
                            stdout=subprocess.PIPE, text=True, **kw)


def relay(proc):
    for line in proc.stdout:
        line = line.strip()
        if line == 'READY':
            return
        emit(line)
    raise SystemExit('child ended before READY')


def main(argv):
    mode = argv[0]
    if mode == 'sleep':
        emit('PID %d' % os.getpid())
        emit('READY')
        time.sleep(SLEEP_S)
    elif mode == 'tree':
        depth = int(argv[1])
        emit('PID %d' % os.getpid())
        children = [spawn('sleep')]
        if depth > 1:
            children.append(spawn('tree', str(depth - 1)))
        for child in children:
            relay(child)
        emit('READY')
        time.sleep(SLEEP_S)
    elif mode == 'breakaway':
        try:
            child = subprocess.Popen([sys.executable, '-I', os.path.abspath(__file__), 'sleep'],
                                     creationflags=CREATE_BREAKAWAY_FROM_JOB, stdout=subprocess.DEVNULL)
        except OSError as exc:
            emit('DENIED %s' % getattr(exc, 'winerror', exc.errno))
        else:
            # Creation succeeded: the child left *some* job (e.g. a venv redirector's nested
            # job that allows breakaway). The test decides whether it left the supervisor's job.
            emit('BREAKAWAY_CREATED %d' % child.pid)
        emit('READY')
    elif mode == 'supervise':
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from win_job_spike import JobTree, read_ready
        job = JobTree(kill_on_close=True)
        proc = job.spawn([sys.executable, '-I', os.path.abspath(__file__), 'tree', '2'],
                         stdout=subprocess.PIPE, text=True)
        for pid in read_ready(proc):
            emit('PID %d' % pid)
        emit('READY')
        sys.stdin.readline()          # wait for the test to open its watch handles
        os._exit(9)                   # abrupt supervisor death; no cleanup code runs
    elif mode in ('hang', 'flood'):
        emit('PID %d' % os.getpid())
        child = spawn('sleep')
        relay(child)
        emit('READY')
        if mode == 'hang':
            sys.stdin.read()                  # never returns: nobody writes or closes our stdin
        n = 0
        while True:
            n += 1
            sys.stdout.write('{"seq":%d,"type":"telemetry","pad":"%s"}\n' % (n, 'x' * 200))
    elif mode == 'writehandle':
        import ctypes
        import ctypes.wintypes as w
        k32 = ctypes.WinDLL('kernel32', use_last_error=True)
        k32.GetFileType.argtypes, k32.GetFileType.restype = [w.HANDLE], w.DWORD
        k32.GetHandleInformation.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
        k32.WriteFile.argtypes = [w.HANDLE, w.LPCVOID, w.DWORD, ctypes.POINTER(w.DWORD), w.LPVOID]
        h, flags = w.HANDLE(int(argv[1])), w.DWORD()
        if not k32.GetHandleInformation(h, ctypes.byref(flags)):
            emit('INVALID %d' % ctypes.get_last_error())
        elif k32.GetFileType(h) != 3:         # FILE_TYPE_PIPE
            emit('NOT_PIPE')
        else:
            n = w.DWORD()
            ok = k32.WriteFile(h, b'X', 1, ctypes.byref(n), None)
            emit('WROTE' if ok else 'WRITE_FAILED %d' % ctypes.get_last_error())
    else:
        raise SystemExit('unknown mode')


if __name__ == '__main__':
    main(sys.argv[1:])
