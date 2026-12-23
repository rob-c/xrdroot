---
title: "The tutorials harness's working environment: the session venv, a numpy-2 kit sibling, and offscreen"
kind: "discovery"
summary: "tools.tutorials needs the session-20261212 venv, a numpy-2 sibling kit (vo008's whole DIFF), QT offscreen; busybox git worktree needs mkdir -p first."
tags: [tutorials, harness, numpy, environment, worktree, source-trees]
created: "2026-12-21T04:31:01.879Z"
updated: "2026-12-21T04:31:01.879Z"
---
Running `tools.tutorials` against a worktree needs three environment pieces that the AGENTS.md command alone does not name. First, the harness's own Python must import `xrdroot` **and** the engines: the venv at `/Users/rcurrie/src/xrdroot/.venv` has pycxx 2.8.0.post5, which predates the symbols main's src imports (`moved_in`, `pointer_moved`), so a run from it exits 2 with "Pictures cannot be compared". The environment that works is the operator's session venv `~/.cache/xrdroot-runs/session-20261212/next/venv/bin/python` (its site-packages hold the dev engines pycxx 2733f0a, pyfit, pyroofit, pyrootfile, pytmva, pygeom, pycanvas), invoked with `PYTHONPATH=<worktree>/src` and `--python <that venv>`. Second, `source_trees()` (tools/tutorials/harness.py:335) puts every `<worktree>/*/src` with a `pyproject.toml` on the children's PYTHONPATH — the rootsuite kit pattern — so an engine or a library checkout placed inside the worktree shadows the venv's. Third, `QT_QPA_PLATFORM=offscreen` is needed for the graphics tutorials.

The numpy major version is part of the comparison: the oracle's python is 3.13 with numpy 2.5.4, and `vo008_numpyInterface.py` prints `[x for x in np.asarray(vec)]`, whose repr is `np.float32(1.0)` on numpy ≥ 2 but `1.0` on 1.x — the whole vo008 DIFF is that one line. Fix it without touching the operator's venv by installing a sibling kit: `pip install --target /tmp/xr-tut/np2/src "numpy>=2,<3"` plus an empty `/tmp/xr-tut/np2/pyproject.toml`, and every child sees numpy 2.4.6 before the venv's 1.26.4. vo008 then PASSES. The harness compares images through `xrdroot.pyroot.graphics.compare_images`, which is a function reached by `getattr` on the package — `import xrdroot.pyroot.graphics.compare_images` in a probe fails with ModuleNotFoundError even though the harness works; use `getattr(import_module("xrdroot.pyroot.graphics"), "compare_images")`.

One git trap on the way there: the busybox git drop-in names a new worktree's admin directory after the *branch* (`git worktree add -b fix/tutorials …` makes `.git/worktrees/fix/tutorials`) and does not mkdir -p the intermediate, so the command fails with "failed to make directory … No such file or directory" until `mkdir -p .git/worktrees/fix` is run first.

## The working command

```text
P=~/.cache/xrdroot-runs/session-20261212
cd <worktree> && export PYTHONPATH=<worktree>/src QT_QPA_PLATFORM=offscreen
$P/next/venv/bin/python -m tools.tutorials run \
  --tutorials /Users/rcurrie/src/xrdroot/rootsrc-6.40/tutorials --jobs 4 \
  --oracle-prefix ~/.local/root-oracle --xrdroot-src <worktree>/src \
  --python $P/next/venv/bin/python --out /tmp/tut-run1 \
  --only <tutorial>… --also-vetoed needs --also-vetoed "not a"
```

The oracle's outputs are cached in `~/.cache/xrdroot-tutorials/oracle/6.40.04/<sha>/result.json` (content-addressed; `.stdout` is inside) and re-running is cheap — rs401d's two 250-second tutorials dominate a run.
