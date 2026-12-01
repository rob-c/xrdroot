---
title: "pyroot's MnUserParameters.Params() returns floats where ROOT returns parameter records"
kind: "gotcha"
summary: "pyroot's MnUserParameters.Params() returns float values where ROOT returns MinuitParameter records, which silently disables MnScan's limit clamp; pyminuit2's own Params() is correct."
tags: [minuit2, pyroot, parameters, scan, gotcha]
created: "2026-11-29T22:31:23.486Z"
updated: "2026-11-29T22:31:23.486Z"
---
`ROOT.MnUserParameters(...).Params()` in `xrdroot` hands back **floats**, but ROOT's `MnUserParameters::Params()` returns a `std::vector<MinuitParameter>` — records carrying `Value()`, `Error()`, `LowerLimit()`, `HasLowerLimit()`. The engine is right and the wrapper is wrong: `pyminuit2.MnUserParameters.Params()` (`src/pyminuit2/__init__.py:223`) returns `list[MinuitParameter]`, while `src/xrdroot/pyroot/minuit2.py:258` throws them away with `_vector(held.value for held in self._state)`.

```text
  $ PYTHONPATH=$PWD/src .venv/bin/python -c \
      "import xrdroot.pyroot as ROOT; \
       print(ROOT.MnUserParameters([0.0],[1.0]).Params()[0])"
  0.0
  # then .Params()[0].HasLowerLimit()
  AttributeError: 'float' object has no attribute 'HasLowerLimit'
```

## Why it matters

`MnScan.Scan` reads a parameter through that shape — `MinuitParameter(self._state._state[int(par)])`, then `here.HasLowerLimit()` / `here.LowerLimit()` / `here.Value()` / `here.Error()` — so with floats anywhere on the path the scan's `low`/`high` come out as `±inf`, the limit clamp is a no-op, and the grid is computed from the wrong span. The same class of mistake is invisible in ordinary fits because `Minuit.Value(i)` and `Minuit.Error(i)` go through `MnUserParameters.Value`/`.Error`, which index the engine state directly.

## The repair, and its trap

Return the records from `Params()` — and give the wrapper a separate `Values()` for the float list that `Scan` steps through (`values = list(self._state.Params())` then `values[int(par)] = low + i * step`), because that loop needs numbers, not records. Two shapes, two names: `Params()` records, `Values()` floats — which is what ROOT has.
