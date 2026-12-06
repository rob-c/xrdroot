---
title: "An isolation floor shrinks when the scope list is complete"
kind: "discovery"
summary: "A component's isolation \"floor\" may just be a stale scope list: hist carried 529 statements as floor that two missing pyproject entries (ndhist, pureminuit engine tests) removed."
tags: [coverage, components, isolation, hist, scope]
created: "2026-12-06T05:53:47.897Z"
updated: "2026-12-06T05:53:47.897Z"
---
A component's isolation scope list is data, and it goes stale in both directions: engine-test files get written without being added to `[tool.xrdroot.components.tests.<component>]`, and the missing entries masquerade as a structural coverage floor. The `hist` scope was missing `tests/test_ndhist_engine.py` and `tests/test_fit_pureminuit.py` — together they covered 529 statements of hist-owned modules (`ndhist.py` 202, `fit/pureminuit.py` 252, `sparse.py` 68, and the fit/function tails), which the standing "hist floor" ask had been carrying as if it were unreachable.

## Add the missing files, then re-quote the floor

Measure the scope the same way every time: run the declared scope's files with `--cov=` over each module the component owns (the `modules` list under `[tool.xrdroot.components.ownership.<component>]`), and sum the unexercised statements with `python -m coverage report`. Before quoting a floor as structural, diff the scope's declared paths against the test files that import the component's modules — `grep -rln "xrdroot.<module>" tests/*.py` — and add the ones with no fixture reads and no imports from a higher component. `tests/test_ndhist_engine.py` (imports only `xrdroot.fillrandom`, `xrdroot.ndhist`, `xrdroot.sparse`) and `tests/test_fit_pureminuit.py` (imports only `xrdroot.errors`, `xrdroot.fit.pureminuit`) were both in-discipline and two pyproject lines took the floor from 629 to 100 — of which the documented structural 50 (`formula/select.py` 20, `formula/parser.py` 15, `formula/loops.py` 15) is what remains.

```mermaid
flowchart LR
    A[Scope run: 629 unexercised] --> B{Every file that imports an owned module listed?}
    B -->|no| C[Add the missing test files]
    C --> D[Floor 100]
    B -->|yes| E[Quote as structural: 50]
    D --> F[50 structural + 50 fit/function tails]
```

The remaining 50 non-structural statements (fit/guesses 26, fit/backends 8, function/numeric 7, function/mathformula 4, fit/fraction 4, ndhist 1) belong to the pyminuit flip's files and `tests/test_fit_two_variables.py`, which reads `tests/data/two-variable-fits.json` at import time — whether a committed reference table counts as a fixture read under the scope's discipline needs its own decision before that file joins the scope.
