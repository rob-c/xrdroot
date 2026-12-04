---
title: "A wrapper must guard the re-export of a name the engine binds only under try"
kind: "gotcha"
summary: "A wrapper re-export of an engine name that a try/except optional import binds breaks the first clean install - local gates pass because the codec is installed; match the guard or the re-export dies in CI's wheel check"
tags: [engines, wrappers, optional-dependencies, clean-install, wheel, ci, try-import]
created: "2026-12-04T00:32:14.443Z"
updated: "2026-12-04T00:32:14.443Z"
---
A wrapper that re-exports an engine name which the engine binds inside a
try/except for an optional package — `ZstdDecompressor` from
`zstandard`, bound only when the codec answers — breaks the **first clean
install**: the development checkout has the codec, so every local import
succeeds, but the wheel check (and any user without the extra) hits
`ImportError: cannot import name ... from ...` inside `xrdroot.errors`
before anything else runs. The first push after an extraction is the
first time this is ever exercised, because local gates always pass.

```text
engine: try:
            from zstandard import ZstdDecompressor as ZstdDecompressor
        except ImportError:
            ...                     # name left UNBOUND
wrapper: from pyrntuple.compress import ZstdDecompressor   # ImportError in a clean env
                │
                ▼
CI: distribution job - "install the wheel into a clean environment and use it"
```

## The rule

A wrapper re-export must match the engine's binding discipline name by name:

- a name the engine binds **unconditionally** (top-level def or assign, or
  an as-import with no fallback assignment) → plain `from engine import
  X as X`;
- a name the engine binds **only inside a successful try** (optional
  package, no fallback binding) → the wrapper's re-export carries the same
  guard, `try: from engine import X as X / except ImportError: pass`;
- a name the engine binds in **both** branches (as-import in the try, a
  `None` assignment in the except) is always bound at import time — plain
  re-export, and if a strict checker refuses to read the as-import as an
  export because the fallback assignment is the last binding, say so with
  a reasoned `# type: ignore[attr-defined]`, not by changing the engine.

## How to find them without a CI round trip

Grep the engines for module-level `try:`/`except ImportError` blocks and
the names their imports bind, then check which of those names the wrappers
re-export. To reproduce the clean environment locally, put stub packages
on a PYTHONPATH in front of the tree whose modules raise `ImportError` on
import (`raise ImportError("blocked")`), and import the wrapper package:
with real codecs installed the guard's success path is taken, with the
stubs the failure path is exercised, and both must import.

The detector that matters runs in CI as the "distribution" job: build the
wheel, install it into a fresh virtual environment with no extras, use it.
That job is the first honest consumer of every wrapper.
