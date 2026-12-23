---
title: "Wave RN2's harvest: the char spelling seam and two campaign rules"
kind: "discovery"
summary: "Char stays char in ROOT's files while other spellings normalise — the seam behind RN2's two ratchet catches; plus the detached-HEAD probe hazard and the no-report lane harvested from its dirty worktree."
tags: [rntuple, wave-loop, oracle, type-names, char, importer, pyrootfile, detached-head]
created: "2026-12-22T04:20:25.585Z"
updated: "2026-12-22T04:20:25.585Z"
---
Wave RN2's harvest surfaced a naming seam that had silently re-spelled written files, plus two process findings the campaign needs.

```mermaid
flowchart TB
    M[model declares char] -->|r2 133b6e6 keeps declared name| MC[model says char]
    W[engine CXX table excludes char] -->|spells by dtype| WF[file says std::int8_t]
    MC -->|reconciliation refuses| X[rfield_variant + ntuple_importer lost]
    O[oracle 6.40.04: writes char as char] -->|fix| E1[pyrootfile c1dab1f: keep given spelling]
    O -->|fix| E2[xrdroot 77e3972: importer names a Char_t leaf char]
    E1 --> R[both restored, types +1]
    E2 --> R
```

## The spelling seam: a leaf keeps the spelling it was declared with

ROOT's field factory normalises most number spellings — `short` becomes `std::int16_t` in the written file — but **`char` stays `char`**, because `char` and `std::int8_t` are genuinely different C++ types. Verified against the 6.40.04 oracle twice:

- A model with `char` and `std::int8_t` fields writes `c -> char`, `i8 -> std::int8_t`.
- ROOT's own importer names an imported `Char_t` leaf `char` and every other number by its `<cstdint>` spelling (a tree's only 8-bit *signed* leaf is `Char_t`; there is no `std::int8_t` leaf in a tree).

The pyrootfile engine's reverse `CXX` table deliberately excluded `char` (NumPy cannot distinguish char/int8_t), so every leaf was written as `std::int8_t`; r2's model-side "keep the declared name" (133b6e6) then made model and file disagree, and RN1's reconciliation refused where ROOT's own reader agrees with its own importer — that cost `rfield_variant` and `ntuple_importer` from the floor, both caught by the ratchet. The repair, both oracle-verified: the engine writes the given spelling wherever it is one of the dtype's own (pyrootfile `c1dab1f`), and xrdroot's importer names a tree's 8-bit signed leaf `char` and everything else the cstdint spelling (xrdroot `77e3972`). The oracle probe is cheap and decisive: write a file with the oracle, read the type names back with xrdroot's reader, compare.

## The branch ref left behind

The RN1 harvest hopped commits with `git checkout <sha>` for its A/B probes and never reattached — every later commit, including a whole wave's eleven lane commits, landed on a **detached HEAD** while the `fix/gtree` ref sat at the pre-wave tip. The chain was intact (linear), so the repair was `git branch -f fix/gtree <tip> && git checkout fix/gtree`, but it was caught only because a lane report happened to mention the ref. Rule: after any commit-hopping probe in the shared worktree, `git branch --show-current` must say the branch before a measurement is trusted; a probe that ends on a sha has silently re-based every later measurement on a state no branch points at.

## A lane without a report is still harvestable

Lane r4 (the merger) was cut off before writing its report, leaving only a dirty `importer.py` (+483/−90) and a patch. The dirty rework was the loop's "timed-out lane is not a failed lane" case: an A/B (265/330 without, 312/330 with) proved it worth +47 cases, one unit regression it introduced (a bare page sink refused for holding no writer) was repaired at harvest, and the whole landed as `a34deb0`. Harvest the worktree, not the summary.
