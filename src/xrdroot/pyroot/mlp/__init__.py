"""``TMultiLayerPerceptron`` and its analyser, by ROOT's names.

ROOT's ``TMultiLayerPerceptron`` is a feed-forward network trained on a ``TTree``: the
layout string names the expressions that feed it and how many neurons each hidden layer
has, and ``Train`` learns from one sample while checking another. ``TMLPAnalyzer`` says
afterwards which inputs the network actually uses and how far its outputs are from the
truth. ``TNeuron`` and ``TSynapse`` are the units it is built from, which a macro may
reach for to look inside one.
"""

from __future__ import annotations

from .analyzer import TMLPAnalyzer
from .neurons import ENeuronType, TNeuron, TSynapse
from .perceptron import EDataSet, ELearningMethod, TMultiLayerPerceptron

__all__ = [
    "TMultiLayerPerceptron",
    "TMLPAnalyzer",
    "TNeuron",
    "TSynapse",
    "ENeuronType",
    "ELearningMethod",
    "EDataSet",
]
