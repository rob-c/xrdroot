---
title: "The maths survey is half full, and the rest is queued by library"
kind: "decision"
summary: "426 of 668 maths classes answer now (Smatrix, GenVector and Matrix complete); the remaining 241 are queued per library with why each needs its own session."
tags: [maths, mathcore, minuit2, mathmore, queue, survey]
created: "2026-11-29T17:08:02.622Z"
updated: "2026-11-29T17:08:02.622Z"
---
The maths split is half done, and the half that is done is measured: `python tools/maths_survey.py` reports **426 of 668 classes present, 241 missing**, up from 192/475 when the survey landed. `Smatrix` (172), `GenVector` (116) and `Matrix` (56) answer every class ROOT's dictionary lists; `MathCore` (37/160), `Minuit2` (33/106), `MathMore` (10/52) and `Minuit` (2/5) do not.

```mermaid
flowchart LR
  spec["tools/maths_api.json<br/>668 classes"] --> survey["tools/maths_survey.py"]
  ns["xrdroot.pyroot.ROOT"] --> survey
  survey --> base["tools/maths_baseline.json<br/>ratchet"]
  base --> queue["--missing --library NAME<br/>= the next session's queue"]
```

## What the remaining 241 are, in the order that pays

| library | missing | what it is | why it is not a quick pass |
|---|---:|---|---|
| MathCore | 123 | `Random<Engine>`, `MixMaxEngine<17,0>`, `RanluxppEngine<2048>`, `StdEngine<…>`, `TRandomGen<…>`, `KDTree`, the options classes | the engines must reproduce ROOT's streams bit for bit; each needs an oracle-pinned transcription |
| Minuit2 | 73 | `MnSeedGenerator`, `MinimumState`, `VariableMetricBuilder`, the parameter transformations | they must behave as C++ Minuit2 does while this project fits through iminuit, so each wants an oracle-differential test |
| MathMore | 42 | 16 GSL RNG engines, `GSLRandomEngine`, `GSLQRng*`, the `Vavilov*` family, the GSL integrators and minimisers | the Vavilov code is CERNLIB's `G100` port (it lives on the `backup/core-primitives-local` branch, not on `main`), and the engines are again bit-exact work |
| Minuit | 3 | `TMinuitMinimizer`, `TLinearMinimizer`, `TFitter` | cheap: the `Minimizer` interface under ROOT's names |

## What a session must do

One library at a time, starting from `python tools/maths_survey.py --missing --library MathMore`: implement, pin against `~/.local/root-oracle/bin/root`, and re-run `--json tools/maths_baseline.json` so the ratchet records the gain. A class that resolves but answers nothing is worse than a missing one, because the method count hides the emptiness.
