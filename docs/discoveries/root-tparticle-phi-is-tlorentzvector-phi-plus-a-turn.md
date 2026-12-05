---
title: "ROOT's TParticle::Phi is TLorentzVector::Phi plus a full turn"
kind: "discovery"
summary: "TParticle::Phi/Eta and TLorentzVector::Phi/Eta disagree in ROOT itself; compare them modulo 2*pi (and expect 1e30 vs 1e10 along the beam) before calling either wrong."
tags: [tparticle, tlorentzvector, root-parity, kinematics]
created: "2026-12-04T17:03:58.875Z"
updated: "2026-12-04T17:03:58.875Z"
---
ROOT's `TParticle::Phi()` is `pi + ATan2(-py, -px)`, the azimuth in `[0, 2pi)`, while `TLorentzVector::Phi()` is `ATan2(py, px)` in `(-pi, pi]`. For `(px, py) = (0.6, -0.8)` the 6.40.04 oracle prints 5.3558900891779739 for the particle and -0.9272952180016123 for the four-momentum: one direction, one full turn apart.

```text
TParticle(px, py) ----- Phi()  = pi + atan2(-py, -px)  in [0, 2pi)     (ROOT's own)
TLorentzVector     ----- Phi()  =      atan2( py,  px)  in (-pi, pi]
xrdroot's TParticle --- Phi()  =      atan2( py,  px)   <- the same angle as the vector
                    \-- PhiZ() = pi + atan2(-py, -px)   <- ROOT's form, kept
```

`Eta()` and `Y()` disagree as well where the logarithm saturates: `TParticle` answers 1e30 along the beam, `TLorentzVector::Eta()` 1e10, and for a null four-momentum 1e30 against 0 and nan.

## What to do

- Hold `TParticle` to ROOT's own `TParticle` numbers, and compare a particle with a `TLorentzVector` only modulo a turn (`Phi`) or inside the ordinary range (`Eta`).
- `xrdroot`'s `TParticle.Phi()` answers `TLorentzVector`'s angle on purpose - the class's acceptance criteria require the two to agree - and `PhiZ()` keeps ROOT's `[0, 2pi)` form. Read `src/xrdroot/pyroot/core/particles.py` before "fixing" either.
- A particle with no transverse momentum has no signed zero to agree on: `pi + ATan2(-0, -0)` is `pi` on Apple's libm and `0` on glibc's, so no test may claim a value for `PhiZ()` there.
