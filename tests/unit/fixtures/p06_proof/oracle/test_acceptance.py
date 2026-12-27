"""Protected acceptance suite of the synthetic P06 multi-task proof (one test per plan task)."""
import unittest


class Acceptance(unittest.TestCase):
    def test_model(self):
        from booking_model import overlaps
        self.assertTrue(overlaps((9, 10), (9.5, 11)))
        self.assertFalse(overlaps((9, 10), (10, 11)))

    def test_store(self):
        from booking_store import Store
        s = Store()
        self.assertTrue(s.add('A', 9, 10))
        self.assertFalse(s.add('A', 9.5, 10.5))
        self.assertTrue(s.add('A', 10, 11))
        self.assertTrue(s.add('ห้อง B', 9, 10))

    def test_service(self):
        from booking_service import book
        from booking_store import Store
        s = Store()
        self.assertEqual(book(s, 'A', 9, 10), 'booked')
        self.assertEqual(book(s, 'A', 9, 10), 'refused')
        with self.assertRaises(ValueError):
            book(s, 'A', 10, 9)
