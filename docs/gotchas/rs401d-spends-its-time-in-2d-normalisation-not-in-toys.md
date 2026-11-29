---
title: "rs401d spends its time in 2-D normalisation, not in toys"
kind: "gotcha"
summary: "rs401d exceeds 240 s with both calculators disabled: faulthandler shows the time in roofit/cubature.py `_pair_points` computing 2-D normalisation integrals, so toys/MCMC are not where to optimise."
tags: [performance, roofit, cubature, rs401d, profiling]
created: "2026-11-29T12:56:57.275Z"
updated: "2026-11-29T12:56:57.275Z"
---
`rs401d_FeldmanCousins` is not slow because of its toys, its MCMC or its Feldman–Cousins scan: with **both calculators switched off** it still runs past 240 s, and a `faulthandler` stack dump puts the time in `src/xrdroot/roofit/cubature.py` — the adaptive ND integrator, inside `_pair_points`. The cost is 2-D **normalisation integrals** computed during setup.

```bash
# both calculators off, still >240 s
sed -e 's/^import ROOT$/import xrdroot.pyroot as ROOT/' \
    -e 's/doFeldmanCousins=False, doMCMC=True/doFeldmanCousins=False, doMCMC=False/' \
    $ROOTSRC/tutorials/roofit/roostats/rs401d_FeldmanCousins.py > /tmp/x.py
python - <<'EOF'
import faulthandler, runpy, sys
faulthandler.dump_traceback_later(12, repeat=True, file=sys.stderr)
runpy.run_path("/tmp/x.py", run_name="__main__")
EOF
# Timeout (0:00:12)!  File "src/xrdroot/roofit/cubature.py", in _pair_points
```

```mermaid
flowchart LR
    A["rs401d"] --> B["model building"]
    B --> C["2-D normalisation integrals"]
    C --> D["cubature._pair_points: adaptive ND"]
    D --> E["240 s+ before any toy or MCMC"]
```

## What this rules out

Toys, the MCMC's 5000 iterations and the Feldman–Cousins scan are all *after* the expensive part — 20 iterations and 0 iterations cost the same, so optimising them would buy nothing. Any work on this tutorial has to start at the integral: cache a normalisation per (range, parameter values), decompose a product pdf into 1-D integrals where its factors allow it, or make `cubature` evaluate the integrand in batches (it already knows how to be vectorised).

## The rule

Profile the *setup* before the *loop*: a tutorial named after a toy study can spend all its time in the model's own integrals, and "it's the toys" is a guess that costs a day of vectorisation for no speedup.
