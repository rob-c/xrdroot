"""``TF1Convolution``: one function smeared by another, to make a ``TF1`` of.

``TF1Convolution("expo", "gaus", -1, 6)`` is ``∫ f1(u) f2(x - u) du`` over its range. As ROOT's,
it keeps copies of the two functions, holds the second's ``Constant`` at one and leaves it out
of its own parameters when the first has one too, and works the integral out one of two ways:
by the Fourier transforms of both sampled over the range, the answer being read off straight
lines between the samples, or by the session's default rule of integration at each point. They
are not the same function: the transform is periodic, so what leaves one end of the range comes
in at the other, which is why ROOT widens the range by a tenth at each end for it.
"""

from __future__ import annotations

import math
from typing import Any, ClassVar

import numpy as np

from ...cppstd.contraction import fmuladd
from ...graph import Graph
from .funcs import TF1
from .integrators import by_default_rule
from .messages import message
from .objects import TObject
from .refs import store
from .troot import gROOT

__all__ = ["TF1Convolution"]

#: How near both tolerances ask an integral done point by point to be.
PRECISION = 1e-9
#: What ROOT says of an infinite range for a transform.
IN_FFT_MODE = (
    "In FFT mode, range can not be infinite. Infinity has been replaced by range of first "
    "function plus a bufferzone to avoid spillover."
)


def _named(formula: str, name: str) -> Any:
    """The function ROOT knows by this name, or else a new one of it as a formula."""
    wanted = formula.replace(" ", "")
    return gROOT.GetFunction(wanted) or TF1(name, wanted)


def _parted(formula: str) -> list[Any]:
    """The two functions of one text, ``f1 * f2``; nothing for one that is not two."""
    parts = formula.split("*")[:2]
    return [_named(part, f"f_conv_{i + 1}") for i, part in enumerate(parts)] if parts[1:] else []


def _functions(args: tuple[Any, ...]) -> tuple[list[Any], int]:
    """The two functions of any constructor, and how many arguments they came as."""
    if args and isinstance(args[0], TF1):
        given, count = [f for f in args[:2] if isinstance(f, TF1)], 2
    elif args[1:] and not isinstance(args[1], (int, float)):
        given, count = [_named(str(text), "f_conv_1") for text in args[:2]], 2
    else:
        given, count = _parted(str(args[0])) if args else [], 1
    if len(given) < 2:
        raise ValueError("TF1Convolution needs two functions to convolve, such as 'expo * gaus'.")
    return given, count


