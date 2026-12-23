---
title: "Smoke-import every merge resolution; nothing that raises belongs in a class body"
kind: "discovery"
summary: "Wave 3 (69→82 PASS) broke twice at integration: a conflict resolution re-binding an import name the file still used (0/136 in 17 s — smoke-import every resolution), and a lane's engine commit putting a raising call in a class body, which runs at import; refuse lazily instead."
tags: [campaign, merge, conflict-resolution, import-smoke-test, class-body, stand-in, pycxx, floor]
created: "2026-12-19T21:54:26.286Z"
updated: "2026-12-19T21:54:26.286Z"
---
Wave 3 (9 lanes, 4 returned summaries, 5 cut off) took the suite 69 → **82
PASS** with zero regressions, and its integration surfaced two breakage
classes the earlier waves had not — both caught by gates that run the *whole*
product rather than the lane's own reruns.

```text
wave 3's merge forest and the two gates that caught what lanes missed
fix/gtree ◄── x7 (4) ◄── x7w (9) ◄── x9 (3, conflicted)   pycxx gtree-wave2 (8 + 2)
              │                                              └─ engine suite: 1 FAILED
              └─ x9's conflict: import alias taken wholesale     → the stand-in static
                 → NameError at import → 0/136 in 17 s            sizeof bug (d191b25)
```

## A conflict resolution is a code change — smoke-test it

The `x9` merge conflict in `reflection.py` was an import block: HEAD's
`from ...wdeclared import ROOT_TYPEDEFS` against the branch's
`ROOT_TYPEDEFS as TYPEDEFS`. Taking the branch's side looked like taking
theirs — but the file's *unconflicted* line 114 still read
`dict(ROOT_TYPEDEFS)`, a name the aliased import no longer bound. Every one
of the 136 tests then died building its dictionary: **0/136 in 17 seconds**,
a whole-suite crash visible in the first log's import chain. The fast check
that would have caught it before the eight-minute rerun: import the merged
module in a bare interpreter (`python -c "import xrdroot.pyroot"`) — a
conflict resolution is not done until the module it re-bound still loads.

## A lane's engine commit can break the engine's own suite

The other breakage was a lane's *committed* engine change: `sizeof(T)` of a
class template's stand-in, taught to emit `sizeof_unresolved('T')`, appeared
as a static member's initialiser in the stand-in's class body — which runs
at class creation, so every typed GoogleTest module refused at import. The
lane's own tree-test reruns passed; the parent's engine-suite gate
(`pytest -q` over the engine) was what failed, on the one test that exercises
typed gtests. The fix (a descriptor holding the refusal to first read,
`unresolved_static`) is the pattern for anything emitted into a class body:
**a class body executes at import time, so nothing that can raise belongs
there** — refuse lazily, on the first read.

## The cadence, updated

Harvest → merge (smoke-import every conflict resolution) → run the *engine*
suite as well as the repo tests of merged files → full rerun → floor check →
next wave. Wave 4 (`gtree-wave4`, 7 lanes) runs it over the remaining 54.
