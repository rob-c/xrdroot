"""The numerical routines ROOT's statistics tools lean on, over :mod:`pyquaf`.

``ROOT::Math::Integrator`` is GSL's QAGS by default - adaptive Gauss-Kronrod with
Wynn's epsilon extrapolation (:mod:`.qags`); ``ROOT::Math::RootFinder`` is
GSL's Brent solver (:mod:`.roots`); ``BrentMinimizer1D`` is MathCore's own
(:mod:`.minimize1d`). RooStats' Bayesian intervals are integrals and roots of
these, so the digits they print are these routines' digits.

The routines are :mod:`pyquaf`'s, ported from GSL's C a statement at a time.
What is here is ROOT's face on them: the class and method names MathCore
uses, and the lines ROOT writes to the error stream when a root finder comes
back empty.
"""

from __future__ import annotations

from . import kronrod, minimize1d, qags, qelg, rootfinder, roots, workspace

__all__ = ["kronrod", "minimize1d", "qags", "qelg", "rootfinder", "roots", "workspace"]
