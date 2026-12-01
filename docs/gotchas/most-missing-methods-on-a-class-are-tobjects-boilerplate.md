---
title: "Most \"missing methods\" on a class are TObject's boilerplate"
kind: "gotcha"
summary: "A class 42 methods short is usually missing 35 TObject boilerplate names plus 7 C++ constructs; roostats cannot inherit pyroot's TObject, so the class root must move down a component first."
tags: [api-coverage, tobject, components, roostats, splot]
created: "2026-11-29T18:12:21.298Z"
updated: "2026-11-29T18:12:21.298Z"
---
ROOT's API dump counts `TObject`'s boilerplate under every class, so a class can look 42 methods short when the missing names are not its own. They cannot be added by inheriting `pyroot`'s `TObject` from a component below it — that is an undeclared import and `tools/components.py check` fails — so the fix is a `TObject` in a component beneath `roostats`, not methods copied onto one class.

```bash
# which of a class's ROOT methods are still missing, by name
python -c "
import json
from xrdroot.roostats.splot import TSPlot
d = json.load(open('~/.cache/xrdroot-runs/api/api-coverage.json'.replace('~','/Users/rcurrie')))
def walk(o):
    if isinstance(o, dict):
        if o.get('library') == 'SPlot' and o.get('name') == 'TSPlot': yield o
        for v in o.values(): yield from walk(v)
    elif isinstance(o, list):
        for v in o: yield from walk(v)
c = next(walk(d))
print([m['name'] for m in c['methods'] if not hasattr(TSPlot, m['name'])])
"
python tools/components.py check          # must stay at 0 undeclared imports
pytest -q tests/test_pyroot_objects.py tests/test_roostats_splot.py
```

```mermaid
flowchart TD
    A["42 methods 'missing' on TSPlot"] --> B{"whose are they?"}
    B -->|"35 are TObject boilerplate"| C["belong on the class root"]
    B -->|"7 are C++ constructs"| D["never exist in Python"]
    C --> E["roostats cannot import pyroot's TObject"]
    E --> F["needs a TObject below roostats, with pyroot's deriving from it"]
```

## The measured split, for TSPlot

**35 boilerplate names**: `AbstractMethod`, `Browse`, `CheckedHash`, `Class_Name`, `Class_Version`, `Clear`, `DeclFileLine`, `DeclFileName`, `Dictionary`, `DistancetoPrimitive`, `DrawClass`, `Execute`, `ExecuteEvent`, `Fatal`, `GetDrawOption`, `GetDtorOnly`, `GetOption`, `HandleTimer`, `HasInconsistentHash`, `ImplFileLine`, `ImplFileName`, `Inspect`, `IsDestructed`, `IsOnHeap`, `IsSortable`, `MayNotUse`, `Notify`, `Obsolete`, `Read`, `SetDrawOption`, `SetDtorOnly`, `ShowMembers`, `StreamerNVirtual`, `SysError`, `UseCurrentStyle`.

**7 C++-only**: `TSPlot` (the constructor's own name), `~TSPlot`, `operator new`, `operator new[]`, `operator delete`, `operator delete[]`, `operator=`.

## What was tried and reverted

Writing those 35 methods onto `src/xrdroot/pyroot/core/objects.py` worked on `TObject` itself (`hasattr(TObject, 'Class_Version')` → True) but `TSPlot` could not reach them, because `xrdroot.roostats` sits below `xrdroot.pyroot`. The edit was reverted with `git checkout -- src/xrdroot/pyroot/core/objects.py`; `tests/test_pyroot_objects.py` and `tests/test_roostats_splot.py` then read **41 passed**. A change to the base of every class needs the two-part gate behind it, not a tail-end experiment.
