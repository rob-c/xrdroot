---
title: "rs401d's FVAL difference is RooFit's cloned-pdf NLL normalisation, not the formula"
kind: "discovery"
summary: "rs401d's FVAL DIFF: xrdroot computes the textbook extended NLL exactly; ROOT's cloned-pdf NLL deviates parameter-dependently, flipping the fit's minimum."
tags: [roofit, roostats, nll, extended-likelihood, rs401d, fitting]
created: "2026-12-21T04:31:17.713Z"
updated: "2026-12-21T04:31:17.713Z"
---
The two `rs401d_FeldmanCousins` tutorials (`roofit/roostats/rs401d_FeldmanCousins.C` and `.py`) DIFF on the `FVAL` line the fit prints (ROOT −1143.51 vs xrdroot −1131.34 in the .C; −1145.92 vs −133.88 in the .py — typo guard: −1133.88). Probing both sides with a copy of the tutorial that stops after `fitTo` (kept at `/tmp/rs401d-dump/dump.C`, outputs `oracle-dump.txt` and `/tmp/rs401d-xrd/xrd-dump.txt`) localised the cause precisely. The toy data is byte-identical (692 events, same order — the seed-3 stream matches), and every PDF piece matches to 17 digits: the oscillation formula, the L-projection, the 2-D integral of the extended term, the model's normalisation over E, the log-likelihood sum over data, and `expectedEvents`. xrdroot's NLL is exactly the textbook extended likelihood — `mu − Σ log m(x_i)` — which a clean ROOT process also computes when the pieces are evaluated by hand on the in-place model (bit-for-bit the same three grid points as xrdroot).

ROOT's own NLL **object** is what differs: `createNLL`/`fitTo` evaluate a *cloned* pdf (RooAbsOptTestStatistic's cloneTree, wired to the data), and the clone's per-event normalisation integral deviates from the in-place model's by a parameter-dependent few percent — NLL(1, 0.02) is 49.5 *below* the textbook value there and NLL(40, 0.006) is 40.3 *above* it. On this oscillatory neutrino surface that deviation flips which local minimum the fit finds.

```text
                  same data, same mu, same sumlog
   ROOT in-place model ──textbook NLL──>  xrdroot NLL  ✓ identical
          │  cloneTree + wireAllCaches
          ▼
   ROOT NLL object  ── per-event normalisation off by ~5%
          │                  (history-sensitive)
          ▼
   different surface → different minimum:
   ROOT fit: (40,.006) → Δm²≈1.0,  FVAL −1143.51, Nfcn 85
   xrdroot fit: (40,.006) → Δm²≈37.5, FVAL −1131.34, Nfcn 33
```

Both are valid minima of *their own* functions; only one matches ROOT's printed bytes. The deviation is also history-sensitive — extra `getVal`/`createIntegral` calls before the NLL is built shift the clone's grid values (probe-free run: −1143.51/−1090.83; the same grid after component probes: −1113.01/−1097.25), so reproduction needs RooAbsOptTestStatistic's clone-and-wire-all-caches behaviour mirrored, not just the formula. Fixing this is RooFit-clone-normalisation parity work in `xrdroot.roofit` — the same machinery the AGENTS.md speed item (vectorise the likelihood) touches — and it will also change every RooFit FVAL the suite compares. The single-event probe (a one-entry dataset's NLL of 517.7 where the in-place model gives 3.91) shows the clone pathology starkly and is the cheapest reproduction of it.

## Decisive numbers to reproduce (clean process, no probes before the NLL)

| point (Δm², sin²2θ) | ROOT NLL object | textbook (= xrdroot) |
|---|---|---|
| (1, 0.02) | −1143.5130578 | −1094.0512797 |
| (40, 0.006) | −1090.8317110 | −1131.1489195 |
| (10, 0.01) | −1118.5430421 | −1110.6282892 |

with sumlog = −2707.1266676 / −2702.2445615 / −2711.7499026 and mu = 501.7536181 / 692.0174124 / 575.7604161, identical on both sides.
