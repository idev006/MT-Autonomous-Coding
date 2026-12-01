"""Ports: typed contracts between shells, core, engines and providers (blueprint §4.1, §4.4; MT-CP §2–3, §7).

Pure like the domain: no clock, filesystem, environment, database, Qt or provider code. Identity, time and
cancellation are passed in. Contracts carry proposals and evidence references; nothing here can accept,
approve or pass a gate (engine_forbidden: gate_authority, specs/v060/engine-boundaries.json).
"""
