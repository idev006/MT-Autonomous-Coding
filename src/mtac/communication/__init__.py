"""Communication tier (specs/v060/engine-boundaries.json `logical_tiers`): MT-CP v1.0 framing, envelope codec,
version negotiation and the topic registry. Pure: bytes in, typed port objects out; no I/O, clock or OS calls.
Authorization is not done here (the dispatcher does it with the transport-authenticated Caller)."""
