"""Trusted core (blueprint §3, §4.1, §7; MT-CP §3): the only writer of state. Depends on ports, domain and the
communication registry only; concrete stores, providers, engines and shells are injected by the composition root."""
