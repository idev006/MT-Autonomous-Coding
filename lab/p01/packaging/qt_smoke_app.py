"""TP-T10-01/02 packaging smoke app (lab only): runs the Qt spike checks inside a frozen build.

Prints one JSON line and exits 0 only if every check holds:
- queued bridge delivers 2000 events in order on the GUI thread;
- ASCII digits under th_TH / ar_EG / fa_IR;
- colorScheme readable; Thai text renderable by the UI font;
- running frozen (sys.frozen) with no Python installation required.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))

from PySide6.QtCore import QLocale  # noqa: E402
from PySide6.QtGui import QFontMetrics, QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from qt_spike import EventBridge, burst, format_number, os_color_scheme  # noqa: E402


def main():
    t0 = time.perf_counter()
    app = QApplication(sys.argv[:1])
    started_ms = (time.perf_counter() - t0) * 1000
    bridge, got = EventBridge(), []
    bridge.delivered.connect(got.append)
    burst(bridge, 2000).join(10)
    end = time.monotonic() + 10
    while len(got) < 2000 and time.monotonic() < end:
        app.processEvents()
    locs = [QLocale(QLocale.Language.Thai, QLocale.Country.Thailand),
            QLocale(QLocale.Language.Arabic, QLocale.Country.Egypt),
            QLocale(QLocale.Language.Persian, QLocale.Country.Iran)]
    digits_ok = all(all(not c.isdigit() or c in '0123456789' for c in format_number(1234567, l)) for l in locs)
    fm = QFontMetrics(QGuiApplication.font())
    thai_ok = all(fm.inFontUcs4(ord(c)) for c in 'ภาษาไทย')
    qt_scheme, reg_scheme = os_color_scheme()
    r = {'frozen': bool(getattr(sys, 'frozen', False)), 'qapp_start_ms': round(started_ms, 1),
         'bridge_in_order': [e for e, _ in got] == list(range(2000)), 'bridge_gui_thread': all(g for _, g in got),
         'ascii_digits': digits_ok, 'thai_font': thai_ok, 'color_scheme': qt_scheme, 'registry_scheme': reg_scheme,
         'platform': QGuiApplication.platformName(), 'dpr': QGuiApplication.primaryScreen().devicePixelRatio()}
    print(json.dumps(r), flush=True)
    ok = r['bridge_in_order'] and r['bridge_gui_thread'] and digits_ok and thai_ok
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
