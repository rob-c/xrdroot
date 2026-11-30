---
title: "TMethod's signature is a tuple with parameter names at index 2"
kind: "discovery"
summary: "TMethod._signature is (qualifiers, returns, params, const) with parameter type names at index 2 — the field GetPrototype already joins; None for a method built from a name alone."
tags: [reflection, tmethod, signature, pyroot]
created: "2026-11-30T09:57:37.244Z"
updated: "2026-11-30T09:57:37.244Z"
---
`TMethod`'s signature is the tuple `(qualifiers, returns, params, const)` on `self._signature`, with the parameter **type names** at index 2 — the same field `GetPrototype` already joins with commas. Reading it is two lines:

```python
def GetNargs(self) -> int:
    return 0 if self._signature is None else len(self._signature[2])

def GetListOfMethodArgs(self) -> list[str]:
    return [] if self._signature is None else list(self._signature[2])
```

The owner's method table is the one the C++ translator emits, so a method created from a Python name alone (`TMethod("remember")`) has `_signature is None` and answers 0 and `[]` rather than raising.

```mermaid
flowchart LR
    A["TMethod(name, owner, signature)"] --> B{"_signature is None?"}
    B -->|yes| C["GetNargs 0; GetListOfMethodArgs []"]
    B -->|no| D["_signature[1] returns, [2] parameter type names, [3] const"]
    D --> E["GetPrototype joins [2] with ', '"]
    D --> F["GetNargs len([2]); GetListOfMethodArgs list([2])"]
```

## Why index 2 and not a lookup

`src/xrdroot/pyroot/core/reflection.py` around line 2919 already unpacks the same tuple for `GetPrototype`:

```python
returns, params, const = self._signature[1], self._signature[2], self._signature[3]
```

so the parameter names were there before the accessor was. Any new `TMethod` query should read this tuple rather than introduce a second representation; `ExtraProperty` reads it the same way.

## Verify before writing, twice in one session

`TProfile2Poly` at `src/xrdroot/pyroot/th2poly.py:474` already exists (`class TProfile2Poly(UnifiedHistogram, TH2Poly)`, with `Fill(x, y, value, w)`); what it lacks is only the polygon-slicing surface, and the oracle query meant to reveal ROOT's names for it — `~/.local/root-oracle/bin/python -c "import ROOT; ..."` — timed out at 300 s. So do the oracle lookup first, with `timeout 60`, and only then write the methods it names.
