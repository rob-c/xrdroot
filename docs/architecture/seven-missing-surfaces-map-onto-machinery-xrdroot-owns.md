---
title: "Seven missing surfaces map onto machinery xrdroot already owns"
kind: "architecture"
summary: "MnUserParameterState, THnSparseD, TProfile2Poly slicing, TTreeReader value types, TTreeFormula, TClass/TMethod, TRint/TSystem/TPluginManager: five wrap machinery already present, two are recording objects."
tags: [minuit2, hists, trees, reflection, architecture, roadmap]
created: "2026-11-30T07:16:24.603Z"
updated: "2026-11-30T07:16:24.603Z"
---
Seven surfaces the dump calls missing, and what each must become: five are Python-shaped wrappers over machinery xrdroot already has (iminuit, NumPy arrays, the translator's reflection data), and two — `TRint` and `TSystem` — are recording objects whose every real effect is either a process or a terminal that does not exist in a pure-Python kit.

```mermaid
flowchart TD
    A["Minuit2: MnUserParameterState / MnApplication"] --> A1["param vector + covariance over iminuit's MnUserParameters"]
    B["Hist: THnSparseD"] --> B1["sparse dict of bin tuples -> dense array on demand"]
    C["Hist: TProfile2Poly slicing"] --> C1["polygon bins -> matplotlib Path containment"]
    D["TreeReader value types"] --> D1["TTreeReaderValue of every scalar/array/stl type"]
    E["TTreeFormula internals"] --> E1["precompiled expression over branch arrays"]
    F["Core reflection: TClass, TMethod"] --> F1["the translator's class table, read back"]
    G["Core: TRint"] --> G1["record commands, ProcessLine runs them, no terminal"]
    H["Core: TSystem"] --> H1["filesystem + env, no shell, no signals"]
```

## The one rule that decides each

A surface is implementable when it maps onto a Python object xrdroot already owns, and it is a recording object when the effect would be a process, a terminal, a signal or a window. `TSystem::Exec` and `TRint`'s prompt are the second kind: they record, they answer for the effect they would have had, and they never spawn anything.

## Order, by cost and by what unblocks what

1. `TRint` and `TSystem` — recording objects, no engine, an afternoon for both.
2. `TClass`/`TMethod` — read the translator's class table back; one accessor per ROOT query.
3. `THnSparseD` — a dict keyed by the bin tuple, `GetBinContent` on demand, dense array only for `Projection`.
4. `TTreeReaderValue` types — one table of branch type to converter, the reader already exists.
5. `TProfile2Poly` slicing — polygon containment through `matplotlib.path.Path`, already a dependency of the plot extra.
6. `TTreeFormula` internals — compile the expression once over branch arrays, expose `EvalInstance`.
7. `MnUserParameterState`/`MnApplication` — last, because it wraps iminuit state that only a finished fit produces.
