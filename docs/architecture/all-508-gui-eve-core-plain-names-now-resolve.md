---
title: "All 508 Gui, Eve and Core plain names now resolve"
kind: "architecture"
summary: "All 508 Gui/Eve/Core plain names resolve: 370 recorded widgets, 13 oracle-derived structs, 118 plumbing names with seven real utilities and the rest recorded interfaces."
tags: [gui, eve, core, records, api-coverage]
created: "2026-11-30T14:19:34.600Z"
updated: "2026-11-30T14:19:34.600Z"
---
All **508** plain names the dump lists for Gui, Eve and Core now resolve in `xrdroot.pyroot` — 370 Gui/Eve recording classes, 13 real struct records, 118 more names whose small utilities are real (`TBase64`, `TMD5`, `TArrayL64`, `TPoint`, `TRefCnt`, `TRegexp`, `TColorNumber`) and whose interfaces, handlers, iterators and imp classes are recorded.

```bash
PYTHONPATH=$PWD/src python -c "
import json, xrdroot.pyroot as R
d = json.load(open('$HOME/.cache/xrdroot-runs/api/api-coverage.json')); out = []
def walk(o):
    if isinstance(o, dict):
        if o.get('library') in ('Core','Gui','Eve') and o.get('status') == 'missing': out.append(o['name'])
        for v in o.values(): walk(v)
    elif isinstance(o, list):
        [walk(v) for v in o]
walk(d)
plain = [n for n in out if '::' not in n and '<' not in n]
print(len(plain), len([n for n in plain if getattr(R, n, None) is None]))"
# 508 0
```

```mermaid
flowchart LR
    A["508 plain names: Gui 209, Eve 161, Core 138"] --> B["guirecords.py: 370 recorded GUI/Eve objects"]
    A --> C["structs.py: 13 C struct records from oracle fields"]
    A --> D["plumbing.py: 118 names"]
    D --> E["real: TBase64, TMD5, TArrayL64, TPoint, TRefCnt, TRegexp, TColorNumber"]
    D --> F["recorded: TVirtual*, handlers, iterators, *Imp"]
```

## The rule that decided each

A name gets behaviour when a macro reads a value back from it — `TBase64.Decode("aGk=")` is `"hi"`, `TMD5("abc").AsString()` is `900150983cd24fb0d6963f7d28e17f72`, `TRegexp("ab+").Match("xabbx")` is `True`. It is recorded when the thing it stands for is a window, a dispatch loop or an abstract interface: `TVirtualPad` has no behaviour of its own in ROOT either, so it keeps the name and title set on it.

## Three trap that repeat with generated modules

A literal `__all__` listing loop-created classes is one ruff `F822` per name — `__all__ = list(NAMES)` passes and is what `core._gather` reads. A no-op whose body is only a docstring is uncovered; give it `return None`. And `fnmatch.fnmatch` cannot be stored bare (`mypy` wants `pat`), so wrap it: `lambda text: fnmatch.fnmatch(text, pattern)`.
