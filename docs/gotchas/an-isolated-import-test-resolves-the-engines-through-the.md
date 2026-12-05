---
title: "An isolated-import test resolves the engines through the editable install"
kind: "gotcha"
summary: "Anything outside pytest that imports xrdroot's engine wrappers resolves pycppstd through the venv's editable install, so a worktree gets an older engine; give it the checkout's own engine src."
tags: [engines, worktree, subprocess, editable-install, pythonpath, isolation-tests, components-gate]
created: "2026-12-04T15:14:35.937Z"
updated: "2026-12-05T18:57:10.251Z"
---
An isolated-import test that runs `sys.executable -c` with `PYTHONPATH` set to only the
checkout's `src` still resolves the engine packages (`pycppstd`, `pycxx`) through the
editable install, which points at the checkout the venv was made from — the shared one.
A worktree whose engine carries a new name therefore fails the subprocess with an
ImportError on a name the worktree plainly has, and the failure names the *shared*
checkout's path. Give the subprocess the checkout's own engine sources on its path
(`os.pathsep.join(str(root / part) for part in ("src", "pycppstd/src"))`, as
`tests/cppstdsupport.py` now does) — the same law the mypy gate learned in round 207:
a worktree beside another checkout must never see that one's engines.

## The symptom

```
AssertionError: Traceback ... ImportError: cannot import name 'element_spelling'
from 'pycppstd.containers' (/Users/rcurrie/src/xrdroot/pycppstd/src/pycppstd/containers.py)
```

raised by a test whose own worktree has the name — the path in the message is the other
checkout's.

## Why it happens

The venv's editable install of `pycppstd` registers a finder for
`/Users/rcurrie/src/xrdroot/pycppstd/src`. `PYTHONPATH=.../worktree/src` puts the worktree's
`xrdroot` first, and `xrdroot.cppstd.containers` is the worktree's shim — but the shim
imports `pycppstd`, and only `src` is on the subprocess path, so `pycppstd` comes from the
editable finder's checkout.

```mermaid
flowchart LR
    T[test in worktree] -->|PYTHONPATH=src only| S[subprocess]
    S -->|xrdroot.cppstd| W[worktree shim]
    W -->|import pycppstd| E[editable finder]
    E -->|points at| C[shared checkout engine]
    C -->|no new name| X[ImportError]
```

## The fix

Put the checkout's own engine sources on the subprocess path before it imports anything:
`src` and `pycppstd/src` (and `pycxx/src` where the child reaches the translator's engine).
CI never sees this — there the install and the checkout are the same tree — but every
worktree-beside-a-checkout round does.

## The same law for the components gate

`python tools/components.py check` imports as well: `_defined_through` reads a re-exported
registration function's `__module__` by importing the wrapper that assigns it, so a wrapper
newer than the installed engine stops the gate at the very ImportError above, before any
graph is reported. `tools/components.py` therefore calls `prefer_tree_engines`, which puts
the `pythonpath` list `pyproject.toml` already gives pytest on `sys.path` ahead of the
editable finder's copy. The suite's subprocess tests (`test_toplevel_api.py`,
`test_engine_rootmath.py`, `test_rootsuite_running.py` and their neighbours) still fail in
a worktree for the same reason, and pass once the same engine sources are exported as
`PYTHONPATH`, which is what `pip install -e .` gives CI.
