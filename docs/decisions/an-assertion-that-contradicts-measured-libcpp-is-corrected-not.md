---
title: "An assertion that contradicts measured libc++ is corrected, not defended"
kind: "decision"
summary: "A landed test's assertion that contradicts measured libc++ ground truth is corrected in place with the measured values in a comment — that is the honest path, not a loosening."
tags: [pycxx, streams, eofbit, assertions, libc, tests]
created: "2026-12-19T01:19:19.575Z"
updated: "2026-12-19T01:19:19.575Z"
---
When new stream-state code makes a landed test's assertion fail, the deciding question is not "who owns the file" but "which oracle wrote the line". `tests/test_std_cppstd_pure_input.py` asserted `stream.good()` right after a `getline()` that read `istringstream("head/tail\nlast")` to its buffer end — a line written under the old model where `eof()` was derived from failure rather than a real bit. The streams retry measured this machine's clang++/libc++ — `good()==0, eof()==1, fail()==0` after that read — so the assertion was stale, not the code wrong.

## The grant protocol

The house rule ("never delete or loosen an assertion to make it pass") does not forbid correcting a test against measured ground truth — it forbids relaxing one to hide a failure. The granted path, reusable anywhere:

1. The worker measures the real library on the machine (`clang++`/libc++), not a memory of the standard.
2. The correction is one line, and the new assertion names the measured values in a comment — the next reader must see which oracle wrote it.
3. The commit message says the assertion was corrected against measured libc++ behaviour, not relaxed.
4. Everything else in the test must still pass under the new semantics; if more than the one line breaks, the code is suspect again.

```text
old: assert stream.good()          # eof() was once derived from failure
new: assert stream.eof() and not stream.fail()
     # measured on this machine's libc++: eof set by the read
     # reaching the buffer end, fail not set
```
