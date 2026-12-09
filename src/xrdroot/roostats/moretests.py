"""Compatibility shim backed by standalone ``pyroofit.roostats.moretests``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.moretests import (
    MaxLikelihoodEstimateTestStat,
    NumEventsTestStat,
    RatioOfProfiledLikelihoodsTestStat,
    SimpleLikelihoodRatioTestStat,
)

__all__ = [
    "MaxLikelihoodEstimateTestStat",
    "NumEventsTestStat",
    "RatioOfProfiledLikelihoodsTestStat",
    "SimpleLikelihoodRatioTestStat",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.moretests")
