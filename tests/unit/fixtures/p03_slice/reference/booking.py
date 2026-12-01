"""Reference implementation for the offline dry run only. It is NEVER placed in an agent workspace."""


def can_book(bookings, room, start, end):
    if not start < end:
        raise ValueError('start must be before end')
    return not any(r == room and start < b_end and b_start < end for r, b_start, b_end in bookings)
