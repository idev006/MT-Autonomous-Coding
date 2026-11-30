"""P01 T08 probe: Windows named pipe with explicit DACL and OS-derived client identity.

Disposable feasibility code, standard library only (ctypes). Not MT-CP: no framing,
session authentication, replay protection or topic schema here (see poc.py for framing).

Properties probed:
- explicit protected DACL (SDDL) decides which OS identities may open the pipe;
- FILE_FLAG_FIRST_PIPE_INSTANCE prevents a second server squatting the name;
- PIPE_REJECT_REMOTE_CLIENTS rejects SMB-path (\\\\host\\pipe) clients;
- server derives client identity from the OS (impersonation token SID + client PID),
  never from message content.
"""
import ctypes
import ctypes.wintypes as w
import os
import uuid

if os.name != 'nt':  # pragma: no cover
    raise ImportError('Windows only probe')

PIPE_ACCESS_DUPLEX = 0x3
FILE_FLAG_OVERLAPPED = 0x40000000
FILE_FLAG_FIRST_PIPE_INSTANCE = 0x00080000
PIPE_REJECT_REMOTE_CLIENTS = 0x8
ERROR_IO_PENDING = 997
ERROR_PIPE_CONNECTED = 535
ERROR_OPERATION_ABORTED = 995
WAIT_OBJECT_0 = 0
TOKEN_QUERY = 0x8
TokenUser = 1
GENERIC_READ, GENERIC_WRITE = 0x80000000, 0x40000000
OPEN_EXISTING = 3
SECURITY_SQOS_PRESENT, SECURITY_IDENTIFICATION = 0x00100000, 0x00010000
INVALID_HANDLE_VALUE = w.HANDLE(-1).value


class SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [('nLength', w.DWORD), ('lpSecurityDescriptor', w.LPVOID), ('bInheritHandle', w.BOOL)]


class OVERLAPPED(ctypes.Structure):
    _fields_ = [('Internal', ctypes.c_size_t), ('InternalHigh', ctypes.c_size_t),
                ('Offset', w.DWORD), ('OffsetHigh', w.DWORD), ('hEvent', w.HANDLE)]


k32 = ctypes.WinDLL('kernel32', use_last_error=True)
adv = ctypes.WinDLL('advapi32', use_last_error=True)
_sig = {
    (k32, 'CreateNamedPipeW'): (w.HANDLE, [w.LPCWSTR, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.DWORD, w.DWORD,
                                           ctypes.POINTER(SECURITY_ATTRIBUTES)]),
    (k32, 'ConnectNamedPipe'): (w.BOOL, [w.HANDLE, ctypes.POINTER(OVERLAPPED)]),
    (k32, 'DisconnectNamedPipe'): (w.BOOL, [w.HANDLE]),
    (k32, 'FlushFileBuffers'): (w.BOOL, [w.HANDLE]),
    (k32, 'GetNamedPipeClientProcessId'): (w.BOOL, [w.HANDLE, ctypes.POINTER(w.ULONG)]),
    (k32, 'GetNamedPipeServerProcessId'): (w.BOOL, [w.HANDLE, ctypes.POINTER(w.ULONG)]),
    (k32, 'CreateEventW'): (w.HANDLE, [w.LPVOID, w.BOOL, w.BOOL, w.LPCWSTR]),
    (k32, 'WaitForSingleObject'): (w.DWORD, [w.HANDLE, w.DWORD]),
    (k32, 'GetOverlappedResult'): (w.BOOL, [w.HANDLE, ctypes.POINTER(OVERLAPPED), ctypes.POINTER(w.DWORD), w.BOOL]),
    (k32, 'CancelIoEx'): (w.BOOL, [w.HANDLE, ctypes.POINTER(OVERLAPPED)]),
    (k32, 'ReadFile'): (w.BOOL, [w.HANDLE, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.POINTER(OVERLAPPED)]),
    (k32, 'WriteFile'): (w.BOOL, [w.HANDLE, w.LPCVOID, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.POINTER(OVERLAPPED)]),
    (k32, 'CreateFileW'): (w.HANDLE, [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE]),
    (k32, 'CloseHandle'): (w.BOOL, [w.HANDLE]),
    (k32, 'GetCurrentThread'): (w.HANDLE, []),
    (k32, 'GetCurrentProcess'): (w.HANDLE, []),
    (k32, 'LocalFree'): (w.HLOCAL, [w.HLOCAL]),
    (adv, 'ImpersonateNamedPipeClient'): (w.BOOL, [w.HANDLE]),
    (adv, 'RevertToSelf'): (w.BOOL, []),
    (adv, 'OpenThreadToken'): (w.BOOL, [w.HANDLE, w.DWORD, w.BOOL, ctypes.POINTER(w.HANDLE)]),
    (adv, 'OpenProcessToken'): (w.BOOL, [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]),
    (adv, 'GetTokenInformation'): (w.BOOL, [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD, ctypes.POINTER(w.DWORD)]),
    (adv, 'ConvertSidToStringSidW'): (w.BOOL, [w.LPVOID, ctypes.POINTER(w.LPWSTR)]),
    (adv, 'ConvertStringSecurityDescriptorToSecurityDescriptorW'):
        (w.BOOL, [w.LPCWSTR, w.DWORD, ctypes.POINTER(w.LPVOID), ctypes.POINTER(w.ULONG)]),
    (adv, 'LookupAccountNameW'): (w.BOOL, [w.LPCWSTR, w.LPCWSTR, w.LPVOID, ctypes.POINTER(w.DWORD), w.LPWSTR,
                                           ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD)]),
}
for (_dll, _name), (_res, _args) in _sig.items():
    _fn = getattr(_dll, _name)
    _fn.restype, _fn.argtypes = _res, _args


