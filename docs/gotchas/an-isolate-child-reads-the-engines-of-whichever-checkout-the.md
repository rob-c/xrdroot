---
title: "An isolate child reads the engines of whichever checkout the venv was installed from"
kind: "gotcha"
summary: "components.py isolate spawns python -I with no PYTHONPATH, so its engine imports resolve through the venv's editable install — another checkout's stale trees — until child_main prefers this tree's engines."
tags: [isolation, components, engines, venv, subprocess, editable-install]
created: "2026-12-06T09:12:00.000Z"
updated: "2026-12-06T09:12:00.000Z"
---
`tools/components.py isolate` spawns its child as `python -I` with `PYTHONPATH`
scrubbed from the environment, so the child's engine imports (`pycppstd`,
`pycxx`, `pyrntuple`) resolve through the venv's editable installs — which point
at whichever checkout the venv was installed from, not the tree being checked.
While the shared checkout's local `main` sat behind origin's (it lacked
`element_spelling` in `pycppstd`), every `isolate` run died inside the cppstd
shim with `ImportError: cannot import name 'element_spelling'` before a single
test ran — and the `check` subcommand kept passing, because `check` already
calls `prefer_tree_engines` to put this tree's engines first.

## `child_main` must prefer the tree's engines before loading any source

The fix is one call: `child_main` runs `prefer_tree_engines(Path(root))` before
`load_policy` and before any component module is loaded by source, exactly as
`check` does. With that, `isolate hist --tests hist` reaches its 1041 tests
instead of dying in the shim.

```mermaid
flowchart LR
    A["python -I child, PYTHONPATH scrubbed"] --> B{"Engine import resolves from…"}
    B -->|"venv editable install"| C["Another checkout's stale engines"]
    B -->|"child_main: prefer_tree_engines(root)"| D["This tree's engines"]
    C --> E["ImportError in the cppstd shim, no test runs"]
    D --> F["1041 passed"]
```

A test that re-imports xrdroot in its own subprocess has the same trap one level
down — see "An isolated-import test resolves the engines through the editable
install" for that half (the fix there hands the child the checkout's own engine
sources, as `tests/cppstdsupport.py` does, or the parent's whole `sys.path`).
The tell-tale either way: the ImportError names a name the target tree's engine
definitely has, and the traceback's engine path lies outside the worktree.
