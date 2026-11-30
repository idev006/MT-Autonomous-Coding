"""TP-T10/T11 startup breakdown (lab only): time from OS process creation to a visible window.

Phases (ms since the process was created, from GetProcessTimes):
  script_start   bootloader + interpreter init done, first line of this script
  imports_done   PySide6 modules imported (Qt DLLs loaded)
  qapp_done      QApplication constructed
  window_exposed main window shown AND exposed (first frame can be presented)
Prints one JSON line and exits.
"""
import ctypes
import ctypes.wintypes as w


_k = ctypes.WinDLL('kernel32', use_last_error=True)
_k.GetCurrentProcess.restype = w.HANDLE              # 64-bit pseudo-handle; default c_int truncates it
_k.GetProcessTimes.argtypes = [w.HANDLE] + [ctypes.POINTER(w.FILETIME)] * 4
_k.GetSystemTimePreciseAsFileTime.argtypes = [ctypes.POINTER(w.FILETIME)]


def _since_creation_ms():
    k = _k
    c, e, kt, ut = (w.FILETIME() for _ in range(4))
    k.GetProcessTimes(k.GetCurrentProcess(), ctypes.byref(c), ctypes.byref(e), ctypes.byref(kt), ctypes.byref(ut))
    now = w.FILETIME()
    k.GetSystemTimePreciseAsFileTime(ctypes.byref(now))
    t = lambda f: (f.dwHighDateTime << 32) | f.dwLowDateTime
    return (t(now) - t(c)) / 1e4


class _PMC(ctypes.Structure):
    _fields_ = [('cb', w.DWORD), ('PageFaultCount', w.DWORD)] + \
        [(n, ctypes.c_size_t) for n in ('PeakWorkingSetSize', 'WorkingSetSize', 'QuotaPeakPagedPoolUsage',
                                        'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage', 'QuotaNonPagedPoolUsage',
                                        'PagefileUsage', 'PeakPagefileUsage')]


def _working_set_mb():
    psapi = ctypes.WinDLL('psapi')
    psapi.GetProcessMemoryInfo.argtypes = [w.HANDLE, ctypes.POINTER(_PMC), w.DWORD]
    pmc = _PMC()
    pmc.cb = ctypes.sizeof(_PMC)
    psapi.GetProcessMemoryInfo(_k.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
    return pmc.WorkingSetSize / 2**20


T = {'script_start': _since_creation_ms()}
import json  # noqa: E402
import sys  # noqa: E402

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QMainWindow  # noqa: E402

T['imports_done'] = _since_creation_ms()


def main():
    app = QApplication(sys.argv[:1])
    import os
    font = os.environ.get('MTAC_UI_FONT')             # mitigation test: a UI font that covers Thai
    if font:
        from PySide6.QtGui import QFont
        f = app.font()
        f.setFamilies([font])                          # primary family; no fallback search for Thai
        app.setFont(f)
        T['font_set'] = 1.0
    T['qapp_done'] = _since_creation_ms()
    win = QMainWindow()
    win.setWindowTitle('MTAC startup probe')
    import os
    ascii_only = os.environ.get('MTAC_LABEL_ASCII') == '1'   # font-fallback hypothesis test
    T['label'] = 0.0 if ascii_only else 1.0
    win.setCentralWidget(QLabel('MTAC startup 0123456789' if ascii_only else 'MTAC ภาษาไทย 0123456789'))
    win.resize(420, 120)
    win.show()

    def check():
        handle = win.windowHandle()
        if handle is not None and handle.isExposed():
            T['window_exposed'] = _since_creation_ms()
            T['ws_mb_at_window'] = _working_set_mb()

            def done():                                  # UI process memory after 2 s idle (AES-009 UI budget)
                T['ws_mb_idle_2s'] = _working_set_mb()
                print(json.dumps({k: round(v, 1) for k, v in T.items()} |
                                 {'frozen': bool(getattr(sys, 'frozen', False))}), flush=True)
                app.quit()
            QTimer.singleShot(2000, done)
        else:
            QTimer.singleShot(5, check)
    QTimer.singleShot(0, check)
    QTimer.singleShot(30000, app.quit)
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
