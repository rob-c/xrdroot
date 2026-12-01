---
title: "A red component step hides the state of the full pytest suite"
kind: "gotcha"
summary: "A CI run whose failing step is a component gate never ran the full pytest step, so its short failure list hides every latent failure behind it — and some of those fixes may be sitting uncommitted in the shared checkout."
tags: [ci, component-gate, pytest, landing, concurrent-writer]
created: "2026-12-01T15:49:24.456Z"
updated: "2026-12-01T15:49:24.456Z"
---
A red CI run's failure count is not the suite's state when the failing step is a component gate: the matrix jobs run `component contract → fresh component imports → … component tests → pytest`, and the job stops at the first failing step. A run that reports "2 failed" from the *histogram component tests* step has not run the full pytest step at all — 84 latent failures sat behind it, invisible until the component gate went green.

I hit this landing the PyMinuit contour repairs: the commit that fixed the two red contour tests also unblocked the component step, and the next CI run exposed the whole latent set — `test_pyroot_session`'s gSystem tests failing because `ROOT.gSystem` was a bare function, the roostats cluster's `TypeError: list indices`, the cppyy and pycint session failures. Every one of them was already broken on the previous commit; the earlier run just never reached them.

```mermaid
flowchart LR
    A[component steps] -- "2 contour reds" --> X[job stops]
    X -. hides .-> P[full pytest: 84 latent failures]
    A -- contour fix --> B[component steps green] --> P
```

## How to read a red run

Check *which step* failed, not just the test list: `gh run view RUN --json jobs` and look for `X pytest` versus an earlier step. A failing component step means the full-suite result is unknown, and "no new failures" cannot be concluded from the failed log.

## The other half of the pattern

The latent set included tests whose implementation was still uncommitted in the shared checkout: the session round had landed `test_pyroot_session`'s gSystem tests (and roostats code paths that read the session) while `system.py`/`systemsession.py` — the code that makes `gSystem` an object — sat as working-tree edits. Committing those three files fixed 25 failures in one slice. When a red cluster points at names the loop is actively editing, diff the working tree before diagnosing the committed code: the fix may already exist, uncommitted.
