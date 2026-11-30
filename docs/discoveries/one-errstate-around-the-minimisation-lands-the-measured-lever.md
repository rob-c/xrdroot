---
title: "One errstate around the minimisation lands the measured lever"
kind: "discovery"
summary: "The errstate hoist landed (a653abc5): 12.5% off a fit's CPU by process-time ratio; the seven per-call guards are null contexts. Wall-clock under load is not evidence; main's red (100/70 clean) is the concurrent agents', not this."
tags: [performance, fits, numpy, errstate, profile]
created: "2026-11-30T23:56:11.796Z"
updated: "2026-11-30T23:56:11.796Z"
---
The errstate hoist — the "next cheap lever" the TH1::Fit profile named — is landed (`a653abc5`): **12.5% off a fit's CPU time** (4.79 → 4.18 ms by `process_time`, the A/B/A ratio measured under a loaded machine, since wall-clock there swings ±15% between runs). One `quiet_arithmetic()` around the minimisation in `fit/minuit.py::minimize` sets the ambient `errstate(all="ignore")`; `arithmetic_quiet(**how)` in `function/numeric.py` returns a null context when that holds, and the seven per-call guards (`function.py`'s two `all="ignore"` around the formula tree, `cost.py`'s five around the chi-square, the log and the Pearson weights) use it. The values are unchanged — an `errstate` is a warning policy, not arithmetic — and the guard pair measured at 1.58 µs versus 0.12 for a null context, 248 pairs per fit.

```bash
# the load-immune measurement: CPU time, not wall, min of three runs of 300 fits
python /tmp/ab_cpu.py   # with: 4.18 ms, without: 4.79 ms, with again: 4.22 ms
```

```mermaid
flowchart TD
    A["minimize(): one errstate(all=ignore) around migrad/hesse/minos"] --> B["_QUIET flag set"]
    B --> C["arithmetic_quiet() answers nullcontext() instead of errstate()"]
    C --> D["seven per-call guards cost 0.12 us each, not 1.58"]
    D --> E["248 pairs per fit saved: 12.5 percent CPU"]
```

## What was measured on the way

**Wall-clock on a contended machine is not evidence.** The same A/B gave 1.85 ms then 6.4-9.4 ms across runs while other processes ran; only `time.process_time` ratios held still — always measure a fit's cost as a CPU-time ratio under load, or wait for a quiet machine.

**Main is currently red from the concurrent agents' work, independent of this change.** The clean tree runs 100 failed / 70 errors (the `test_pycint_library` dictionary errors among them); with the errstate hoist it is 95 / 70, the fit family stays exactly at its known 13, and nothing in the change touches the red set.

## What is next

The remaining per-call cost in TH1::Fit is the formula-tree evaluation itself — the compiled-FCN session's target, with the RooFit minimizer's NLL errstates a candidate for the same hoist on its path.
