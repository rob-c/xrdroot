---
title: "The coverage certificate is one process per test file, combined"
kind: "instruction"
summary: "Measure coverage as one `coverage run -p` per test file combined with `coverage combine`; keep `.coverage` before adding a stray branch, since a second combine replaces it."
tags: [coverage, gate, pytest, xdist, combine, busybox-job]
created: "2026-11-28T15:28:04.410Z"
updated: "2026-11-28T15:28:04.410Z"
---
The gate is `pytest -q -p no:cacheprovider -n 4 --cov=xrdroot`, and on this machine that exact command cannot produce a number: the xdist workers lose their coverage data (`coverage: failed workers`), and one single-process run of the whole suite segfaulted at 91%. What does work is one short `coverage run -p` per test *file*, combined afterwards; that run reported `TOTAL 130484 0 32798 0 100%` with 1071 files at complete coverage.

```mermaid
flowchart LR
  A["td -e py '^test_.*\\.py$' tests<br/>702 files"] --> B["for each: coverage run -p<br/>one pytest per file"]
  B --> C[".coverage.PID fragments"]
  C --> D["coverage combine"]
  D --> E[".coverage<br/>the union"]
  E --> F{"coverage report<br/>100%?"}
  F -->|one arc short| G["cp .coverage /tmp/cert<br/>coverage run -p the file<br/>cp back as .coverage.base"]
  G --> D
```

## Running it without blocking a turn

702 files take 18 minutes on an idle machine and 32 at load average 20, longer than one bash call may live, so run it as a job and poll: `busybox_job action=start shell='…' wait_for=COVERAGE_LOOP_DONE`, then `busybox_job action=status job=Jn wait_for=COVERAGE_LOOP_DONE wait_s=100` until it exits. `fd -e py '^test_.*\.py$' tests` finds them; `conftest.py` is not a test file and must not be run as one.

## Closing the last branch without re-running the loop

`coverage combine` writes the union of the `.coverage.*` fragments into `.coverage` and *deletes the fragments*, so a later `combine` merges only the new fragment and **replaces** `.coverage`. To add one branch's worth:

```bash
cp .coverage /tmp/cov-certificate
.venv/bin/python -m coverage run -p --source=xrdroot -m pytest -q -p no:cacheprovider \
    --no-header tests/path/to/test_file.py >/dev/null 2>&1
cp /tmp/cov-certificate .coverage.base   # a name combine reads as a fragment
.venv/bin/python -m coverage combine     # "Combined 2 files"
.venv/bin/python -m coverage report      # 100%
```

`coverage report --include='src/xrdroot/*' | grep -v 100%` lists the files and lines still short. A line like `75->77` is a *branch* arc whose one direction never ran, not a missing statement: read the source there and add the input that takes the other way - `allocator.construct(None, 4)` for "the slot is no list", `_empty("SomeClass")` for the fallback.
