"""P01 T10 probe: PySide6 queued-signal bridge, Arabic-digit formatting and OS theme.

Disposable feasibility code (lab-only dependency: lab/p01/requirements-lab.txt).
No packaging/installer here; that remains NOT_RUN.
"""
import threading

from PySide6.QtCore import QLocale, QObject, QThread, Qt, Signal, Slot
from PySide6.QtGui import QGuiApplication

_DIGITS = {}
for _zero in (0x0660, 0x06F0, 0x0966, 0x09E6, 0x0E50, 0xFF10):   # Arabic-Indic, Persian, Devanagari, Bengali, Thai, fullwidth
    for _i in range(10):
        _DIGITS[_zero + _i] = ord('0') + _i


def format_number(value, locale: QLocale) -> str:
    """Locale grouping/decimal marks, but always ASCII digits 0-9 (AES-011).
    Presentation only: never applied to source evidence or user-entered text."""
    return locale.toString(value).translate(_DIGITS)


class EventBridge(QObject):
    """Core-side events arrive on any thread; delivery to widgets is queued onto the GUI thread."""
    delivered = Signal(object)

    def __init__(self):
        super().__init__()
        self._incoming.connect(self._on_gui, Qt.ConnectionType.QueuedConnection)

    _incoming = Signal(object)

    def publish(self, event):          # callable from any thread
        self._incoming.emit(event)

    @Slot(object)
    def _on_gui(self, event):
        self.delivered.emit((event, QThread.currentThread() is QGuiApplication.instance().thread()))


def burst(bridge: EventBridge, n: int):
    t = threading.Thread(target=lambda: [bridge.publish(i) for i in range(n)], daemon=True)
    t.start()
    return t


def os_color_scheme():
    """Qt's view (Light/Dark/Unknown) and the Windows registry's view, independently."""
    qt = QGuiApplication.styleHints().colorScheme().name
    reg = None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as k:
            reg = 'Light' if winreg.QueryValueEx(k, 'AppsUseLightTheme')[0] else 'Dark'
    except (ImportError, OSError):
        pass
    return qt, reg
