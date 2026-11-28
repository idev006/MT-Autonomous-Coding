# P00 local validation — transport/runtime revision
Environment: Linux, Python 3.13.5, Git 2.47.3. Windows x64 and actual Codex not tested.

- Six original v0.5.0 source documents: exact byte comparison PASS.
- 23 indexed deliverables: presence and minimum size check PASS (not proof of implementation).
- 74 unique expected RTM IDs: PASS, original matrix unchanged.
- Root MIT LICENSE and ADR-022 retained; owner runtime decision ADR-024 recorded.
- Basic credential pattern scan PASS (limited, not full security audit); public scope restricted to project-owned sanitized foundation.
- Remote smoke test read/write succeeded; expected main parent dc8715e903490cd42b0086caa0f98f40bc8c9cc8. Direct Git DNS failed; connector transport exception ADR-025.
- Local candidate must be committed and checked against SHA-256 manifest; remote full-tree/ref verification and receipt pending at candidate creation.
- All implementation, live provider, Windows, IPC and CI tests NOT RUN. P01 cannot begin until G00 remote verification.
