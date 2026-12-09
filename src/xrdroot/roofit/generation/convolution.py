"""Compatibility shim backed by standalone ``pyroofit.generation.convolution``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.generation.convolution import (
    AcceptReject,
    ConvolutionContext,
    DecayContext,
    context_for_convolution,
    widened,
)

__all__ = [
    "AcceptReject",
    "ConvolutionContext",
    "DecayContext",
    "context_for_convolution",
    "widened",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.generation.convolution")
