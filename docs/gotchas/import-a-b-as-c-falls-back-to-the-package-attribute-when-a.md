---
title: "import a.b as c falls back to the package attribute when a submodule name is shadowed"
kind: "gotcha"
summary: "import a.b as c falls back to getattr(a, b), so a wrapper over a shadowed engine leaf must import it with import_module or sys.modules gets a function"
tags: [wrappers, module-aliasing, import, pycxx, pyntuple, engines]
created: "2026-12-02T12:25:09.528Z"
updated: "2026-12-02T12:25:09.528Z"
---
An engine package can shadow one of its own submodule names with a value:
`pycxx.runtime`'s `printf` is the *function* a translated program calls (its
star import from `.printf` brings the name), and the submodule
`pycxx.runtime.printf` is reachable only through `sys.modules`. For such names
the wrapper's engine import decides whether the library imports at all.

`import a.b as c` does **not** guarantee a module object: since Python 3.7 it
falls back to `getattr(a, "b")`, so `import pycxx.runtime.printf as _engine`
in a wrapper binds the *function*, and the wrapper's last act —
`_sys.modules[__name__] = _engine` — puts that function into `sys.modules`
under the module's name. Every later `from xrdroot.pycxx.runtime.printf
import printf` then dies with `ImportError: cannot import name 'printf' from
'printf' (unknown location)`. The same trap took `pycxx.runtime.chrono` (a
`_Chrono` instance in `__all__`), `pycxx.translation` and `pyntuple.convert`.

```text
import a.b as c            getattr(a, 'b') when a package shadows b
import_module("a.b")       always sys.modules["a.b"]: the module, whatever
                           the package attribute holds
```

## The rule

A wrapper module whose engine leaf's name is shadowed by a value in the engine
package imports the engine with
`from importlib import import_module as _import_module` and
`_engine = _import_module("a.b")` — never with `import a.b as _engine` and
never with `from a import b as _engine`. That form is also the mypy-friendly
one here: mypy types it `ModuleType`, so `_sys.modules[__name__] = _engine`
type-checks, while `from a import b as _engine` resolves to the shadowing
value and fails strict checking on the same line.

To find every shadowed leaf without reading each engine: import the engine
package and compare `getattr(package, leafname)`'s type against
`types.ModuleType`; anything else needs the `import_module` form. Four leaves
in the current tree do: `pycxx.runtime.printf`, `pycxx.runtime.chrono`,
`pycxx.translation` and `pyntuple.convert`.
