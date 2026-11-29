---
title: "Core primitives now answer every member ROOT's headers declare"
kind: "instruction"
summary: "Core's 17 surveyed surfaces now answer all 277 members ROOT's headers declare (baseline `{}`); this records the Voigt, Struve, Vavilov, ChebyshevApprox and TSpline3 ports and the traps in each."
tags: [core, tmaths, vavilov, struve, voigt, chebyshev, tspline3, parity]
created: "2026-11-28T18:25:48.282Z"
updated: "2026-11-28T18:25:48.282Z"
---
`core`'s primitives now answer every member ROOT's own headers declare for the 17 surfaces `tools/core_survey.py` measures - 277 of 277, so `tools/core_baseline.json` is `{}` and the ratchet passes. The last batch of that work is `TMath`'s remaining special functions, `ROOT::Math::ChebyshevApprox` and `TSpline3`.

```mermaid
flowchart TB
  A["TMath.h: 161 names"] --> B["special.py<br/>Bessel, DiLog, BetaCf, RootsCubic, Hash"]
  A --> C["special_voigt.py<br/>Voigt by Humlicek W4 + Wells CPF12"]
  A --> D["special_struve.py<br/>StruveH0/H1, StruveL0/L1"]
  A --> E["special_vavilov.py<br/>LandauI, Vavilov, VavilovI"]
  A --> F["tmaths.py itself<br/>IsInside, ModeHalfSample"]
  G["Math/ChebyshevApprox.h"] --> H["pyroot/core/chebyshev.py"]
  I["TSpline3.h"] --> J["pyroot/core/splines.py"]
```

## What each port is

- ``Voigt``: ROOT's two Faddeeva approximations side by side - Humlicek's W4 rational forms (three regions, chosen by constants built from ``r``) and Wells' CPF12 twelve-pole form past them, with the y < 1e-6 collapse of W4's regions 1 and 2. Coefficient tables live in ``_W4_Z*``/``_W4_P*`` as Horner sums in ``y``, so the arithmetic stays in ROOT's order.
- ``StruveH0/H1``: CERNLIB M342's Chebyshev sums below ``x = 8`` and Bessel ``Y`` plus a series in ``1/x`` above it; ``StruveL0/L1``: M344's series below ``x = 20`` and their increasing asymptotic series above it, with ROOT's own term counts. ROOT's guards on those increasing series cannot fire before the count does, so the loops are written as ``while True`` with a combined exit - same iterations, no unreachable arc for coverage to chase.
- ``LandauI``/``Vavilov``/``VavilovI``: ``dislan`` and ``denlan``'s rational regions, then G115's four Vavilov fits. The fits are data, not code: ``_FITS["U"/"V"/"W"]`` says which coefficient of each table multiplies which monomial (the monomial is fixed by the coefficient's number), and ``_monomials`` builds ROOT's ``x``, ``y``, ``x2``, ``x3``, ``y2``, ``y3``, ``xy``, ``p2``, ``p3``, ``q2``, ``q3``, ``pq`` at the box's mapped position. Two traps worth knowing: ROOT maps from the box's **upper** edge (``x = 1 + (kappa - BKMXX)*2/(BKMXX - BKMNX)``), and ``VavilovI`` builds its cumulative from a 100-200 point trapezoid whose interpolation uses ``TMath::Min`` - so ``min`` must be ``a if a < b else b`` to keep NaN behaviour. ``TMath::Vavilov`` outside ``0.01 <= kappa <= 12`` reads uninitialised tables in ROOT; this project raises ``ValueError`` instead.
- ``IsInside``/``ModeHalfSample``: both live in ``TMath.h`` as templates. ``ModeHalfSample``'s insertion step is the subtle one: ROOT inserts each ``a[i]`` into a sorted vector with ``lower_bound`` and, when weighted and the insertion point is not the end, **adds the weight to the next larger value instead of inserting**. Answers depend on it (``[1,3,4,2]`` with weights ``[2,1,1,3]`` gives 3.2, not 2), so the port reproduces it.
- ``ChebyshevApprox``: GSL's ``gsl_cheb_series``. Coefficients come from the cosine transform (``c[0]`` kept unhalved, as GSL stores it), ``operator()`` is Clenshaw, ``EvalErr`` estimates the error as the **last coefficient of the sum** (``|c[n]|``, not a pair), and ``Deriv``/``Integral`` are GSL's coefficient recurrences (``d[j-1] = d[j+1] + 2j c[j]``, and ``span/(4j) * (c[j-1] - c[j+1])`` with ``c[0] = 2 * sum``).
- ``TSpline3``: ``TSpline3::BuildCoeff`` transcribed - the divided differences into ``c``/``d``, the two end equations chosen by ``b1``/``b2``/``e1``/``e2`` (0 = not-a-knot), Gauss elimination's forward pass over the interior knots, ROOT's three shapes of right-end row, back substitution, then each interval's cubic. ``goto L30`` matters: with a prescribed end slope ROOT skips *only* the two lines that finish the forward pass and still substitutes backwards - missing that makes ``e1`` and the two-knot case wrong. ``TSpline3`` has no ``Integral`` in ROOT 6.40; this project's sums the cubics exactly as an extra.

## How it was pinned

Every number in the tests came from the oracle, not from this project: a macro prints ``printf("%.17g", TMath::X(...))`` for the same arguments and the strings go into the table. Comparisons allow ``1e-13``/``1e-14`` relative because ROOT's own build contracts ``a - b*c`` into an FMA and rounds once where the Python expression rounds twice.

Coverage is the sum of per-test-file runs (``coverage run -p`` per file, then ``coverage combine``); ``special_vavilov.py``, ``special_struve.py``, ``special_voigt.py``, ``chebyshev.py``, ``splines.py`` and ``tmaths.py`` are each 100% statement and branch, which the new ``tests/test_special_more.py``, ``tests/test_pyroot_chebyshev_approx.py`` and ``tests/test_pyroot_spline3.py`` are enough to reach on their own.
