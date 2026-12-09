"""Compatibility shim backed by standalone ``pyroofit.roostats.markov``."""

from __future__ import annotations

import importlib as _importlib
import sys as _sys

from pyroofit.roostats.markov import (
    DATASET,
    NLL,
    MarkovChain,
    MetropolisHastings,
    ProposalFunction,
    SequentialProposal,
    UniformProposal,
    randomize,
)

__all__ = [
    "DATASET",
    "MarkovChain",
    "MetropolisHastings",
    "NLL",
    "ProposalFunction",
    "SequentialProposal",
    "UniformProposal",
    "randomize",
]

_sys.modules[__name__] = _importlib.import_module("pyroofit.roostats.markov")
