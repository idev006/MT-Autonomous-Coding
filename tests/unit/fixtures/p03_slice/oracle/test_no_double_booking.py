"""Acceptance tests for r-no-double-booking (P03 vertical slice). Protected oracle: the agent never sees this file."""
import unittest
from datetime import datetime

from booking import can_book


def at(hour, minute=0):
    return datetime(2026, 12, 7, hour, minute)


ROOM_1 = 'ห้องประชุม 1'
ROOM_2 = 'ห้องประชุม 2'


class NoDoubleBooking(unittest.TestCase):
    def test_empty_calendar_is_free(self):
        self.assertIs(can_book([], ROOM_1, at(9), at(10)), True)

    def test_overlapping_booking_in_the_same_room_is_refused(self):
        existing = [(ROOM_1, at(9), at(10))]
        self.assertIs(can_book(existing, ROOM_1, at(9, 30), at(10, 30)), False)
        self.assertIs(can_book(existing, ROOM_1, at(8, 30), at(9, 30)), False)

    def test_new_booking_inside_an_existing_one_is_refused(self):
        self.assertIs(can_book([(ROOM_1, at(9), at(12))], ROOM_1, at(10), at(11)), False)

    def test_existing_booking_inside_the_new_one_is_refused(self):
        self.assertIs(can_book([(ROOM_1, at(10), at(11))], ROOM_1, at(9), at(12)), False)

    def test_same_time_slot_is_refused(self):
        self.assertIs(can_book([(ROOM_1, at(9), at(10))], ROOM_1, at(9), at(10)), False)

    def test_back_to_back_bookings_are_allowed(self):
        existing = [(ROOM_1, at(9), at(10))]
        self.assertIs(can_book(existing, ROOM_1, at(10), at(11)), True)
        self.assertIs(can_book(existing, ROOM_1, at(8), at(9)), True)

    def test_another_room_at_the_same_time_is_allowed(self):
        existing = [(ROOM_1, at(9), at(10))]
        self.assertIs(can_book(existing, ROOM_2, at(9), at(10)), True)

    def test_zero_or_negative_length_is_rejected(self):
        with self.assertRaises(ValueError):
            can_book([], ROOM_1, at(10), at(10))
        with self.assertRaises(ValueError):
            can_book([], ROOM_1, at(11), at(10))

    def test_existing_bookings_are_not_changed(self):
        existing = [(ROOM_1, at(9), at(10)), (ROOM_2, at(13), at(14))]
        before = list(existing)
        can_book(existing, ROOM_1, at(10), at(11))
        can_book(existing, ROOM_1, at(9), at(10))
        self.assertEqual(existing, before)
