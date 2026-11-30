"""TP-T10-04 (owner-approved host change, always reverted): does a running Qt app follow a live
Windows app-theme switch?

Parent: records HKCU ...\\Personalize\\AppsUseLightTheme, starts a Qt child, flips the value,
broadcasts WM_SETTINGCHANGE("ImmersiveColorSet") like the Settings app does, waits for the child
to report colorSchemeChanged, then restores the original value (in `finally`) and waits for the
change back. Lab tool.
"""
import ctypes
import ctypes.wintypes as w
import json
import subprocess
import sys
import threading
import time
import winreg

KEY = r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
CHILD = r'''
import sys, time
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
app = QApplication(sys.argv[:1])
hints = app.styleHints()
print('INIT', hints.colorScheme().name, flush=True)
hints.colorSchemeChanged.connect(lambda s: print('CHANGED', s.name, time.time(), flush=True))
QTimer.singleShot(40000, app.quit)
app.exec()
'''


def get():
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
        return winreg.QueryValueEx(k, 'AppsUseLightTheme')[0]


def put(v):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, 'AppsUseLightTheme', 0, winreg.REG_DWORD, v)


def broadcast():
    u32 = ctypes.WinDLL('user32', use_last_error=True)
    res = w.DWORD()
    u32.SendMessageTimeoutW(w.HWND(0xFFFF), 0x001A, 0, ctypes.c_wchar_p('ImmersiveColorSet'), 0x0002, 2000,
                            ctypes.byref(res))


def main():
    original = get()
    flipped = 0 if original else 1
    p = subprocess.Popen([sys.executable, '-c', CHILD], stdout=subprocess.PIPE, text=True)
    events = []
    threading.Thread(target=lambda: [events.append((time.time(), l.strip())) for l in p.stdout], daemon=True).start()
    out = {'case': 'TP-T10-04', 'original_apps_use_light': original}
    try:
        t_end = time.time() + 15
        while not any(e[1].startswith('INIT') for e in events) and time.time() < t_end:
            time.sleep(0.05)
        out['init'] = next((e[1] for e in events if e[1].startswith('INIT')), None)
        for label, value in (('switch', flipped), ('restore', original)):
            n0 = len(events)
            t0 = time.time()
            put(value)
            broadcast()
            while len(events) == n0 and time.time() - t0 < 10:
                time.sleep(0.02)
            new = events[n0:]
            out[label] = {'set_apps_use_light': value, 'observed': [e[1].split()[1] for e in new],
                          'latency_ms': round((new[0][0] - t0) * 1000, 1) if new else None}
            time.sleep(1.0)
    finally:
        if get() != original:
            put(original)
            broadcast()
        out['restored_value'] = get()
        out['restored_ok'] = out['restored_value'] == original
        p.kill()
        p.wait(10)
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    main()
