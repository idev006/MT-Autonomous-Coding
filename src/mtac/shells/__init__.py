"""Shells: thin clients of ApplicationPort (CLI now, Qt desktop at P10). A shell holds no business rules and never
reaches the database, Git, providers, engines, process runners or gate authority
(specs/v060/engine-boundaries.json `shell_forbidden`)."""
