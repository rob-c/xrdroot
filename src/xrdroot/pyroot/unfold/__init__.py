"""ROOT's unfolding classes, over the engine of :mod:`xrdroot.unfold`.

``TUnfold``, ``TUnfoldSys`` and ``TUnfoldDensity`` (:mod:`.tunfold`, :mod:`.density`) unfold by
regularised least squares, ``TUnfoldIterativeEM`` (:mod:`.iterative`) by iteration and
``TSVDUnfold`` (:mod:`.svd`) by singular values; ``TUnfoldBinning`` and ``TUnfoldBinningXML``
(:mod:`.schemes`, :mod:`.xml`) describe bins in several variables. The engine works on arrays;
here are the histograms, with ROOT's names, titles and entry counts.
"""

from __future__ import annotations

from .density import TUnfoldDensity
from .iterative import TUnfoldIterativeEM
from .schemes import TUnfoldBinning
from .svd import TSVDUnfold
from .tunfold import TUnfold, TUnfoldSys
from .xml import TUnfoldBinningXML

__all__ = [
    "TUnfold", "TUnfoldSys", "TUnfoldDensity", "TUnfoldIterativeEM", "TUnfoldBinning",
    "TUnfoldBinningXML", "TSVDUnfold",
]  # fmt: skip