class TF1Convolution(TObject):
    """``TF1Convolution(f1, f2[, xmin, xmax], useFFT)``, the functions given or named."""

    #: ``fgExtraRangeFraction``: how much a transform's range is widened by at each end.
    _extra: ClassVar[float] = 0.1

    def __init__(self, *args: Any, useFFT: bool = True) -> None:
        super().__init__()
        given, count = _functions(args)
        rest = args[count:]
        self._points = 10000
        self._curve: Graph | None = None
        self._fft = bool(rest[-1]) if len(rest) % 2 else bool(useFFT)
        self._adopt(given)
        functions = isinstance(args[0], TF1)
        if len(rest) > 1 or not functions:
            low, high = rest[:2] if len(rest) > 1 else (1.0, 0.0)
            # Two names are the one constructor that does not widen the range it is given.
            self._begin(float(low), float(high), widened=functions or count == 1)

    def _adopt(self, given: list[Any]) -> None:
        """Copies of the two, the range of the first, and which parameter is left out."""
        self._first, self._second = (function.Clone() for function in given)
        self._low = float(self._first.GetXmin())
        self._high = float(self._first.GetXmax())
        if self._fft:
            self.SetExtraRange(self._extra)
        shared = self._first.GetParNumber("Constant") != -1
        self._constant = self._second.GetParNumber("Constant") if shared else -1
        if self._constant != -1:
            self._second.FixParameter(self._constant, 1.0)

    def _begin(self, low: float, high: float, widened: bool) -> None:
        """The range a constructor was given, or without a proper one the whole line."""
        if low < high:
            self._low, self._high = low, high
            if self._fft and widened:
                self.SetExtraRange(self._extra)
            return
        message("Info", "TF1Convolution::TF1Convolution",
                "Using default range [-inf, inf] for TF1Convolution")  # fmt: skip
        self.SetRange(-math.inf, math.inf)

    # -- the range and the sampling -----------------------------------------------------------

    def SetRange(self, a: float, b: float) -> None:
        """What the integral is over; a transform cannot be over an infinite one."""
        if a >= b:
            message("Warning", "TF1Convolution::SetRange", "Invalid range: %f >= %f", a, b)
            return
        self._low, self._high = float(a), float(b)
        self._curve = None
        if self._fft and not (math.isfinite(a) and math.isfinite(b)):
            message("Warning", "TF1Convolution::TF1Convolution::SetRange()", IN_FFT_MODE)
            self._low = self._first.GetXmin() if a == -math.inf else self._low
            self._high = self._first.GetXmax() if b == math.inf else self._high
            self.SetExtraRange(self._extra)

    def GetRange(self, *refs: Any) -> tuple[float, float]:
        """``GetRange(a, b)``: into what is given - and handed back."""
        found = (self._low, self._high)
        for target, value in zip(refs, found, strict=False):
            store(target, value)
        return found

    def GetXmin(self) -> float:
        return self._low

    def GetXmax(self) -> float:
        return self._high

    def SetExtraRange(self, fraction: float) -> None:
        """The range widened at each end by a fraction of itself."""
        if fraction < 0:
            return
        wider = float(fraction) * (self._high - self._low)
        self._low, self._high = self._low - wider, self._high + wider
        self._curve = None

    @classmethod
    def SetDefaultExtraRange(cls, fraction: float) -> float:
        """The fraction from here on for every new one; the one before is handed back."""
        before, TF1Convolution._extra = cls._extra, float(fraction)
        return before

    def SetNofPointsFFT(self, n: int) -> None:
        """How many samples the transforms are of."""
        if n >= 0:
            self._points = int(n)
            self._curve = None

    # -- the parameters -----------------------------------------------------------------------

    def _own(self) -> list[tuple[Any, int]]:
        """Each parameter there is to set: the function, and the number it has there."""
        return [(f, i) for f in (self._first, self._second) for i in range(f.GetNpar())
                if f is self._first or i != self._constant]  # fmt: skip

    def GetNpar(self) -> int:
        return len(self._own())

    def GetParName(self, ipar: int) -> str:
        function, at = self._own()[int(ipar)]
        return str(function.GetParName(at))

    def SetParameters(self, *params: Any) -> None:
        """The first's parameters and then the second's, as an array or one by one."""
        values = params[0] if np.ndim(getattr(params[0], "value", params[0])) else params
        for (function, at), value in zip(self._own(), values, strict=False):
            if function.GetParameter(at) != value:
                function.SetParameter(at, float(value))
                self._curve = None

    def Update(self) -> None:
        self._first.Update()
        self._second.Update()

    # -- the values ---------------------------------------------------------------------------

    def _transformed(self) -> Graph:
        """``MakeFFTConv``: the samples transformed, multiplied and transformed back.

        The second function is sampled about the middle of the range, which turns the answer by
        half the samples; they are put back in order here.
        """
        n, width = self._points, self._high - self._low
        x = fmuladd(width / (n - 1), np.arange(n, dtype=np.float64), self._low)
        first = self._first._xrd.evaluate(x)
        second = self._second._xrd.evaluate(x - 0.5 * (self._low + self._high))
        # NumPy's inverse is divided by the count already; ROOT's two divisions are one here.
        back = np.fft.irfft(np.fft.rfft(first) * np.fft.rfft(second), n)
        return Graph.new("conv", x, np.roll(back, -(n // 2)) * width / n)

    def _integrated(self, x: float) -> float:
        """``EvalNumConv``: the integral itself, at one point."""
        first, second = self._first._xrd, self._second._xrd
        found = by_default_rule(
            lambda u: first.evaluate(u) * second.evaluate(x - u),
            [(self._low, self._high)],
            PRECISION,
        )
        return float(found[0])

    def Eval(self, x: Any) -> Any:
        """The convolution at ``x`` - at each point, for an array."""
        points = np.atleast_1d(np.asarray(x, dtype=np.float64))
        if self._fft:
            self._curve = self._curve or self._transformed()
            found = self._curve.eval(points, sorted_x=True)
        else:
            found = np.array([self._integrated(float(point)) for point in points])
        return found if np.ndim(x) else float(found[0])

    def __call__(self, x: Any, params: Any = None) -> Any:
        """``operator()(x, p)``: how a ``TF1`` made of this calls it."""
        if params is not None:
            self.SetParameters(params)
        return self.Eval(getattr(x, "value", x) if np.ndim(x) == 0 else x[0])
