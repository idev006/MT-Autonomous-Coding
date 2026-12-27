"""Engine section (TD-002, TD-005): specialized engines behind `mtac.ports.engine.EnginePort`.

Engines import only `mtac.ports`, `mtac.domain` and the standard library (TD-005 item 4, architecture test). They
return proposals; the trusted core captures, verifies, gates and changes state. `registry.py` is the single list of
engine factories and only the composition root (`mtac.bootstrap`) reads it.
"""