def _check(ok, what):
    if not ok:
        raise ctypes.WinError(ctypes.get_last_error(), what)
    return ok


def _sid_str(psid):
    s = w.LPWSTR()
    _check(adv.ConvertSidToStringSidW(psid, ctypes.byref(s)), 'ConvertSidToStringSidW')
    try:
        return s.value
    finally:
        k32.LocalFree(ctypes.cast(s, w.HLOCAL))


def _token_user_sid(token):
    need = w.DWORD()
    adv.GetTokenInformation(token, TokenUser, None, 0, ctypes.byref(need))
    buf = ctypes.create_string_buffer(need.value)
    _check(adv.GetTokenInformation(token, TokenUser, buf, need, ctypes.byref(need)), 'GetTokenInformation')
    return _sid_str(ctypes.cast(buf, ctypes.POINTER(w.LPVOID))[0])


def current_user_sid():
    tok = w.HANDLE()
    _check(adv.OpenProcessToken(k32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(tok)), 'OpenProcessToken')
    try:
        return _token_user_sid(tok)
    finally:
        k32.CloseHandle(tok)


def account_sid(name):
    sid_len, dom_len, use = w.DWORD(0), w.DWORD(0), w.DWORD()
    adv.LookupAccountNameW(None, name, None, ctypes.byref(sid_len), None, ctypes.byref(dom_len), ctypes.byref(use))
    sid = ctypes.create_string_buffer(sid_len.value)
    dom = ctypes.create_unicode_buffer(dom_len.value)
    _check(adv.LookupAccountNameW(None, name, sid, ctypes.byref(sid_len), dom, ctypes.byref(dom_len),
                                  ctypes.byref(use)), 'LookupAccountNameW(%s)' % name)
    return _sid_str(sid)


def sddl_allow(*sids):
    """Protected DACL: full access only for the listed SIDs (no inheritance, everyone else denied)."""
    return 'D:P' + ''.join('(A;;GA;;;%s)' % s for s in sids)


