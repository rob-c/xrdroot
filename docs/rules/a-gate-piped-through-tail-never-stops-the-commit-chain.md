---
title: "A gate piped through tail never stops the commit chain"
kind: "rule"
summary: "Never chain gates as `cmd 2>&1|tail -1 && git commit && git push`: the pipe exits 0, so a failing mypy or ruff still gets pushed — use `set -o pipefail` or run each gate alone."
tags: [gates, mypy, shell, commit, pipefail]
created: "2026-11-30T07:10:41.385Z"
updated: "2026-11-30T07:10:41.385Z"
---
Chaining the gates with `&&` and a trailing `| tail -1` hides a failure: `mypy ... | tail -1` exits 0 even when mypy found errors, so a commit-and-push chain will happily publish code that fails the gate. Run each gate as its own command, or check the exit status without piping, before `git push`.

```bash
# wrong: the pipe makes the chain continue past a failing gate
ruff check src tests tools 2>&1|tail -1 && mypy 2>&1|tail -1 && git commit ... && git push

# right: stop at the gate that fails
set -o pipefail; ruff check src tests tools && mypy && git commit -q -m "..." && git push
```

```mermaid
flowchart LR
    A["mypy: 3 errors"] --> B["exit 1"]
    B --> C["| tail -1"] --> D["exit 0, last line printed"]
    D --> E["&& git commit && git push runs anyway"]
    F["set -o pipefail"] --> G["chain stops at the gate that failed"]
```

## What it cost

`b5ab98ca` (TStatistic + TRandomEngine) was pushed while `mypy` reported three errors — in `src/xrdroot/pyroot/core/__init__.py:109-111` for `_FitNamespace.FitResult`, `.MinimizerOptions` and `Minuit2Minimizer`, all from another agent's `f530d781` that had landed beneath it. The errors were visible in the output and were printed *before* the commit; the pipeline simply did not stop.

## The related trap

`PYTHONPATH=$PWD/src` must be exported in every run in a worktree, or `pytest` imports the main checkout through the editable install and reports a worktree class as missing — the traceback names `/Users/rcurrie/src/xrdroot/src/xrdroot/pyroot/__init__.py:181` rather than the worktree path.
