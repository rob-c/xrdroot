---
title: "A break that never fires is dead code the gate can see"
kind: "gotcha"
summary: "The trimmed-fit loop's convergence break never fired because the set settles asymptotically; replace unreachable convergence tests with a fixed pass count, and keep new tests inside their file's declared component scope."
tags: [fits, coverage, loops, components, rob]
created: "2026-11-29T00:34:09.137Z"
updated: "2026-11-29T00:34:09.137Z"
---
A convergence `break` that never fires is worse than no loop bound: it hides dead code, and the 100 % branch-coverage gate finds it. The trimmed-fit loop in `src/xrdroot/fit/linear.py` kept reporting one partial branch — `if worst >= widest ...: break` — through three attempted fixes (set equality, worst-residual comparison, then a tolerance), because in that formulation the kept set converges **asymptotically**: every refit nudges the boundary point, so the loop always ran its full 20 passes and the `break` was unreachable.

```bash
pytest -q -p no:cacheprovider tests/test_fit_graphs.py --cov=xrdroot --cov-report=term-missing
# src/xrdroot/fit/linear.py  71  0  10  1  99%   73->83      <- the branch that never fires
```

```mermaid
flowchart LR
    A["refit on the kept points"] --> B{"did the kept set repeat?"}
    B -->|"never, in practice"| C["loop exhausts its 20 passes"]
    C --> D["the break is dead code"]
    D --> E["coverage: 1 partial branch, caret branch unreachable"]
    E --> F["drop the break, keep a fixed pass count"]
```

## The rule

When a convergence test cannot be shown to fire, replace it with a **fixed iteration count** and say why in a comment — the result is identical to within the fit's tolerance, the loop is honest about what it does, and there is no unreachable branch to argue with. Writing

```python
#: ROOT stops when the set settles; in this formulation it settles asymptotically, so a
#: fixed count is simpler and equivalent to within the tolerance of the fit.
TRIMMING_PASSES = 20
```

is better engineering than a `break` that a reader would assume is doing work.

## Two smaller things this cost

`ROB` must be parsed **without** a word boundary — `QNROB=0.8` contains `NROB`, so `\bROB` silently matched nothing and the fit ran plain (slope 2.30 instead of 3.0). And a new test in `tests/test_fit_graphs.py` must stay inside that file's **declared component scope**: importing `xrdroot.pyroot.core` or `xrdroot.pyroot.graphics` fails `tools/components.py check` with *"imports … outside its declared closure"*; the engine API (`Graph.new(...).fit("pol1", "QNROB=0.8")`) is what belongs there.
