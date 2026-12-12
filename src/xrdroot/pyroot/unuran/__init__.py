"""ROOT's interface to UNU.RAN, over the engine of :mod:`xrdroot.unuran`.

``TUnuran`` (:mod:`.generator`) makes the numbers of a distribution described by a string
(:mod:`.strings`), or by a ``TUnuranContDist``, ``TUnuranMultiContDist``, ``TUnuranDiscrDist``
or ``TUnuranEmpDist`` (:mod:`.distributions`), with a method chosen by its name
(:mod:`.methods`). ``TUnuranSampler`` (:mod:`.sampler`) is the same behind
``ROOT::Math::DistSampler``. The methods are UNU.RAN's by what they do and not by their code,
so the numbers are distributed as ROOT's are without being the same numbers.
"""

from __future__ import annotations

from .distributions import (
    TUnuranBaseDist,
    TUnuranContDist,
    TUnuranDiscrDist,
    TUnuranEmpDist,
    TUnuranMultiContDist,
)
from .generator import TUnuran
from .sampler import TFoamSampler, TUnuranSampler

__all__ = [
    "TFoamSampler", "TUnuran", "TUnuranBaseDist", "TUnuranContDist", "TUnuranDiscrDist",
    "TUnuranEmpDist", "TUnuranMultiContDist", "TUnuranSampler",
]  # fmt: skip
