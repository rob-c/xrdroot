---
title: "Prove a name list is implemented by diffing the dump against getattr"
kind: "instruction"
summary: "A `508 0` needs both halves: filter the coverage dump to plain missing names, then `getattr(xrdroot.pyroot, name)` each — and print the absent names when the count is not zero."
tags: [api-coverage, verification, getattr, names]
created: "2026-11-30T14:21:48.310Z"
updated: "2026-11-30T14:21:48.310Z"
---
Answering "are these names implemented?" needs the coverage dump and `getattr` together: the dump says what ROOT declares, `getattr` says what this kit answers, and only the diff between them is work. One command gives the number, and a spot-check of the names an earlier review called out proves the number is not an artefact of a stale file.

```bash
PYTHONPATH=$PWD/src python - <<'PY'
import json, xrdroot.pyroot as R
d = json.load(open(f"{__import__('os').environ['HOME']}/.cache/xrdroot-runs/api/api-coverage.json")); out = []
def walk(o):
    if isinstance(o, dict):
        if o.get("library") in ("Core", "Gui", "Eve") and o.get("status") == "missing":
            out.append(o["name"])
        for v in o.values(): walk(v)
    elif isinstance(o, list):
        [walk(v) for v in o]
walk(d)
plain = [n for n in out if "::" not in n and "<" not in n]
print(f"plain names {len(plain)}, absent {len([n for n in plain if getattr(R, n, None) is None])}")
for n in ("TBuffer3D", "TBtree", "TApplication", "TQObject", "TUri"):
    print(n, getattr(R, n).ClassName)
PY
# plain names 508, absent 0
```

```mermaid
flowchart LR
    A["api-coverage.json: ROOT's declarations"] --> B["filter status == missing, then drop '::' and templates"]
    B --> C["508 plain Gui/Eve/Core names"]
    C --> D["getattr(xrdroot.pyroot, name) is not None"]
    D --> E["absent 0 — implemented"]
    D -->|"absent > 0"| F["the work list, by name"]
```

## Why the second half matters

A `508 0` from the dump alone proves nothing: the dump is a snapshot taken before this work, and it still counts names landed since. The `getattr` loop is the half that reads the installed kit, and the `ClassName` spot-check is what distinguishes "importable" from "the object a macro expects" — `TUri` answering `TUri` rather than a bare `object` is the evidence.

## Check the whole list, not the count

`absent` is a number; a number cannot show *which* name is missing. Print the absent names when the count is not zero — that list is the work order, and on this dump it went 138 → 125 → 123 → 0 across three commits (`4363be74`, `c1ee3098`), each step verified the same way.
