---
title: "The venv is the gtest binaries' engine, not the sibling kit"
kind: "gotcha"
summary: "Built gtest binaries import engines from the venv, not the sibling kit — a mid-wave pip install re-based every rootsuite measurement; pin the venv's editable engines before any A/B."
tags: [rootsuite, venv, engines, gtest, measurement, wave-loop, pip, kit]
created: "2026-12-21T19:32:10.936Z"
updated: "2026-12-21T19:32:10.936Z"
---
A built gtest executable is a `#!/bin/sh` wrapper that sets `PYTHONPATH=<worktree>/src` **only** — nothing else. Every engine import inside the test binary (pycxx, pyrootfile, pyrdf) resolves from the **venv's site-packages**, not from the sibling kit under the worktree. The sibling `*/src` glob serves the harness process and hand-run `pytest` with an explicit `PYTHONPATH`, but the binaries that ctest parity is measured with read the venv.

This bit the RNTuple wave RN1 harvest: at 17:38 mid-wave, an editable `pip install -e /tmp/pycxx-28` (a different pycxx lineage, `pycxx-2.8.0.post5` at `61f3909`) replaced the venv's pycxx, silently re-basing every later rootsuite measurement on an unverified engine. Three floor tests (ntuple_basics, ntuple_cast, ntuple_checksum) "regressed" in the harvest; the A/B matrix (xrdroot tip × venv pycxx bdda0ad/3c66ef6/61f3909) showed the true split: r1's five engine commits fixed ntuple_endian but broke basics/cast; the landed r4 merger commit broke checksum; and the venv swap made every probe ambiguous until the venv was pinned back to the campaign's engine.

The kit-vs-venv split also invalidates A/B probes done in a second worktree: `/tmp/xr-gtree` carries non-`py*` siblings (`numpy/`, `xrdcore/`, `xrdsec/`, `cffi/`, `cryptography/`, `asn1crypto/`) that a fresh `git worktree add` does not copy, and `git -C <sibling> log` on the non-repo dirs walks up to the parent xrdroot repo, making them *look* like checkouts of the xrdroot tip. A probe worktree without those siblings is not the same environment.

The repair: `pip install -e /tmp/pycxx-wt --no-deps` into the shared venv (now `__editable__.pycxx-2.9.2.pth` → `/tmp/pycxx-wt/src`), so the venv, the kit and the verified engine suite (1170 passed) all agree.

```mermaid
flowchart LR
    H[harness process] -->|"PYTHONPATH = worktree/src + kit */src"| K[sibling kit dirs]
    B[built gtest binary] -->|"PYTHONPATH = worktree/src only"| V[(venv site-packages)]
    V -->|editable .pth| E[engine worktree /tmp/pycxx-wt]
    K -.shadowed for binaries.-> V
```

## How to verify which engine a measurement used

```bash
KIT=$(ls -d /tmp/xr-gtree/*/src | tr '\n' ':')
PYTHONPATH="/tmp/xr-gtree/src:$KIT" .venv/bin/python -c "import pycxx; print(pycxx.__file__)"
cat .venv/lib/python3.11/site-packages/__editable__.pycxx*.pth
head -c 300 <run>/work/tree/ntuple/test/<binary>   # shows the hardcoded PYTHONPATH
```

## Rules this imposes

- Before any rootsuite A/B, cat the venv's `__editable__` pth files; the venv is part of the measurement.
- Never `pip install` into the shared venv from a lane; engines live beside the worktree, and the venv's editable pointer should name the campaign's engine worktree.
- A probe in a second worktree must symlink **all** siblings, not just `py*` — the non-`py` dirs (`numpy`, `xrdcore`, `xrdsec`, `cffi`…) are part of the environment.
