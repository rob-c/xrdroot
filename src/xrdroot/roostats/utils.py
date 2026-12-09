"""Compatibility shim backed by standalone ``pyroofit.roostats.utils``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.utils import (
    AsimovSignificance,
    FactorizePdf,
    MakeNuisancePdf,
    MakeUnconstrainedPdf,
    NumberCountingUtils,
    PValueToSignificance,
    RemoveConstantParameters,
    SetAllConstant,
    SetParameters,
    SignificanceToPValue,
    StripConstraints,
)

__all__ = [
    "AsimovSignificance",
    "FactorizePdf",
    "MakeNuisancePdf",
    "MakeUnconstrainedPdf",
    "NumberCountingUtils",
    "PValueToSignificance",
    "RemoveConstantParameters",
    "SetAllConstant",
    "SetParameters",
    "SignificanceToPValue",
    "StripConstraints",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.utils")
