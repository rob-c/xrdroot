"""``BrentMinimizer1D``: ROOT's name and ROOT's methods over :mod:`pyquaf`'s minimiser.

MathCore's own one-dimensional minimiser: ``MinimStep`` grid-scans ``npx`` points
and narrows the range to the best one's neighbours, ``MinimBrent`` is golden
sections and parabolic steps inside that, and ``Minimize`` repeats the pair up
to eleven times until Brent converges. The algorithm is the engine's; the
capitalised methods are ROOT's, and the code that drives MathCore calls them.
"""

from __future__ import annotations

from collections.abc import Callable

from pyquaf.minimize1d import (  # noqa: F401 - every name the engine module has
    GOLDEN,
    BrentMinimizer,
    _Brent,
    minim_brent,
    minim_step,
)

__all__ = ["BrentMinimizer1D"]


class BrentMinimizer1D(BrentMinimizer):
    """``ROOT::Math::BrentMinimizer1D``: ROOT's spellings over the engine's minimiser.

        >>> m = BrentMinimizer1D()
        >>> m.SetFunction(lambda x: (x - 3) ** 2, 0.0, 10.0)         # doctest: +SKIP
        >>> m.Minimize(100), m.XMinimum()                            # doctest: +SKIP
    """

    def SetFunction(self, f: Callable[[float], float], xlow: float, xup: float) -> None:
        """``SetFunction``: what to minimise, and the range to look in."""
        self.set_function(f, xlow, xup)

    def SetNpx(self, npx: int) -> None:
        """``SetNpx``: how many points the opening grid has."""
        self.set_npx(npx)

    def Minimize(self, maxIter: int, absTol: float = 1e-8, relTol: float = 1e-10) -> bool:
        """``Minimize``: whether the minimum was found, repeated up to eleven times."""
        return self.minimize(maxIter, absTol, relTol)

    def XMinimum(self) -> float:
        """``XMinimum``: where the minimum is, after :meth:`Minimize`."""
        return self.x_minimum()

    def FValMinimum(self) -> float:
        """``FValMinimum``: the function's value there."""
        return self.f_value_minimum()

    def Status(self) -> int:
        """``Status``: 0 converged, -1 not started, -2 the range would not converge."""
        return self.status()
