# Task: prevent double bookings (requirement r-no-double-booking)

Implement `can_book(bookings, room, start, end)` in `booking.py`.

- `bookings` is a list of existing bookings. Each booking is a tuple `(room, start, end)`: a room name (`str`, may be Thai text such as `"ห้องประชุม 1"`) and two `datetime.datetime` values.
- Return `True` when the new booking `(room, start, end)` does not overlap any existing booking **of the same room**; otherwise return `False`.
- Two bookings overlap when each starts before the other ends. A booking that starts exactly when another ends (back to back) does **not** overlap.
- Bookings of other rooms never block the new booking. Room names are compared exactly as given.
- If `start` is not before `end` (zero or negative length), raise `ValueError`.
- Do not modify the `bookings` list.
- Use only the Python standard library. Keep the function in `booking.py`; you may add your own tests under `tests/`.