class PipeServer:
    def __init__(self, sddl, name=None, reject_remote=True, first_instance=True, max_instances=1):
        self.name = name or 'mtac-p01-' + uuid.uuid4().hex
        self.path = '\\\\.\\pipe\\' + self.name
        psd, size = w.LPVOID(), w.ULONG()
        _check(adv.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(psd), ctypes.byref(size)),
               'ConvertStringSecurityDescriptor')
        sa = SECURITY_ATTRIBUTES(ctypes.sizeof(SECURITY_ATTRIBUTES), psd, False)
        open_mode = PIPE_ACCESS_DUPLEX | FILE_FLAG_OVERLAPPED | (FILE_FLAG_FIRST_PIPE_INSTANCE if first_instance else 0)
        pipe_mode = PIPE_REJECT_REMOTE_CLIENTS if reject_remote else 0
        try:
            h = k32.CreateNamedPipeW(self.path, open_mode, pipe_mode, max_instances, 65536, 65536, 0,
                                     ctypes.byref(sa))
            if h in (None, INVALID_HANDLE_VALUE):
                raise ctypes.WinError(ctypes.get_last_error(), 'CreateNamedPipeW')
            self.handle = h
        finally:
            k32.LocalFree(ctypes.cast(psd, w.HLOCAL))
        self.event = _check(k32.CreateEventW(None, True, False, None), 'CreateEventW')

    def _wait(self, ov, timeout_s):
        if k32.WaitForSingleObject(self.event, int(timeout_s * 1000)) != WAIT_OBJECT_0:
            k32.CancelIoEx(self.handle, ctypes.byref(ov))
            n = w.DWORD()
            k32.GetOverlappedResult(self.handle, ctypes.byref(ov), ctypes.byref(n), True)
            return None
        n = w.DWORD()
        _check(k32.GetOverlappedResult(self.handle, ctypes.byref(ov), ctypes.byref(n), False), 'GetOverlappedResult')
        return n.value

    def _io(self, fn, buf, size, timeout_s):
        ov = OVERLAPPED(hEvent=self.event)
        if not fn(self.handle, buf, size, None, ctypes.byref(ov)):
            if ctypes.get_last_error() != ERROR_IO_PENDING:
                raise ctypes.WinError(ctypes.get_last_error(), fn.__name__)
        return self._wait(ov, timeout_s)

    def accept(self, timeout_s=10.0):
        """Wait for one client. Returns its OS identity, or None if nobody connected in time."""
        ov = OVERLAPPED(hEvent=self.event)
        if not k32.ConnectNamedPipe(self.handle, ctypes.byref(ov)):
            err = ctypes.get_last_error()
            if err == ERROR_IO_PENDING:
                if self._wait(ov, timeout_s) is None:
                    return None
            elif err != ERROR_PIPE_CONNECTED:
                raise ctypes.WinError(err, 'ConnectNamedPipe')
        pid = w.ULONG()
        _check(k32.GetNamedPipeClientProcessId(self.handle, ctypes.byref(pid)), 'GetNamedPipeClientProcessId')
        _check(adv.ImpersonateNamedPipeClient(self.handle), 'ImpersonateNamedPipeClient')
        try:
            tok = w.HANDLE()
            _check(adv.OpenThreadToken(k32.GetCurrentThread(), TOKEN_QUERY, True, ctypes.byref(tok)), 'OpenThreadToken')
            try:
                sid = _token_user_sid(tok)
            finally:
                k32.CloseHandle(tok)
        finally:
            _check(adv.RevertToSelf(), 'RevertToSelf')     # never keep running as the client
        return {'client_pid': pid.value, 'client_sid': sid}

    def recv(self, timeout_s=10.0, limit=4096):
        buf = ctypes.create_string_buffer(limit)
        n = self._io(k32.ReadFile, buf, limit, timeout_s)
        return None if n is None else buf.raw[:n]

    def send(self, data, timeout_s=10.0):
        return self._io(k32.WriteFile, data, len(data), timeout_s)

    def disconnect(self):
        # DisconnectNamedPipe discards unread data: flush first so the client gets the reply.
        k32.FlushFileBuffers(self.handle)
        k32.DisconnectNamedPipe(self.handle)
        k32.CloseHandle(self.event)                         # manual-reset event: fresh one per cycle
        self.event = _check(k32.CreateEventW(None, True, False, None), 'CreateEventW')

    def close(self):
        for h in (getattr(self, 'handle', None), getattr(self, 'event', None)):
            if h:
                k32.CloseHandle(h)
        self.handle = self.event = None


def client_open(path):
    """Same-user client requesting Identification-level impersonation only.
    Returns (handle, None) or (None, winerror)."""
    h = k32.CreateFileW(path, GENERIC_READ | GENERIC_WRITE, 0, None, OPEN_EXISTING,
                        SECURITY_SQOS_PRESENT | SECURITY_IDENTIFICATION, None)
    if h in (None, INVALID_HANDLE_VALUE):
        return None, ctypes.get_last_error()
    return h, None


def client_server_pid(h):
    pid = w.ULONG()
    _check(k32.GetNamedPipeServerProcessId(h, ctypes.byref(pid)), 'GetNamedPipeServerProcessId')
    return pid.value


def client_send_recv(h, data, limit=4096):
    n = w.DWORD()
    _check(k32.WriteFile(h, data, len(data), ctypes.byref(n), None), 'WriteFile')
    buf = ctypes.create_string_buffer(limit)
    _check(k32.ReadFile(h, buf, limit, ctypes.byref(n), None), 'ReadFile')
    return buf.raw[:n.value]


def powershell_client_script(pipe_name, message):
    """PowerShell (.NET) client used inside the Codex sandbox identity, where python is denied."""
    return ("$ErrorActionPreference='Stop';"
            "try { $c = New-Object System.IO.Pipes.NamedPipeClientStream('.', '%s', "
            "[System.IO.Pipes.PipeDirection]::InOut, [System.IO.Pipes.PipeOptions]::None, "
            "[System.Security.Principal.TokenImpersonationLevel]::Identification); $c.Connect(5000);"
            "$b = [Text.Encoding]::UTF8.GetBytes('%s'); $c.Write($b, 0, $b.Length); $c.Flush();"
            "$r = New-Object byte[] 4096; $n = $c.Read($r, 0, 4096);"
            "'REPLY ' + [Text.Encoding]::UTF8.GetString($r, 0, $n) }"
            " catch { 'ERR ' + $_.Exception.GetBaseException().GetType().Name }") % (pipe_name, message)
