---
title: "An inherited method ROOT does not have is uncovered code, and the fix is a test plus a decision row"
kind: "gotcha"
summary: "A base method inherited by classes ROOT never gives it to is uncovered code: cover it with a test quoting ROOT's compile error and queue the exposure decision, rather than deleting another session's API."
tags: [coverage, gate, inheritance, genvector, ci]
created: "2026-11-29T16:56:45.670Z"
updated: "2026-11-29T16:56:45.670Z"
---
A shared base implementation is inherited by classes ROOT never gives that method to, so the coverage gate names statements no test reaches — and the fix is a test that quotes ROOT's own compile error plus a queue row for the exposure, not a deletion of another session's API.

## What happened

`pyroot/core/genvector.py`'s `_Vector` carries `Perp2` and `Unit` for the **3-D** vectors, where ROOT has both. The 2-D family (`XYVector`, `Polar2DVector`, `DisplacementVector2D`, `PositionVector2D`) and the Lorentz family (`PxPyPzEVector`, `PxPyPzMVector`, `PtEtaPhiEVector`, `PtEtaPhiMVector`, `XYZTVector`, `XYZTVectorF`) inherit them **incidentally**: `XYVector` has its own `Unit`, so only some names diverge, which is why reading the class list by hand gets it wrong.

Measured on the 6.40 oracle:

```text
ROOT::Math::XYVector(3,4).Perp2()               -> no member named 'Perp2' in
                                                   'ROOT::Math::DisplacementVector2D<...>'
ROOT::Math::PxPyPzEVector(3,4,0,12).Unit()      -> no member named 'Unit' in
                                                   'ROOT::Math::LorentzVector<...>'
```

```text
class hierarchy                 ROOT has the method?   this kit reaches
---------------------------------------------------------------------------
_Vector.Perp2  -> 3-D only      yes                    3-D vectors
               -> 2-D family    no                     252-253 uncovered
_Vector.Unit   -> 3-D only      yes                    3-D vectors
               -> Lorentz fam.  no                     257-259 uncovered
```

## Why the deletion is not the round's to make

The two methods are one session's live code, the inheritance is what makes them reachable at all, and removing `_Vector.Unit` silently strips the name from eight classes. The rule that applies is the project's own: a fix whose first shape breaks existing API goes back with its specification recorded, so the row (`W0-294`) carries the *decision* — keep the incidental inheritance or give those families a full-sentence refusal naming ROOT's silence — and the tests pin the behaviour so the trunk's gate is green while the decision waits.

## The recipe that worked

1. Read the gate's own report for the file and lines; do not guess which statements are dead.
2. Ask the hierarchy which classes actually resolve to the base (`getattr(cls, name) is base.name`), because a class with its own override hides the divergence.
3. Measure on the oracle what ROOT does for the classes that inherit, and put that error in the test's docstring.
4. Assert the behaviour the inheritance gives, name the queue row in the docstring, and leave the decision to a human.

The same round's other miss was simpler: `GetMatrix2Array(dest=None)`'s "no destination" arm had never been called — one call with no argument, in the file's own idiom.
