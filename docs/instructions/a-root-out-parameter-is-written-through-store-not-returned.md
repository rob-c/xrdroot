---
title: "A ROOT out-parameter is written through store(), not returned"
kind: "instruction"
summary: "ROOT fitter overloads that take references only work if the Python method writes through store() from pyroot/core/refs.py for a cell and skips a plain number; returning a tuple or a scaled integer gives the macro nothing."
tags: [pyroot, references, store, tfumili, out-parameters, translator]
created: "2026-11-30T10:00:32.456Z"
updated: "2026-11-30T10:00:32.456Z"
---
ROOT's fitters answer in two shapes: one value, and an overload that takes references and writes the numbers back — `GetParameter(i, name, value, verr, vlow, vhigh)`, `GetErrors(i, eplus, eminus, eparab, globcc)`, `GetStats(amin, edm, errdef, nvpar, nparx)`. A translated macro calls the second and then prints what it was handed, so a Python implementation that returns a tuple, or returns `round(error * 1e4)` as this one did, silently gives the macro nothing. The numbers go through the reference with `store`, and a bare number is a value copy that must be left alone.

```text
def _out(target, value):
    if target is not None and not isinstance(target, (int, float)):
        store(target, value)          # from .refs import store

GetParameter(0, "a", value, error, low, high)   # fills the four cells, returns 0
GetErrors(0, plus, minus, parab, globcc)       # all three errors, globcc=1, 0 or 1
GetStats(amin, edm, errdef, nvpar, nparx)      # the five numbers, 0 or 1
```

## Why the isinstance test is there

`cint`-translated code passes a cell (a list, or an object with a `ctype`) for a `Double_t&`, and a plain number for a by-value argument; the same Python method serves both. `store` also rounds a `Float_t` cell the way C++ would. `xrdroot/pyroot/core/mathstools.py` already had this logic as `_given`; `fumili.py` carries its own `_out` with the same guard.

## How to test it

Pass list cells and read them back — that is exactly what the translator does:

```python
value, error, low, high = [0.0], [0.0], [0.0], [0.0]
assert fitter.GetParameter(0, "a", value, error, low, high) == 0
assert value[0] == pytest.approx(2.0, abs=1e-6)
```

The status return matters too: ROOT answers 0 when it has a fit to report and 1 when it has none, which `tests/test_pyfumili_and_fitters.py::test_tfumili_says_so_when_it_has_no_fit_to_report` pins.
