---
title: "A packaged patch needs its neighbours rerun, not just its own tests"
kind: "gotcha"
summary: "A packaged patch is not a gated commit: apply it, run its own tests, then rerun its neighbours — wave 4's sort patch broke treeplayer_gh16804 via a walrus that also matched std::reverse, and only the next lane's rerun caught it."
tags: [campaign, patch, walrus, blast-radius, neighbouring-tests, bisect, perf-regression, lanes]
created: "2026-12-20T02:24:10.088Z"
updated: "2026-12-20T02:24:10.088Z"
---
A lane's published patch can carry a regression the lane never measured —
wave 4's "std::sort of a std::string" patch used a walrus whose pattern also
matched `std::reverse`, whose helper returns `None`, silently turning
`treeplayer_gh16804` from PASS 17/17 into FAIL 7/17, and an identifier-less
form that made `dataframe_incomplete_entries` a Python `SyntaxError`. The
publishing lane measured its own two tests go green; it never rerun the
*neighbours*. Lane z3 caught both in wave 5, re-measured a corrected patch
against its own test set plus every neighbouring test the broken one touched
(datasource_more 6/6, datasource_sqlite 10/10, gh16804 17/17, and
treeplayer_basic/ttreereader_friends/gh16805/friendinfo all unchanged), and
reverted the broken shape before handing the patch over packaged.

```text
the gate a packaged patch must pass (all three, in this order)
─────────────────────────────────────────────────────────────
git apply --check PATCH        shape: does it apply at all?
its own named tests           intent: does it fix what it says?
one neighbouring PASS per      blast radius: a walrus or regex in a
shared file                   shared helper reaches past its diff
                              (the sort patch broke gh16804 via
                               std::reverse — none of its own tests)
```

## The rule

A lane that hands the parent a patch rather than a commit has not run the
gate the way a committing lane has. The parent applies it, runs the patch's
evidence first, then reruns the tests adjacent to whatever the patch's
pattern could touch. The wave-5 landing did all three: `/tmp/z3/patches/`,
commits `aee1edbe` (xrdroot) and `12393fe` (pycxx, with the gh16804
correction named in its message).

## The bisect that fixed the slow regressions

The same wake-turn merged `fix/gtree-z1` — the perf lane's four commits from
bisecting wave 4's 21 commits with per-test timing — and run7 measured
`testBulkApi` and `ntuple_limits` back to PASS with timeouts down 7 → 4. A
lane that lands a *branch* rather than commits to the shared tree is the
cleanest shape for a bisect: its history names the suspects in order, and
the parent merges only after the rerun proves the floor whole.
