---
title: "The current tree passes 558 of 1189 tutorials, in 258 causes"
kind: "discovery"
summary: "Fresh full run: 558/1189 tutorials PASS against ROOT; the 631 not-PASS are 323 SKIP (harness), ~130 DIFF (print/pixel), ~86 UNSUPPORTED, ~70 FAIL — 258 causes, largest 7."
tags: [tutorials, measurement, why-script, skip, diff]
created: "2026-11-29T03:14:13.203Z"
updated: "2026-11-29T03:14:13.203Z"
---
The current tree passes **558 of 1189 tutorials** against ROOT's own output, and the not-PASS 631 fall into **258 causes** whose largest single group is **7 tutorials** — so the remaining work is a tail, not a project. Run the analysis yourself before planning anything; the file is small and says more than any summary.

```bash
python -m tools.tutorials run --tutorials ~/src/.xrdroot-scratch/rootsrc/tutorials --jobs 10 \
  --oracle-prefix ~/.local/root-oracle --xrdroot-src $PWD/src --out RUN_DIR
python ~/.cache/xrdroot-runs/why.py RUN_DIR/results.json | head -40
# 1189 tutorials; 558 PASS
# 631 not PASS, in 258 causes
# 323 SKIP   (no message)                      <- the harness, not xrdroot
#   7 FAIL / 7 DIFF / 7 FLAKY / 6 UNSUPPORTED ...
```

```mermaid
flowchart LR
    A["631 not PASS"] --> B["323 SKIP: harness cannot express"]
    A --> C["~130 DIFF: print + pixel fidelity"]
    A --> D["~86 UNSUPPORTED: one name each"]
    A --> E["~70 FAIL: real bugs"]
    A --> F["12 FLAKY / ORACLE-FAIL: ROOT is not repeatable"]
```

## Why the shape matters

**323 of the 631 are SKIP** — GUI, compiled and dictionary-driven tests the harness never gives xrdroot a chance to fail. The next largest bucket is **fidelity**, not functionality: `*Entries : N : Total = N bytes File Size = …*`, `NCalls = N`, `Minimizer is …`, and RooFit's `INFO:NumericIntegration/Caching/Plotting` lines, each of which usually clears a `.C`/`.py` pair at once. Only after those comes one-name-at-a-time implementation.

## The benchmark split that keeps being worth checking

`df101` costs **254 s** as the harness runs it (four remote `root://` files) and **3.6 s** on one local file, of which 1.4 s is importing xrdroot. `df102` is **59 s** with `EnableImplicitMT` and **144 s** without. A tutorial's wall time must be split into fetch and compute before it is called slow — the reader itself does 200 000 rows in 0.01 s.
