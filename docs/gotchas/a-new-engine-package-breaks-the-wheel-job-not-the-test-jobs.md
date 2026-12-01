---
title: "A new engine package breaks the wheel job, not the test jobs"
kind: "gotcha"
summary: "A new package under src/ works everywhere in CI except the clean-wheel check, because the editable install shares the whole src tree while the wheel only ships the hatch packages list — add it there and verify with pip wheel."
tags: [wheel, packaging, hatch, pyntuple, distribution, ci]
created: "2026-12-01T20:54:18.383Z"
updated: "2026-12-01T20:54:18.383Z"
---
When a new engine package appears under `src/` (like `pyminuit`, and now `pyntuple`), the test jobs stay green while the distribution job dies: `pip install -e .` puts the whole `src` directory on the path (hatchling's editable install writes `_editable_impl_xrdroot.pth` containing `…/src`), so every sibling package imports fine in CI's test matrix — but the *wheel* only contains what `[tool.hatch.build.targets.wheel] packages` lists, and a clean environment's first `import xrdroot` fails on `ModuleNotFoundError: No module named 'pyntuple'` if the new package is missing from it.

```text
pip install -e .            → .pth with "…/src"      → pyntuple importable in every test job
python -m build             → wheel from packages   → pyntuple absent → clean venv's import dies
```

The distribution job runs so rarely in a red period (a component step fails first and the job never reaches it, or the next push cancels the run) that the break can land unnoticed for hours — the pyntuple extraction's wheel gap was only seen because a merge happened to let CI reach the step.

## What to do

Two lines of ritual for every new package beneath `src/` or a sibling project directory:

1. Add it to `[tool.hatch.build.targets.wheel] packages` — the editable path and the wheel contents are both built from it.
2. Verify without a full clean environment: `python -m pip wheel --no-deps -w /tmp/wheeltest .`, list the archive (`zipfile.ZipFile(...).namelist()`), confirm the package's files are there, then import xrdroot from the extraction with it first on `PYTHONPATH`.

Packages absent from the wheel but imported lazily (`pyminuit`, `pyrdf`) do not break the check script — only module-level imports like `xrdroot.errors` do. That is not a reason to leave a hard layer out: `pyntuple` is a hard dependency of `core` and `io` and must ship.
