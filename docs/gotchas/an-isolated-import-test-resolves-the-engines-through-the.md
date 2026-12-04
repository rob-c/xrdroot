---
title: "An isolated-import test resolves the engines through the editable install"
kind: "gotcha"
summary: "An isolation test's child process resolves py_cppstd through the editable install (the shared checkout), so a worktree's new engine name fails it; give the child the checkout's own engine src on PYTHONPATH."
tags: [engines, worktree, subprocess, editable-install, pythonpath, isolation-tests]
created: "2026-12-04T15:14:35.937Z"
updated: "2026-12-04T15:14:35.937Z"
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
