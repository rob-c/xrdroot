---
title: "A Minuit constant is IsConst and not IsFixed, and the binding reads flags as attributes"
kind: "gotcha"
summary: "ROOT's constant parameter is IsConst() true and IsFixed() false; giving it a default error makes it varying, and iminuit's binding reads the flags as lower-case attributes."
tags: [pyminuit2, pyroot, minuit, parameters, constants]
created: "2026-11-30T11:49:52.653Z"
updated: "2026-11-30T11:49:52.653Z"
---
In ROOT's `MnUserParameters`, a parameter added **without an error** is a **constant**, and a constant is *not* a fixed parameter: `IsConst()` is true, `IsFixed()` is **false**, `HasLimits()` is false, and `VariableParameters()` does not count it. Giving it a default error instead makes it a third varying parameter, which is what `src/pyminuit2/__init__.py` did until `988a6184`.

```text
  Add("c", 5.0)          before                       after
  upar.Params()[2]       (False, False, False)        (False, False, True)   IsFixed, HasLimits, IsConst
  VariableParameters()   3                            2
  a minimiser's free()   moves it                     skips it
```

## The shape that matches ROOT

| piece | where | what |
|---|---|---|
| the add | `src/xrdroot/pyroot/minuit2.py::MnUserParameters.Add` | with `error is None`, `self._state.add(name, value, 0.0)` — a zero error, and **no** `fix()` call |
| the test | `src/pyminuit2/__init__.py::MinuitParameter.IsConst` | `return self.error <= 0.0` |
| who moves | `MnUserParameters.free()` and `core.MnUserParameterState.variable_parameters` | skip `entry.fixed` **and** `entry.IsConst()` |

## The binding's attribute names, which are not the C++ ones

`iminuit`'s binding reads a parameter's flags as lower-case **attributes**, not calls: `is_fixed`, `is_const`, `has_limits`, `has_lower_limit`, `has_upper_limit`, `lower_limit`, `upper_limit`, next to the methods `Value()`, `Error()`, `LowerLimit()`. A missing one shows up as `AttributeError: 'MinuitParameter' object has no attribute 'is_fixed'` in the *pyroot* layer, because `xrdroot/pyroot/minuit2.py` forwards both spellings.

## Check it

```bash
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q -p no:cacheprovider \
    tests/test_pyroot_minuit2.py -k limits_it_was_given
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q -p no:cacheprovider \
    tests/test_pyroot_minuit2.py tests/test_pyminuit.py tests/test_pyminuit2_oracle.py
# 59 passed
```
