"""Windows known folders and handle-level path facts (ctypes, standard library only).

Used by PathManager bootstrap (blueprint §4.2: resolve the OS config root by platform convention
before any configuration is read). ADR-026 targets Windows x64, so `platformdirs` is not needed.
"""
import ctypes
import ctypes.wintypes as w
import os
import uuid
from pathlib import Path

if os.name != 'nt':  # pragma: no cover - the v1.0 target is Windows (ADR-026)
    raise ImportError('mtac.platform.winfolders is Windows-only')

FOLDERID_LocalAppData = uuid.UUID('{F1B32785-6FBA-4FCF-9D55-7B8E7F157091}')
FILE_ATTRIBUTE_REPARSE_POINT = 0x400


class _GUID(ctypes.Structure):
    _fields_ = [('Data1', w.DWORD), ('Data2', w.WORD), ('Data3', w.WORD), ('Data4', w.BYTE * 8)]

    @classmethod
    def from_uuid(cls, u):
        g = cls()
        g.Data1, g.Data2, g.Data3 = u.fields[0], u.fields[1], u.fields[2]
        rest = u.bytes[8:]
        for i in range(8):
            g.Data4[i] = rest[i]
        return g


_shell32 = ctypes.WinDLL('shell32', use_last_error=True)
_ole32 = ctypes.WinDLL('ole32')
_k32 = ctypes.WinDLL('kernel32', use_last_error=True)
_shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(_GUID), w.DWORD, w.HANDLE, ctypes.POINTER(w.LPWSTR)]
_shell32.SHGetKnownFolderPath.restype = ctypes.c_long
_ole32.CoTaskMemFree.argtypes = [w.LPVOID]
_k32.GetFinalPathNameByHandleW.argtypes = [w.HANDLE, w.LPWSTR, w.DWORD, w.DWORD]
_k32.GetFinalPathNameByHandleW.restype = w.DWORD


def known_folder(folder_id=FOLDERID_LocalAppData):
    """Absolute path of a Windows known folder (no environment-variable dependency)."""
    out = w.LPWSTR()
    hr = _shell32.SHGetKnownFolderPath(ctypes.byref(_GUID.from_uuid(folder_id)), 0, None, ctypes.byref(out))
    if hr != 0:
        raise OSError('SHGetKnownFolderPath failed: 0x%08X' % (hr & 0xFFFFFFFF))
    try:
        return Path(out.value)
    finally:
        _ole32.CoTaskMemFree(out)


def final_path_of_fd(fd):
    """Final (reparse-resolved) path of an open file descriptor, via its OS handle."""
    import msvcrt
    handle = msvcrt.get_osfhandle(fd)
    buf = ctypes.create_unicode_buffer(32768)
    n = _k32.GetFinalPathNameByHandleW(handle, buf, len(buf), 0)
    if n == 0:
        raise ctypes.WinError(ctypes.get_last_error())
    text = buf.value
    if text.startswith('\\\\?\\UNC\\'):
        text = '\\\\' + text[8:]
    elif text.startswith('\\\\?\\'):
        text = text[4:]
    return Path(text)


def is_reparse_point(path):
    try:
        return bool(os.lstat(path).st_file_attributes & FILE_ATTRIBUTE_REPARSE_POINT)
    except FileNotFoundError:
        return False
