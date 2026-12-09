"""Compatibility shim backed by standalone ``pyroofit.roostats.teststats``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.teststats import (
    ProfileLikelihoodTestStat,
    TestStatistic,
    fit_as_args,
    fit_nll,
)

__all__ = [
    "ProfileLikelihoodTestStat",
    "TestStatistic",
    "fit_as_args",
    "fit_nll",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.teststats")
