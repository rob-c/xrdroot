---
title: "The merge with a cancelled run grew the pytest red to 47, and it was not mine"
kind: "gotcha"
summary: "The pyrdf/pyntuple merge grew main's pytest red from 4 to 47 behind a cancelled CI run; attribute via the first run where pytest could run, and check the shared checkout for uncommitted fixes."
tags: [ci, attribution, merge, fit, session]
created: "2026-12-01T17:01:55.358Z"
updated: "2026-12-01T17:01:55.358Z"
---
Main's pytest red grew from 4 fit/minuit tests to 47 with the pyrdf/pyntuple/gVirtualX merge, and none of it is the viewer campaign's: the merge landed with its CI run cancelled, so its own latent failures never showed until my alias fix let the test jobs reach pytest.

## How the 47 were attributed

Three pieces of evidence, in order of decisiveness. First, `gh run view` of the merge window: the run for the merge itself was cancelled, and the next completed run (my first push) died at the `fresh component imports` step — pytest never ran, so the latent set was invisible (this is exactly the pattern `docs/gotchas/a-red-component-step-hides-the-state-of-the-full-pytest-suite.md` documents, written by the merge's own author). Second, the first run where pytest could run — one contract-tool fix later, whose only delta from the merge is `modulealiases.py` and `pyproject` alias tables — shows the same 47 distinct failing names as the next run after that: the set is stable and predates every commit of the landing campaign. Third, a `workflow_dispatch` CI run on a temp branch pinned to the parent commit reproduces the isolate and distribution failures exactly and never reaches pytest — the parent was already red in the gates my commits repaired.

```mermaid
flowchart LR
    m[pyrdf/pyntuple merge, CI cancelled] --> a[46688478564: dies at component imports]
    a --> alias[my alias fix] --> b[46691080819: pytest runs - 47 reds appear]
    b --> wheel[my wheel fix] --> c[46693956209: same 47, distribution green]
    parent[parent commit via workflow_dispatch] -. same isolate + distribution reds .-> a
```

## Whose red it is

The 47 sit in the roofit/roostats/minuit/session cluster, the tests are byte-identical before the merge (no test file changed in the window), and the merge's author's own doc says the fixes for part of this cluster were **uncommitted working-tree edits in the shared checkout** at merge time. The shared checkout still holds a large uncommitted diff over the same files and an unpushed commit that re-makes two fixes this campaign landed independently. The right action is to leave that cluster to its active owner: report, don't absorb a second campaign into a finished one. `git status` in the shared checkout before diagnosing any red there — the fix may be sitting uncommitted.
