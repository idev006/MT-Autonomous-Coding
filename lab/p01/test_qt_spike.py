"""P01 T10 Qt probes. Skipped (not passed) when PySide6 is not installed."""
import os
import sys
import time
import unittest

try:
    from PySide6.QtCore import QLocale, QTimer
    from PySide6.QtWidgets import QApplication
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

if HAVE_QT:
    from qt_spike import EventBridge, burst, format_number, os_color_scheme


@unittest.skipUnless(HAVE_QT, 'PySide6 not installed (lab/p01/requirements-lab.txt)')
class QtSpikeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv[:1])

    def pump_until(self, cond, timeout=10.0):
        end = time.monotonic() + timeout
        while not cond() and time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.001)
        return cond()

    def test_queued_bridge_delivers_in_order_on_gui_thread(self):
        bridge, got = EventBridge(), []
        bridge.delivered.connect(got.append)
        n = 5000
        burst(bridge, n).join(10)
        self.assertTrue(self.pump_until(lambda: len(got) == n), len(got))
        self.assertEqual([e for e, _ in got], list(range(n)))          # no gap, no reorder
        self.assertTrue(all(on_gui for _, on_gui in got))              # GUI thread only

    def test_arabic_digits_under_thai_and_arabic_locales(self):
        th = QLocale(QLocale.Language.Thai, QLocale.Country.Thailand)
        ar = QLocale(QLocale.Language.Arabic, QLocale.Country.Egypt)
        for loc in (th, ar):
            s = format_number(1234567, loc)
            self.assertTrue(all(not c.isdigit() or c in '0123456789' for c in s), (loc.name(), s))
            self.assertEqual(''.join(c for c in s if c.isdigit()), '1234567')
        self.assertNotEqual(ar.toString(1234567), format_number(1234567, ar))  # Qt itself emits non-ASCII digits
        self.assertEqual(format_number(-42, th).replace('−', '-'), '-42')

    @unittest.skipUnless(os.name == 'nt' and os.environ.get('QT_QPA_PLATFORM', '') in ('', 'windows'),
                         'needs the native Windows platform plugin')
    def test_qt_color_scheme_matches_registry(self):
        qt, reg = os_color_scheme()
        self.assertIn(reg, ('Light', 'Dark'))
        self.assertEqual(qt, reg)


if __name__ == '__main__':
    unittest.main()
