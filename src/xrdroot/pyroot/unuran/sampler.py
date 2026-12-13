"""``TUnuranSampler`` and ``TFoamSampler``: the two generators behind ``DistSampler``."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from ..core.distsampler import DistSampler, DistSamplerOptions
from ..core.messages import message
from ..core.randoms import gRandom
from ..core.refs import store
from ..foam import TFoam, TFoamIntegrand
from .distributions import TUnuranContDist, TUnuranDiscrDist, TUnuranMultiContDist
from .generator import TUnuran

__all__ = ["TFoamSampler", "TUnuranSampler"]

#: The methods for integers: a function of one variable is one of integers for these.
DISCRETE = ("dau", "dgt", "dari")


class _Sampler(DistSampler):
    """What both have: a generator of uniform numbers, and counts of bins by it."""

    def __init__(self) -> None:
        super().__init__()
        self._random: Any = gRandom

    def SetRandom(self, random: Any) -> None:
        self._random = random

    def GetRandom(self) -> Any:
        return self._random

    def SetSeed(self, seed: int) -> None:
        self._random.SetSeed(int(seed))

    def SampleBin(self, prob: float, value: Any, error: Any = None) -> bool:
        """``SampleBin(mean, value, error)``: a Poisson number, and the mean's square root."""
        store(value, float(self._random.Poisson(prob)))
        if error is not None:
            store(error, math.sqrt(prob))
        return True


class TUnuranSampler(_Sampler):
    """``TUnuranSampler``: the points of a function in its range, by a method of UNU.RAN's."""

    def __init__(self) -> None:
        super().__init__()
        self._unuran: TUnuran | None = None
        self._mode: list[float] | None = None
        self._area: float | None = None
        self._cdf: Any = None
        self._slope: Any = None
        self._log = False
        self._level = 0
        self._integers = False

    def SetCdf(self, cdf: Any) -> None:
        self._cdf = cdf

    def SetDPdf(self, dpdf: Any) -> None:
        self._slope = dpdf

    def SetMode(self, mode: Any) -> None:
        """``SetMode(mode)``: where the function is highest, a number or one a variable."""
        self._mode = [float(mode)] if np.ndim(mode) == 0 else [float(each) for each in mode]

    def SetArea(self, area: float) -> None:
        self._area = float(area)

    def SetUseLogPdf(self, on: bool = True) -> None:
        self._log = bool(on)

    def SetPrintLevel(self, level: int) -> None:
        self._level = int(level)

    def Init(self, algorithm: Any = "") -> bool:
        """``Init(method)``, or ``Init(options)`` of a ``DistSamplerOptions``; the default method
        where none is named."""
        self._unuran = None
        if isinstance(algorithm, DistSamplerOptions):
            algorithm = self._from(algorithm)
        if self._function is None:
            message("Error", "TUnuranSampler::Init", "Distribution function has not been set ! "
                    "Need to call SetFunction first.")  # fmt: skip
            return False
        options = DistSamplerOptions(self._dim)
        unuran = TUnuran(self._random, self._level)
        if not unuran.Init(
            self._distribution(str(algorithm)), str(algorithm) or options.Algorithm()
        ):
            return False
        self._unuran = unuran
        return True

    def _from(self, options: DistSamplerOptions) -> str:
        """The method string of some options, the algorithm's own settings after its name."""
        self._level = options.PrintLevel()
        extra = options.ExtraOptions()
        settings = {} if extra is None else extra.values
        text = "; ".join(
            [options.Algorithm(), *(f"{key}={value}" for key, value in settings.items())]
        )
        message("Info", "TUnuranSampler::Init",
                "Initialize UNU.RAN with Method option string: %s", text)  # fmt: skip
        return text

    def _distribution(self, algorithm: str) -> Any:
        """The function as one of UNU.RAN's distributions, with its range and its mode."""
        self._integers = self._dim == 1 and any(name in algorithm.lower() for name in DISCRETE)
        if self._dim > 1:
            return self._several()
        low, high = self._ranges.get(0, (0.0, 0.0))
        dist: Any
        if self._integers:
            dist = TUnuranDiscrDist(self._function)
        else:
            dist = TUnuranContDist(self._function, self._slope, self._log)
            if self._area is not None:
                dist.SetPdfArea(self._area)
        if self._cdf is not None:
            dist.SetCdf(self._cdf)
        if self._mode is not None:
            dist.SetMode(self._mode[0])
        dist.SetDomain(low, high)
        return dist

    def _several(self) -> TUnuranMultiContDist:
        dist = TUnuranMultiContDist(self._function, self._dim, self._log)
        if self._ranges:
            ends = [self._ranges.get(axis, (-math.inf, math.inf)) for axis in range(self._dim)]
            dist.SetDomain([low for low, _ in ends], [high for _, high in ends])
        if self._mode is not None:
            dist.SetMode(self._mode)
        return dist

    def _drawn(self) -> list[float] | None:
        if self._unuran is None:
            return None
        if self._dim == 1:
            return [self._unuran.Sample()]
        point = [0.0] * self._dim
        self._unuran.SampleMulti(point)
        return point


class _Stretched(TFoamIntegrand):
    """The function over the unit cube a foam fills, each side of it being a range."""

    def __init__(self, sampler: TFoamSampler) -> None:
        self._sampler = sampler

    def Density(self, ndim: int, x: Any) -> float:
        return self._sampler._density(self._sampler._placed(x))


class TFoamSampler(_Sampler):
    """``TFoamSampler``: the points of a function in its range, by a ``TFoam``."""

    def __init__(self) -> None:
        super().__init__()
        self._foam: TFoam | None = None

    def Init(self, algorithm: Any = "") -> bool:
        """``Init()``: a foam of the function, with the settings of a ``DistSamplerOptions`` if
        one is given. It needs a range for every variable."""
        self._foam = None
        if self._function is None:
            message("Error", "TFoamSampler::Init", "Distribution function has not been set ! "
                    "Need to call SetFunction first.")  # fmt: skip
            return False
        if any(axis not in self._ranges for axis in range(self._dim)):
            message("Error", "TFoamSampler::Init",
                    "Range has not been set ! Need to call SetRange first.")  # fmt: skip
            return False
        extra = algorithm.ExtraOptions() if isinstance(algorithm, DistSamplerOptions) else None
        foam = TFoam("FOAM")
        foam.SetkDim(self._dim)
        foam.SetChat(0)
        for name, value in ({} if extra is None else extra.values).items():
            getattr(foam, f"Set{name}")(int(value))
        foam.SetRho(_Stretched(self))
        foam.SetPseRan(self._random)
        foam.Initialize()
        self._foam = foam
        return True

    def _placed(self, x: Any) -> list[float]:
        """A point of the unit cube, in the ranges."""
        return [low + float(x[axis]) * (high - low)
                for axis, (low, high) in sorted(self._ranges.items())]  # fmt: skip

    def _drawn(self) -> list[float] | None:
        if self._foam is None:
            return None
        self._foam.MakeEvent()
        point = np.zeros(self._dim)
        self._foam.GetMCvect(point)
        return self._placed(point)
