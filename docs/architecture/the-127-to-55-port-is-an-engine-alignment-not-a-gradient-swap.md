---
title: "The 127-to-55 port is an engine alignment, not a gradient swap"
kind: "architecture"
summary: "pyminuit2's descent is custom end to end (_seeded 2n+1 calls, parabolic _search, Newton _polished, _restarted), so matching ROOT's 55 calls means realigning the engine with the three inputs and constants listed."
tags: [minuit2, performance, architecture, roadmap, engine]
created: "2026-11-30T19:51:24.464Z"
updated: "2026-11-30T19:51:24.464Z"
---
Reading pyminuit2's descent end to end settles the scope of the 127→55 FCN-call gap: **it is an engine alignment, not a gradient swap**. The minimiser around the gradient is custom — `_seeded` spends 2n+1 FCN calls on a diagonal Hessian for the metric (pyminuit2/__init__.py:526-545), `_search` is a parabolic line search (:450-471), `_polished` adds Newton steps on a full Hessian at up to 8 rounds (:641+, `_curved` costing 1 + 2n + 4·n(n-1)/2 calls per round), and `_restarted` re-runs `_start` wholesale. Swapping only `Problem.gradient` (:374, Richardson, 4 FCN/param) for Minuit2's adaptive `Numerical2P` rule changes the input to every one of those, so the pinned numbers re-pin from scratch.

```bash
busybox awk 'NR>=450 && NR<=560 {printf "%d: %s\n", NR, $0}' src/pyminuit2/__init__.py
# 450 _search: parabolic line search, MAX_SHRINKS halvings + a parabola foot
# 494 _start:  values, value, gradient  — and _seeded(values) costs 2n+1 FCN
# 526 _seeded: diagonal of the Hessian by central differences
# 557 _swept:  the descent loop; _settled on EDM_CRITERION * tol * UP
# 588 _restarted: a stalled descent run again from _start
```

```mermaid
flowchart TD
    A["_start: _seeded (2n+1 FCN) + gradient (4n FCN)"] --> B["_swept: _direction, _search (parabolic), _step"]
    B --> C["_polished: Newton on _curved's full Hessian (up to 8 rounds)"]
    C --> D["_restarted on failure: back to _start"]
    E["Minuit2 C++: InitialGradient (0 FCN) + Numerical2P (2/cycle) inside VariableMetricBuilder's own loop"] -.replaces all of A-D.-> A
```

## The three inputs the port must supply

1. **`up`** (errorDef): `dfmin = 8·eps2·(|fcnmin| + up)` needs it; `_Problem` does not hold it today.
2. **Parameter errors**: `InitialGradientCalculator` builds `dirin = max(½(|vplu|+|vmin|), gsmin)` from each parameter's error and bounds, `g2 = 2·up/dirin²`, `grd = g2·dirin`, `gstep = max(gsmin, 0.1·dirin)` — zero FCN.
3. **`fcnmin`**: the value at the point, which the descent already has and `gradient()` must be handed.

Constants, from the sources: `Eps2 = 2·sqrt(Eps)`, `vrysml = 8·Eps²`, strategy 1 → `GradientNCycles=3`, `GradientStepTolerance=0.3`, `GradientTolerance=0.05`; the per-parameter loop clamps `step` by `optstp`, `0.5` for bounded, `10·gstep` above and `max(vrysml, 8·|eps2·x|)` below, breaking on either tolerance.

## The sequencing that makes it safe

The 26 fit-test failures on main (baseline `/tmp/base26.txt`) are from the concurrent pyminuit refactor and sit exactly where this port lands — repair those first, then port with the oracle's NCalls=55 as the acceptance test and `test_pyminuit2_oracle.py`'s 57 passing tests as the pin. Expected yield when it lands: ~45% off both `TH1::Fit` and the binned NLL, whose costs are FCN-count-bound.
