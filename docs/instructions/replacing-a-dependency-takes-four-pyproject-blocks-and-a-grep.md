---
title: "Replacing a dependency takes four pyproject blocks and a grep, not just the import"
kind: "instruction"
summary: "A dependency swap needs the accessor, the pyproject extra, the dev list, the mypy override, the component optional lists, the release targets and a repo-wide grep — not just the import."
tags: [dependencies, pyproject, swap, components, iminuit, pyminuit]
created: "2026-11-30T11:42:27.855Z"
updated: "2026-11-30T11:42:27.855Z"
---
Replacing a dependency in xrdroot is **four declarations plus a grep**, and doing only the import leaves the tree half-swapped: the extra still installs the old wheel, mypy still carries an override for it, the component contract still permits it, and a test somewhere still imports it. The `iminuit` → `pyminuit` swap (`278f81e7`, `568e2fce`) needed all of these.

```text
  src/xrdroot/fit/minuit.py   iminuit() -> import pyminuit     code that runs
  pyproject [optional-dependencies]  fit = ["iminuit>=2.20"] -> fit = []
  pyproject dev deps          drop the wheel
  pyproject [[tool.mypy.overrides]]  drop the ignore_missing_imports block
  pyproject components .optional / release targets   list only names that exist
  tests/                      the last `from iminuit._core import ...` -> pyminuit.core
```

## The places, in order

| where | what to change |
|---|---|
| the accessor | `src/xrdroot/fit/minuit.py` — `iminuit()` returns `pyminuit`, `core()` returns `pyminuit.core`; drop the `try/except ImportError` and the pip refusal, because nothing is installed |
| `[project.optional-dependencies]` | the extra that used to install it becomes `fit = []` with a comment saying the engine ships with xrdroot |
| dev dependencies | remove the wheel from the dev list |
| `[[tool.mypy.overrides]]` | remove the `ignore_missing_imports` block whose comment says the package ships no `py.typed` |
| `[tool.xrdroot.components.ownership.*] optional` | list only the names that exist now — a stale `iminuit2`/`ifumili` there survives a rename |
| release `targets` | the same list, same reason |
| `tests/` | `tests/test_pyroot_fractionfitter.py` imported `iminuit._core.MnPrint` — the last one, and only `rg` found it |

## Check it, in this order

```bash
rg -c iminuit pyproject.toml                  # must be 0
rg -n 'import iminuit' src tests tools        # must be empty
.venv/bin/ruff check src tests tools
.venv/bin/mypy
python tools/components.py check              # 0 undeclared imports
```

`components.py check` is the one that catches a rename half-applied: a component whose `optional` list still names the old spelling passes silently, but one that lists a package the code no longer imports shows up as an undeclared import once the import moves.
