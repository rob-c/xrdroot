---
title: "A file handle left to Python's collection warns in whichever test is running then"
kind: "gotcha"
summary: "An unclosed file in a gc cycle warns during a later test, and pytest.warns re-emits it as an error: close owned sources when they stop being shown, and record warnings yourself in tests."
tags: [resourcewarning, distrdf, gc, pytest-warns, file-handles]
created: "2026-12-05T17:17:32.075Z"
updated: "2026-12-05T17:17:32.075Z"
---
`pytest.warns` re-emits every warning it was not asked for, and `pyproject.toml` turns `ResourceWarning` into an error, so one unclosed ROOT file collected during that block fails a test that never touched it. The handle is not lost through a missing `close`: `Source.__del__` closes what it owns. When the owning frame is garbage in a *cycle*, CPython clears the cycle's references before deallocating, and `_io` types have no `tp_finalize` — the raw `FileIO` is dropped first and warns on its own.

```mermaid
flowchart LR
  F["RDataFrame in a cycle"] --> S["sources.Table"] --> C["Chain"] --> R["ROOTFile"] --> H["BufferedReader + FileIO"]
  H -->|"gc: tp_clear drops FileIO first"| W["ResourceWarning"]
  W -->|"pytest.warns re-emits"| E["error::ResourceWarning fails that test"]
```

## What to do

- Close an owned source at the point it stops being used, not in a finaliser: `rdf/distributed.py::Window.change` closes the range a task's frame no longer shows, as `Window.close` closes the last one.
- In a test that means to see one warning, record with `warnings.catch_warnings(record=True)` and assert on the message, as `tests/test_pyroot_distrdf_graph.py::test_a_dataset_spec_is_cut_like_a_chain_of_its_samples` does, rather than `pytest.warns`, which re-emits the noise as an error.

## How to see it

`python -m pytest -q -p no:cacheprovider tests/test_pyroot_distrdf_graph.py` with `PYTHONPATH=/tmp/gcthresh:$PWD/src`, where that directory's `sitecustomize.py` calls `gc.set_threshold(1, 1, 1)`: the leaks surface in the test that made them instead of in a later one. `python -X tracemalloc=15` adds "Object allocated at:" to the warning, which names the `open()` that leaked.
