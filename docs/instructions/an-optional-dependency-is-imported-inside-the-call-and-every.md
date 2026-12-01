---
title: "An optional dependency is imported inside the call, and every dynamic import is declared"
kind: "instruction"
summary: "components.py fails as optional-eager for a top-level optional import and dynamic-import for an undeclared importlib.import_module; both are fixed in pyproject.toml, and stale private_imports entries must be deleted."
tags: [components, contract, optional-dependency, dynamic-import, pyfumili, maintainability]
created: "2026-11-30T07:51:43.624Z"
updated: "2026-11-30T07:51:43.624Z"
---
Two `tools/components.py check` failures catch almost every new cross-package import, and both messages name the fix if you read them: a module imported at the top of a file that the owning component lists only under `optional` fails as `[optional-eager]`, and any `importlib.import_module(name)` fails as `[dynamic-import]` until a `[[tool.xrdroot.components.dynamic]]` entry declares it. A third, `[external-undeclared]`, means the name is missing from that component's `hard`/`optional` list in `pyproject.toml`.

```text
src/xrdroot/pyroot/core/fumili.py:21  pyroot -> pyfumili         [optional-eager]
src/xrdroot/fit/backends.py:42        hist   -> <dynamic>        [dynamic-import]
src/xrdroot/fit/minuit.py:48          hist   -> pyminuit        [external-undeclared]
```

## The three fixes

- **Optional means lazy.** `xrdroot.pyroot` owns `optional = [... "pyfumili" ...]`, so `import pyfumili` at module scope is refused. Put it behind a function — `def _engine(): from ...fit import backends; return backends.require("fumili")` — and call that where the fit runs.
- **Dynamic import needs a declaration.** Add, beside the other blocks in `pyproject.toml`:

  ```toml
  [[tool.xrdroot.components.dynamic]]
  caller = "xrdroot.fit.backends"
  scope = "_first"
  statement = "importlib.import_module(name)"
  prefixes = ["pyminuit", "pyminuit2", "iminuit2", "pyfumili"]
  reason = "The fitting families are optional packages, resolved by name at fit time."
  ```
- **External names go in the owner's list.** `[tool.xrdroot.components.ownership.pyroot] optional = [...]` for the module that imports it.

## A declaration outlives the import it named

`[[tool.xrdroot.components.private_imports]]` entries carry the literal `statement`. When an import is rewritten — `from iminuit._core import MnContours` became `from .pureminuit import MnContours` — the entry goes stale and the gate fails with `Reviewed private import xrdroot.fit.minuit:contour must match exactly one current import`. Delete the entry; do not repoint it at a public module, which fails next as `A reviewed private target must name its concrete private module`. Check for this on `origin/main` before blaming your branch: it failed there for weeks.

## The complexity gate wants one responsibility per function

`python tools/maintainability.py check` counts NPath, which multiplies. A single `minimize` doing setup, a damped Newton loop and a covariance came out at `npath=3456 > limit 200`; splitting it into `_plan(...)`, `_descended(...)` and `_covariance(...)` and a twelve-line `minimize` passes with no behaviour change. Test functions are counted too — split any test with more than ten decisions.

## Do not patch sources with a shell heredoc

Writing file content through `busybox sh -c 'python - <<PY ... PY'` injects non-UTF-8 bytes (`SyntaxError: Non-UTF-8 code starting with '\x81'`), and `busybox sed -i "" -e ...` prints `sed: : No such file` while still applying some edits. Use the editor tool for every source or test edit; the shell is for reading and running.
