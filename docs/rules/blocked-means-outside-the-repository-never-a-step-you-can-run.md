---
title: "Blocked means outside the repository, never a step you can run"
kind: "rule"
summary: "Only call work blocked for something outside the repo (missing package, build feature, display); a donor harvest, winfo layout or namespace entry is minutes of commands, and a gate timeout is not unimplemented code."
tags: [blocked, process, annotation, io-matrix, winfo]
created: "2026-11-28T03:29:30.502Z"
updated: "2026-11-28T03:29:30.502Z"
---
A "blocked" verdict is only honest for something outside this repository — a missing third-party package, a ROOT build without a feature, a GUI that needs a display. A step that can be run right here is never a blocker, and calling it one is a lie about the work: `TAnnotation` was reported blocked three times for "no streamer layout", "no donor file" and "no namespace entry", and all three were done in under ten minutes once actually attempted — `root -l -b -q` wrote a donor, `python -m tools.harvest_infos` produced the layout, one line in `pyroot/graphics/__init__.py`'s `__all__` made the name resolve, and `tools/io_matrix` then read `TAnnotation PASS PASS True` / `1 of 1 classes cross the boundary both ways`.

```mermaid
flowchart LR
    B["blocked? ask: can I run it here?"] -->|yes| D["do it: donor -> harvest -> INFOS -> MEMBERED -> __all__ -> io_matrix"]
    B -->|no| E["a real blocker: missing package, build feature, display"]
    D --> P["tools/io_matrix: write PASS, read PASS"]
```

## The steps that are not blockers

| claim | the actual command | cost |
|---|---|---|
| "no donor file to harvest from" | `root -l -b -q` a four-line macro that `WriteObject`s the class | seconds |
| "no streamer layout" | `python -m tools.harvest_infos --root-prefix ~/.local/root-oracle donor.root` then append the block to `src/xrdroot/winfo.py` | seconds |
| "the name is not in the namespace" | add it to the module's `__all__` in `src/xrdroot/pyroot/graphics/__init__.py`; keep lines under 100 chars or E501 | one line |
| "cannot prove it round-trips" | `python -m tools.io_matrix --oracle-prefix ~/.local/root-oracle --classes NAME --out DIR` | seconds |

## What is a real blocker

- a package that is not installed and cannot be (a display for `TControlBar`, ZeroMQ for `roofitZMQ`);
- a feature ROOT's own build lacks (`libEGPythia8` in the conda oracle);
- **the merge gate**, which is separate: a slow machine stops a commit, not the work. Write and test with a subset (`pytest tests/test_writer_tarray.py`), keep the change, and run the full coverage gate when the box is quiet — never report the class as unimplemented because the gate timed out.

A status line that says "blocked" while the fix is a command in this repo is worse than no status at all: it hides work that takes minutes behind a word that sounds like a wall.
