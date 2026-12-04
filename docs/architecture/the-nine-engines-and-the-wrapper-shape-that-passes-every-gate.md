---
title: "The nine engines and the wrapper shape that passes every gate"
kind: "architecture"
summary: "The exact wrapper shape that passes mypy strict, ruff and the component contract for the nine extracted engines, and why each part is that shape"
tags: [engines, wrappers, module-aliasing, mypy, extraction, components]
created: "2026-12-02T12:25:37.429Z"
updated: "2026-12-02T13:14:28.732Z"
---
Nine engines now sit beside xrdroot as their own projects — `pyrandom`,
`pyquaf`, `pyformula` (the first three), then `pycppstd`, `pycxx`, `pymaths`,
`pyspectrum`, `pygeom` and `pyrntuple` — each with its own `pyproject.toml`,
`README.md`, `src/` and `tests/`, importing nothing of xrdroot and naming no
ROOT class. The original locations are wrappers, and the wrapper shape that
passes every gate is precise; this doc is the recipe, because the traps are
not obvious and each cost an hour.

```text
xrdroot.pyroot / pycint / cli ...        consumers, unchanged
        │  from xrdroot.stats import prob
        ▼
src/xrdroot/stats.py        the wrapper:
    from pymaths import tails as _engine        typed engine binding
    from pymaths.tails import (prob as prob, …) every name re-exported
    __all__ = […]                               the original list
    _sys.modules[__name__] = _engine            one module under both names
        │  getattr(tails, 'prob')
        ▼
pymaths/src/pymaths/tails.py   the engine: imports only numpy/math,
                               re-exports its own imports as A as A
```

## The wrapper

A leaf wrapper (`src/xrdroot/<area>/<module>.py`, or `src/pyntuple/<m>.py`)
has four parts, in order:

1. the module's original docstring (first line, at least);
2. a **typed** engine binding and a re-export block —
   `from pymaths import tails as _engine`, then
   `from pymaths.tails import (name as name, …)` for every name the module
   had, private helpers included;
3. `__all__`, the module's original list;
4. `import sys as _sys  # noqa: E402 - the alias is last` and
   `_sys.modules[__name__] = _engine`.

The alias is the point: host and engine share one module object, so a
monkeypatch or a hook set through either name is seen through both, and any
deep import `from xrdroot.stats import prob` keeps finding every private name.
A package `__init__` wrapper is the same **minus** the alias — except the one
package consumers star-import for its *values*: `xrdroot.pycxx.runtime` must
self-alias too, or `sys.modules` keeps the host object while the parent
package's attribute holds the engine, and `from …pycxx.runtime import *` then
reads the host's submodule bindings instead of the runtime's values — which
is how `chrono` stopped being the clock.

## Why each part is what it is

- **`name as name` in the re-export**, both in the wrapper and in the engine's
  own imports: mypy strict treats a plain `from .x import A` as private, so
  `_engine.A` — and any wrapper reading it — fails with "does not explicitly
  export". The engine must re-export every name a wrapper reads
  (`A as A`), and a private *alias* an engine makes for itself
  (`from .strings import npos as _npos`) is not re-exportable at all: drop it
  from the wrapper — the aliasing keeps `xrdroot.cppstd.stdlib._npos`
  reachable at runtime regardless.
- **The typed `from` import for `_engine`**: `import_module(...)` returns
  `ModuleType`, which types every `_engine.X` as `Any`, and every consumer
  that returns or subclasses such a name fails `no-any-return`. The from-import
  resolves real types — except for a **shadowed** leaf, where
  `from a import b as _engine` picks up the shadowing *value* (see
  docs/gotchas/import-a-b-as-c-falls-back-to-the-package-attribute-when-a.md):
  `pycxx.runtime.printf`, `pycxx.runtime.chrono`, `pycxx.translation` and
  `pyntuple.convert` must use `import_module`, which is mypy-clean *and*
  runtime-correct.
- **Importing a shadowing leaf claims the parent's name**: `import_module("pycxx.runtime.chrono")`
  sets `pycxx.runtime.chrono` to the *module*, clobbering the clock the engine
  package's star had put there. A package whose values shadow leaf names
  captures each value first (as an import from the leaf that defines it —
  `from pycppstd.chrono import chrono as _chrono_value`) and restores it on the
  engine package after the leaf registrations:
  `_engine.chrono = _chrono_value`. That keeps the runtime's stars delivering
  the clock and the call, as translated code expects.
- **Star-import names**: mypy cannot see a name that arrives through
  `from .cstdio import *` when the target's `__all__` is computed (a splat).
  Bind those through a leaf that has them explicitly — the runtime package
  init imports `EOF`, `FILE`, the `SEEK_*` and the `f*` family from `.cstdio`,
  whose engine leaf re-exports them typed.
- **Function-vs-module clashes** in a package (`printf` the call, `chrono`
  the clock, `translation` the call): import the module under a private name
  to register its alias (`from . import printf as _printf_module`), then bind
  the value from the leaf (`from .printf import printf as printf`). The
  deliberate double star in `pycint/runtime` — the standard's `delete`
  (returns `None`) then ROOT's adapter's (returns `bool`) — carries
  `# type: ignore[assignment]` with the reason in a comment above it.

## The seams an engine exposes instead of importing upward

`pyrntuple.writer` is the model: it takes the file sink as a caller-provided
object, keeps `ANCHOR_INFO` as data, and exposes `use_compression(fn)` — a
module slot the host's `xrdroot/rntuple/__init__.py` fills with
`xrdroot.compression.compress` at import, where the streamer registry is
filled with `ANCHOR_INFO` too. The components contract follows the same move:
`tools/component_contract/registrations.py` resolves a wrapper's re-exported
seam (`set_type_resolver` and its kin) to the engine module the loaded
function names, vouched for by the `hard` dependency the component declares.
