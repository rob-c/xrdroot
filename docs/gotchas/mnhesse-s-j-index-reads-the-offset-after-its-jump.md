---
title: "MnHesse's j index reads the offset after its jump"
kind: "gotcha"
summary: "MnHesse's j is computed AFTER the running offset jumps; a helper that computes j from the passed-in offset visits the wrong triangle and breaks counted pins."
tags: [minuit2, pyminuit2, refactor, off-diagonal, hessian]
created: "2026-11-30T20:40:38.464Z"
updated: "2026-11-30T20:40:38.464Z"
---
`MnHesse`'s off-diagonal loop computes `j` AFTER the running `offset` may have jumped:
`i = (in + offset) / (n-1); if ((in+offset) % (n-1) == 0) offset += i; j = (in+offset)
% (n-1) + 1`. Extracting `i`, the offset update, and `j` into a "kept exactly" helper is
only faithful when `j` is computed from the UPDATED offset - computing it from the one
passed in silently visits a different triangle, the Hessian comes out wrong, and a
counted pin (`Error("x") == 2`) fails by a factor.

## What happens

The refactor looked like pure arithmetic motion - three lines, no branches, "kept
exactly" - but one line read a variable the middle line mutated. The whole suite's
behaviour changed (4 failures) while every unit of the helper was "obviously" the same.

## What to do

When lifting side-effecting index arithmetic into a helper, return the mutated state
and compute every later value from the returned one - or keep the original statement
order verbatim inside the helper. The read-back after such a splice is the counted pins,
not the eye.
