# P01 local test evidence

Command: `python -m unittest discover -s lab/p01 -v`

Python 3.13.5
Linux 6.18.57 x86_64
SQLite 3.46.1

```text
test_byte_limit (test_poc.BufferTests.test_byte_limit) ... ok
test_count_limit (test_poc.BufferTests.test_count_limit) ... ok
test_invalid (test_poc.FrameTests.test_invalid) ... ok
test_lengths (test_poc.FrameTests.test_lengths) ... ok
test_valid (test_poc.FrameTests.test_valid) ... ok
test_commit_replay (test_poc.JournalTests.test_commit_replay) ... ok
test_duplicate_and_conflict (test_poc.JournalTests.test_duplicate_and_conflict) ... ok
test_invalid_cursor (test_poc.JournalTests.test_invalid_cursor) ... ok
test_paged_replay (test_poc.JournalTests.test_paged_replay) ... ok
test_project_partition (test_poc.JournalTests.test_project_partition) ... ok
test_restart (test_poc.JournalTests.test_restart) ... ok
test_rollback (test_poc.JournalTests.test_rollback) ... ok

----------------------------------------------------------------------
Ran 12 tests in 0.116s

OK
```

Source hashes:

```text
2614e9d63773ef92c103c80a07f9af1110a4d88fed665b9e30e2240a38283593  lab/p01/poc.py
35e7923a4ad7e3a4a835438c3adf3fac469588811042dd74b1c8a5c0671511a9  lab/p01/test_poc.py
```
