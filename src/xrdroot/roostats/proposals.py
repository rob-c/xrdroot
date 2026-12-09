"""Compatibility shim backed by standalone ``pyroofit.roostats.proposals``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.proposals import (
    PdfProposal,
    ProposalHelper,
    _equal,
)

__all__ = [
    "PdfProposal",
    "ProposalHelper",
    "_equal",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.proposals")
