"""``ROOT::Math::DistSampler`` and its options: points of a function, by whichever generator.

``Factory::CreateDistSampler`` hands back one of the two kinds ROOT's plug-ins have, UNU.RAN's
or FOAM's (:mod:`..unuran.sampler`), which are imported when one is asked for.
"""

from __future__ import annotations

import sys
from typing import Any, ClassVar

import numpy as np

from ...errors import UnsupportedFeatureError
from .fitdata import BinData
from .messages import message
from .refs import store_many

__all__ = ["DistSampler", "DistSamplerOptions", "UnBinData", "create_sampler"]


class UnBinData:
    """``ROOT::Fit::UnBinData``: points and nothing counted of them - those ``Add`` gives it."""

    def __init__(self, maxpoints: int = 0, dim: int = 1) -> None:
        self._points: list[list[float]] = []
        self._dim = int(dim)

    def Add(self, x: Any) -> None:
        """``Add(x)``: a number, or a point of as many coordinates as ``NDim``."""
        row = [x] if np.ndim(x) == 0 else [x[i] for i in range(self._dim)]
        self._points.append([float(each) for each in row])

    def _sized(self, dim: int) -> None:
        """Made for points of so many coordinates, if it has none of any other yet."""
        if not self._points:
            self._dim = dim

    def Size(self) -> int:
        return len(self._points)

    NPoints = Size

    def NDim(self) -> int:
        return self._dim

    def Coords(self, index: int) -> Any:
        """``Coords(i)``: the ``i``-th point's coordinates."""
        return np.array(self._points[int(index)], dtype=np.float64)


class _Extra:
    """``ROOT::Math::IOptions`` of one sampler: settings of its own, by name."""

    def __init__(self) -> None:
        self.values: dict[str, Any] = {}

    def SetValue(self, name: Any, value: Any) -> None:
        self.values[str(name)] = value

    def Print(self) -> None:
        for name, value in self.values.items():
            _line(name, value)


def _line(name: str, value: Any) -> None:
    sys.stdout.write(
        f"{name:>25} : {value if isinstance(value, str) else format(value, 'g'):>15}\n"
    )


class DistSamplerOptions:
    """``ROOT::Math::DistSamplerOptions``: the kind of sampler, its algorithm and settings;
    and, shared by all, the ones a sampler has where none are given."""

    _sampler: ClassVar[str] = "Unuran"
    _algorithms: ClassVar[list[str]] = ["auto", "vnrou"]
    _level: ClassVar[int] = 0
    _extra: ClassVar[dict[str, _Extra]] = {}

    def __init__(self, dim: int = 0) -> None:
        self._type, self._print = type(self)._sampler, type(self)._level
        self._algorithm = "" if not dim else self._algorithms[int(dim) > 1]
        self._own = self._extra.get(self._type)

    @classmethod
    def SetDefaultSampler(cls, kind: Any) -> None:
        DistSamplerOptions._sampler = str(kind)

    @classmethod
    def SetDefaultAlgorithm1D(cls, algorithm: Any) -> None:
        cls._algorithms[0] = str(algorithm)

    @classmethod
    def SetDefaultAlgorithmND(cls, algorithm: Any) -> None:
        cls._algorithms[1] = str(algorithm)

    @classmethod
    def SetDefaultPrintLevel(cls, level: int) -> None:
        DistSamplerOptions._level = int(level)

    @classmethod
    def DefaultSampler(cls) -> str:
        return cls._sampler

    @classmethod
    def DefaultAlgorithm1D(cls) -> str:
        return cls._algorithms[0]

    @classmethod
    def DefaultAlgorithmND(cls) -> str:
        return cls._algorithms[1]

    @classmethod
    def DefaultPrintLevel(cls) -> int:
        return cls._level

    @classmethod
    def Default(cls, name: Any) -> _Extra:
        """``Default(kind)``: the settings every sampler of a kind begins with, to be added to."""
        return cls._extra.setdefault(str(name), _Extra())

    @classmethod
    def FindDefault(cls, name: Any) -> _Extra | None:
        """``FindDefault(kind)``: those settings, or nothing if there are none."""
        return cls._extra.get(str(name))

    def PrintLevel(self) -> int:
        return self._print

    def Sampler(self) -> str:
        return self._type

    def Algorithm(self) -> str:
        return self._algorithm

    def ExtraOptions(self) -> _Extra | None:
        return self._own

    def SetPrintLevel(self, level: int) -> None:
        self._print = int(level)

    def SetSampler(self, kind: Any) -> None:
        self._type = str(kind)

    def SetAlgorithm(self, algorithm: Any) -> None:
        self._algorithm = str(algorithm)

    def SetExtraOptions(self, options: Any) -> None:
        self._own = _copied(options)

    def SetAlgoOption(self, name: Any, value: Any) -> None:
        """``SetAlgoOption(name, value)``: a setting of the algorithm's, of these options only."""
        self._own = _copied(self._own)
        self._own.SetValue(name, value)

    def Print(self) -> None:
        """``Print()``: the three settings, and the sampler's own."""
        _line("DistSampler Type", self._type)
        _line("DistSampler Algorithm", self._algorithm)
        _line("Print Level", self._print)
        if self._own is not None:
            print(f"{self._type} specific options :")
            self._own.Print()


