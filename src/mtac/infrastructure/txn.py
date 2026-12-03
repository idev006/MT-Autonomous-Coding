"""Transaction sharing for the trusted SQLite stores (WP-P04-05, WP-P04-07).

Each store method can run inside a caller's open transaction (`tx=`), so the facade commits a research, lesson or
memory change together with its receipt and events, or not at all. Without `tx` the method opens its own.
"""


class Given:
    """Use the caller's open transaction as a context manager without committing or rolling it back."""

    def __init__(self, tx):
        self._tx = tx

    def __enter__(self):
        return self._tx

    def __exit__(self, *exc):
        return False


def scope(store, tx, write):
    """The caller's transaction, or a new write transaction / read snapshot of `store`."""
    if tx is not None:
        if write:
            tx._write()                                     # a read snapshot cannot be used for a write
        return Given(tx)
    return store.transaction() if write else store.read()
