---
title: "Verify a claim in a worktree at origin/main, never the shared checkout"
kind: "instruction"
summary: "The shared checkout can be hundreds of commits behind origin/main, so check every doc claim and number in a worktree created at origin/main — files deleted there look deleted when they are merely unmerged."
tags: [worktree, origin-main, verification, docs, baseline]
created: "2026-11-29T03:57:34.138Z"
updated: "2026-11-29T03:57:34.138Z"
---
Before correcting a doc, a number, or a "this is not implemented" claim, check which tree you are reading. On 29 November 2026 the shared checkout `/Users/rcurrie/src/xrdroot` was at `de7e4979`, 242 commits behind `origin/main` = `0ff898c0`, with 152 untracked docs and 87 modified source files from other sessions: `tools/io_matrix.py`, `tools/harvest_infos.py` and `tests/test_writer_tarray.py` all exist upstream and looked deleted there, so twenty docs read as stale when they were right.

## The tree to verify against

```bash
git -C /Users/rcurrie/src/xrdroot worktree add --detach ~/.cache/xrdroot-docs-audit/tree origin/main
cd ~/.cache/xrdroot-docs-audit/tree && export PYTHONPATH=$PWD/src
```

```mermaid
flowchart LR
    A["a doc's claim"] --> B{"which tree am I reading?"}
    B -->|"shared checkout"| C["242 behind, 87 modified files<br/>a false 'stale' verdict"]
    B -->|"worktree at origin/main"| D["what a fresh clone gets"]
    D --> E{"does the file, name or command exist here?"}
    E -->|yes| F["the doc is right; the checkout was old"]
    E -->|no| G["stale: fix it, or retire it to docs/archive/"]
```

Use the repository's own venv for anything that imports `xrdroot`. The system interpreter has no `xrdclient`, so `python -m tools.io_matrix` prints `ModuleNotFoundError` for every class and reads like a catastrophic regression rather than a missing dependency:

```bash
PYTHONPATH=$PWD/src /Users/rcurrie/src/xrdroot/.venv/bin/python -m tools.io_matrix --oracle-prefix ~/.local/root-oracle --out RUN_DIR
```

## Numbers, recomputed not copied

Each is one command from a committed artefact: `tools/rootsuite/baseline.json` (2820 rows, 1628 PASS, 665 FAIL, 122 DIFF, 390 UNSUPPORTED), `tools/tutorials/baseline.json` (564 PASS of 1189), the goal kinds filtered to `gtest/`, `pyunittest/`, `other/` (247 of 588), `python -m tools.tutorials api-coverage` (897 present, 260 refused, 2929 missing of 3826), and `python -m tools.io_matrix` (15 of 16 default classes cross both ways; `TVectorD`'s write direction is open).

## How to tell it worked

`git -C <worktree> log --oneline -1` prints `origin/main`'s commit and `git -C <worktree> status --porcelain` is empty before you start. A claim verified there answers the same for a requester who runs the same command on a fresh clone.