def _copied(options: _Extra | None) -> _Extra:
    made = _Extra()
    made.values.update({} if options is None else options.values)
    return made


class DistSampler:
    """``ROOT::Math::DistSampler``: ``SetFunction``, ``SetRange``, ``Init``, then ``Sample`` a
    point at a time or ``Generate`` many."""

    def __init__(self) -> None:
        self._function: Any = None
        self._dim, self._ranges = 0, {}  # type: int, dict[int, tuple[float, float]]
        self._last: list[float] = []

    # -- what a kind of sampler is ----------------------------------------------------------

    def Init(self, algorithm: Any = "") -> bool:
        """``Init(algorithm)``, or ``Init(options)``: set the generator up."""
        raise UnsupportedFeatureError(
            "ROOT::Math::DistSampler is only what ROOT's samplers have in common; make one with "
            "ROOT::Math::Factory::CreateDistSampler."
        )

    def GetRandom(self) -> Any:
        """``GetRandom()``: the generator of uniform numbers, none before there is one."""
        return None

    def _drawn(self) -> list[float] | None:
        """The next point, or none where the sampler is not set up."""
        return None

    # -- the function -----------------------------------------------------------------------

    def SetFunction(self, function: Any, dim: int = 0) -> None:
        """``SetFunction(f, dim)``: the density, not normalised, and how many variables it has."""
        if not dim:
            sized = getattr(function, "NDim", None) or getattr(function, "GetNdim", None)
            dim = int(sized()) if sized is not None else 1
        self._function, self._dim, self._last = function, int(dim), [0.0] * int(dim)

    def NDim(self) -> int:
        return self._dim

    def HasParentPdf(self) -> bool:
        return self._function is not None

    def ParentPdf(self) -> Any:
        return self._function

    def SetRange(self, *given: Any) -> None:
        """``SetRange(xmin, xmax, i)`` for one variable, or of two arrays for all of them."""
        if np.ndim(given[0]) == 0 and not hasattr(given[0], "__getitem__"):
            low, high, axis = (*given, 0)[:3]
            self._ranges[int(axis)] = float(low), float(high)
            return
        for axis in range(self._dim):
            self._ranges[axis] = float(given[0][axis]), float(given[1][axis])

    # -- points -----------------------------------------------------------------------------

    def Sample(self, x: Any = None) -> Any:
        """``Sample(x)``: a point into ``x``, and whether there is one; ``Sample()``: the point."""
        point = self._drawn()
        if point is not None:
            self._last = point
        if x is None:
            return None if point is None else np.array(point, dtype=np.float64)
        if point is not None:
            store_many(x, point)
        return point is not None

    def Sample1D(self) -> float:
        """``Sample1D()``: the first variable of a point."""
        self.Sample()
        return self._last[0]

    def SampleBin(self, prob: float, value: Any, error: Any = None) -> bool:
        """``SampleBin(mean, value, error)``: what a bin counts where ``mean`` is expected, and
        no for a sampler that has no way to count, as ``DistSampler``'s own answer is."""
        return False

    def Generate(self, nevt: int, *into: Any) -> bool:
        """``Generate(n, array, a point a row)``, ``Generate(n, UnBinData)``, or the bins of a
        ``BinData``: ``Generate(n, bins, data, extended, expected errors)``.

        ROOT asks whether there is a generator by drawing a point, which is lost: the points
        here are those after it, as they are there.
        """
        if self._drawn() is None:
            message("Error", "DistSampler::Generate", "sampler has not been initialized correctly")
            return False
        if isinstance(into[0], UnBinData):
            into[0]._sized(self._dim)
            return self._each(int(nevt), lambda _, point: into[0].Add(point))
        if not any(isinstance(each, BinData) for each in into):
            return self._filled(int(nevt), *into)
        if not isinstance(into[1], BinData):  # (n, bins, low, high, data, ...), of one variable
            self.SetRange(into[1], into[2])
            into = ([into[0]], *into[3:])
        return self._binned(int(nevt), *into)

    def _each(self, count: int, use: Any) -> bool:
        for index in range(count):
            use(index, self._drawn())
        return True

    def _filled(self, count: int, array: Any, by_row: bool = False) -> bool:
        """The points one after another, or every point's first variable and then the next."""

        def put(index: int, point: list[float]) -> None:
            for axis, each in enumerate(point):
                array[self._dim * index + axis if by_row else count * axis + index] = each

        return self._each(count, put)

    def _binned(
        self, count: int, bins: Any, data: BinData, extend: bool = True, expErr: bool = True
    ) -> bool:
        """What each bin counts, its mean being the function at its centre times its size. The
        last variable's bins go fastest; in two or more ROOT 6.40's loop leaves some out and has
        others beyond the range, which is not done here."""
        if not extend:
            message("Warning", "ROOT::Math::DistSampler::Generate",
                    "generation with fixed events not yet impelmented")  # fmt: skip
            return False
        data.__init__(0, self._dim)  # type: ignore[misc]
        sides = [(*self._ranges[axis], int(bins[axis])) for axis in range(self._dim)]
        widths = [(high - low) / number for low, high, number in sides]
        made = True
        for at in np.ndindex(*(number for *_, number in sides)):
            x = [low + (i + 0.5) * width
                 for (low, *_), i, width in zip(sides, at, widths, strict=True)]  # fmt: skip
            mean = count * float(np.prod(widths)) * self._density(x)
            value, error = np.zeros(1), np.zeros(1)
            made = self.SampleBin(mean, value, error) and made
            data.Add(x, value[0], error[0] if expErr else float(np.sqrt(value[0])))
        return made

    def _density(self, x: list[float]) -> float:
        """The function at a point, whichever way ROOT's classes are called there."""
        point = np.array(x, dtype=np.float64)
        if hasattr(self._function, "EvalPar"):
            return float(self._function.EvalPar(point))
        return float(self._function(point if self._dim > 1 else x[0]))


def create_sampler(kind: Any = "") -> DistSampler | None:
    """``Factory::CreateDistSampler``: UNU.RAN's or FOAM's, and nothing for a name of neither."""
    from ..unuran.sampler import TFoamSampler, TUnuranSampler

    kinds: dict[str, type[DistSampler]] = {"Unuran": TUnuranSampler, "Foam": TFoamSampler}
    name = str(kind) or DistSamplerOptions.DefaultSampler()
    if name in kinds:
        return kinds[name]()
    message("Error", "ROOT::Math::Factory::CreateDistSampler",
            "Error finding DistSampler plug-in; typeName = %s", name)  # fmt: skip
    return None
