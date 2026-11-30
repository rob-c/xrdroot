---
title: "A merge reverts a pyproject-only change, and components check is what notices"
kind: "gotcha"
summary: "A merge silently reverted a pyproject-only change (fit = [iminuit], the mypy override, private_imports rules); components check caught it as \"stale declarations\" — run it first after any merge."
tags: [pyproject, components, merge, imerge, gate, pyminuit]
created: "2026-11-30T16:45:01.570Z"
updated: "2026-11-30T16:45:01.570Z"
---
A declaration-only change — `pyproject.toml` alone — is the shape a merge loses silently. `e3c2c546` found `fit = ["iminuit>=2.20"]`, the `[[tool.mypy.overrides]]` block for an untyped `iminuit`, component `optional` lists naming `iminuit` and two `[[tool.xrdroot.components.private_imports]]` rules for `iminuit._core` **back on `main`** after a merge, while `src/xrdroot/fit/minuit.py` still imported `pyminuit`. Nothing failed in the tests; the gate that failed was `components check`:

```text
  $ python tools/components.py check
  Component contract: Reviewed private import xrdroot.fit.minuit:contour must match exactly
  one current import; shrink stale declarations.
```

## Why that error names the right thing

A `private_imports` rule exists to allow one exact import statement. When the code stops making that import, the rule is *stale*, and the checker refuses rather than letting a permission outlive its reason. So a reverted `pyproject.toml` shows up as "stale declarations", not as "undeclared import" — the pointer tells you the *code* moved on and the *declaration* did not.

## The repair, in the order that keeps the gate readable

1. Delete a `private_imports` rule whose import is now public — `pyminuit.core` is our own public module, so no allowance is needed at all. Repointing `target` at it fails with "A reviewed private target must name its concrete private module", which is the checker saying a private rule cannot name a public module.
2. Add a `[[tool.xrdroot.components.dynamic]]` block for a new `importlib.import_module(name)` site: `caller`, `scope`, `statement`, `targets`, `reason`.
3. Name every package the code may import in the owning component's `optional` list — `fit/backends.py`'s loader reaches `pyminuit2` and `pyfumili`, so `[tool.xrdroot.components.ownership.hist] optional` must carry both, or the checker answers `hist -> pyminuit2 [external-undeclared]`.

## Check it after any rebase or merge

```bash
rg -c iminuit pyproject.toml            # must be 0
python tools/components.py check        # must say "0 undeclared imports"
.venv/bin/mypy
```

`components check` is the only gate that reads `pyproject.toml` against the code, so it is the one to run first after a merge — before believing a green pytest.
