---
title: "A converged fixed-point iteration still hangs unless its stop can fire at one ulp"
kind: "gotcha"
summary: "lambert_W0's Halley iteration bounced for ever between the two floats around W(10); the stop must fire at the ulp scale and return the nearer neighbour"
tags: [pymaths, lambert-w, halley, iteration, convergence, ulp]
created: "2026-12-02T12:26:06.992Z"
updated: "2026-12-02T12:26:06.992Z"
---
`lambert_W0` hung: its Halley iteration converged to the last bit of the
answer in three or four rounds and then bounced for ever between the two
neighbouring floats the answer lives between — each round re-rounded one to
the other, and the stop (`abs(step) < 1e-17 * max(1.0, abs(guess))`) sat below
1 ulp of any answer bigger than about 4.5, so no step could ever pass it.
`W(10)` never returned; no xrdroot test called it, so nothing noticed until a
standalone engine test did.

```text
guess:      …992  →  …994  →  …992  →  …994      (W(10)'s two floats)
step:       1.1e-16    -2.3e-16    1.1e-16  …    never < 1e-17 * 1.74
            └─ noise floor: each step is one ulp; the loop never stops
```

## What happens

A fixed-point-style iteration on doubles reaches a noise floor where each
step is one ulp and the guess flips between two neighbouring floats. A stop
written as an absolute epsilon below one ulp — `1e-17` against an answer whose
ulp is `2.2e-16` — can never fire, and the loop runs for ever. `pytest` only
showed six dots and a hang, with no failure to point anywhere.

## What to do

Two changes, in `pymaths/src/pymaths/special.py`:

- Track the previous step's size; when a step fails to shrink *and* is within
  a few ulp of the guess (`abs(step) <= 4.0 * math.ulp(guess)`), the iteration
  is at the floor — stop there.
- Return the *nearer* neighbour: whichever of the two floats the guess
  oscillates between has `w * e**w` nearer `x`. That is also the float ROOT
  prints — `lambert_W0(10) = 1.7455280027406994` per ROOT 6.40.04's
  MathMore — and `W(1)`, `W(0)`, `W(-0.2)`, the values the host tests pin,
  come back unchanged.

The general rule: an iterating stop must be *reachable* at the rounding
floor — compare against `math.ulp(guess)`, not an absolute epsilon — and when
two floats both satisfy the iteration, the smaller residual against the
defining equation picks the one a last-bit C library (and ROOT quoting it)
lands on.
