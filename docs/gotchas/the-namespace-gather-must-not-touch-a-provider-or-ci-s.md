---
title: "The namespace gather must not touch a provider, or CI's isolation child blocks the interpreter import"
kind: "gotcha"
summary: "A provider-backed name in a pyroot submodule's __all__ fires the provider during the namespace gather, and CI's isolation child blocks the import — run `tools/components.py isolate pyroot`; it is the only gate that catches it."
tags: [components, isolation, pyroot, gather, providers, ci, trint, gsystem]
created: "2026-12-01T21:14:09.488Z"
updated: "2026-12-01T21:14:09.488Z"
---
The pyroot namespace's gather walks every submodule's `__all__` with `getattr` at import time, so any provider-backed name in a submodule's `__all__` fires that provider while the modules are still importing. When the provider's target lives above pyroot (in pycint), the component-isolation child — which CI's `fresh component imports` step runs for the pyroot component with every higher import blocked — refuses the import, and every test job fails its isolation step about ninety seconds in, long before pytest runs. This bit with `TRint`: `systemsession` exported it through the `interpreter.application_class` provider in `__all__`, and the local gates (ruff, mypy, components check, pytest) were all green because none of them import pyroot under the isolation guard; only CI's isolate step does.

The repair pattern is the one `gInterpreter` already uses: the name never enters any submodule's `__all__`, and the namespace's own module `__getattr__` answers it the first time a program reads it, when importing the interpreter is safe. See `_session_class` in `src/xrdroot/pyroot/__init__.py`. The provider's caller is the namespace, so the `pyproject.toml` extension entry must name `xrdroot.pyroot` (the components gate will name the undeclared caller otherwise).

```text
import xrdroot.pyroot
        |
        v
gather walks submodules' __all__          a program reads ROOT.TRint
        |                                            |
        v                                            v
getattr(systemsession, "TRint")              namespace __getattr__
        |                                            |
        v                                            v
plugins.require -> import pycint              _session_class -> import pycint
        |                                            |
        v                                            v
isolation child: BLOCKED                     pytest, macros, tutorials: fine
(CI, 90 s in, all platforms)                (no guard outside the isolate run)
```

## The check that catches it

```bash
python tools/components.py isolate pyroot
```

The plain `components.py check` passes: it reads imports statically and the provider call is a string in a table. The isolate run is what imports pyroot under the guard. Run it after touching anything the namespace's gather can reach — a new submodule, a new `__all__` entry, a module `__getattr__`.

## The shape to avoid

```python
# systemsession.py - a gather-time provider call in exports
__all__ = [..., "TRint", "TApplication"]   # the gather getattr's these

def __getattr__(name):
    if name in ("TRint", "TApplication"):
        return plugins.require("interpreter.application_class")  # imports pycint
```

The shape that works:

```python
# pyroot/__init__.py - answered at use, bound once read
def __getattr__(name):
    if name in ("TRint", "TApplication"):
        return _session_class(name)   # provider call, first read only
```

A second trap in the same week: the same two names must also not be a *class* in a pyroot module (a second `TRint` shadows the host's one `TApplication`, and the session round-62 identity `HOST.TApplication is HOST.TRint` breaks) and `gSystem` must be one object exported from one module only — two modules exporting it put whichever the gather reaches last into `ROOT`.
