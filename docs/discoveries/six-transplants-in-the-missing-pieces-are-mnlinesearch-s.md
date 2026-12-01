---
title: "Six transplants in, the missing pieces are MnLineSearch's schedule and the internal coordinates"
kind: "discovery"
summary: "Seed, gradient and update wired together still fail (8 red, NFcn 283); the missing load-bearing pieces are MnLineSearch's two-point schedule and the internal coordinates, so the port must be faithful from the ROOT sources."
tags: [pyminuit2, minuit2, port, line-search, measured]
created: "2026-11-30T16:59:13.045Z"
updated: "2026-11-30T16:59:13.045Z"
---
The sixth and widest attempt — `MnSeedGenerator`'s `2·up·step²` seed, Minuit2's two-point gradient with a value-relative step, and `DavidonErrorUpdater`, wired into `MnMigrad` **together** — still does not land: **8 failed** (baseline 5), `NFcn` **283**. Reverted unshipped. What is still missing is the piece that cannot be approximated: `MnLineSearch`'s own two-point schedule (`a1 = 1`, `a2 = 2a1` or `a2 = a1/2`, then a parabola through **three** points with Minuit2's `gtol`/`maxiter` constants) and `MnUserTransformation`'s internal coordinates, which is where the `1.0` first step actually lives.

```text
  baseline (our own descent)                       5 failed / 116 passed   NFcn 247
  seed + 2p-gradient + davidon together            8 failed                NFcn 283   (reverted)
  seed alone                                       7 failed                NFcn 339   (reverted)
  cheap gradient alone                             7 failed                NFcn 199   (reverted)
  scaled coordinates u = x/step                    7 failed                          (reverted)
  MnPosDef after every update                      7 failed                          (reverted)
```

## The lesson of six attempts

Ours already *is* a variable-metric descent with a Minuit-shaped line search; Minuit2's differs in its line search's schedule and its internal coordinates, and those two are load-bearing for the call count and the stopping point. Every partial transplant changes the tuning of the rest: the seed fixes the first step's scale, the line search spends its points relative to that scale, and the EDM then reads a different trajectory. There is no incremental path from ours to theirs — the remaining work is a **faithful port of `VariableMetricBuilder.cc`, `MnLineSearch.cc` and `MnSeedGenerator.cc` from the ROOT sources**, checked against `~/.local/root-oracle` run by run, not a rearrangement of what `src/pyminuit2/__init__.py` already has.

## What the port has to work from

- Sources: `math/minuit2/src/VariableMetricBuilder.cxx`, `MnLineSearch.cxx`, `MnSeedGenerator.cxx`, `DavidonErrorUpdater.cxx` in the ROOT checkout (`/Users/rcurrie/src/.xrdroot-scratch/rootsrc`).
- Arithmetic already landed and pinned: `src/pyminuit2/builder.py` (`seed_metric`, `parabola`, `davidon`, `nearest_positive_definite`) — nine formula tests.
- Acceptance: `NFcn == 74` **and** the two `pol1` fits at `rtol=1e-9` **and** Ifit **and** the fraction fitter, in one commit. Anything that changes the failure set without shrinking it is a trade, not a gain.

```bash
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q -p no:cacheprovider \
    tests/test_pyminuit.py tests/test_pyminuit2_oracle.py tests/test_pyminuit2_builder.py \
    tests/test_pyroot_minuit2.py tests/test_fit_root.py tests/test_fit_graphs.py \
    tests/test_pyroot_fractionfitter.py
# 5 failed / 116 passed is the baseline to beat.
```
