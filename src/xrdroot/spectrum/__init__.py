"""Miroslav Morhac's spectrum processing - ROOT's ``TSpectrum`` family - step for step.

The implementation is the pyspectrum project - Morhac's algorithms over NumPy arrays, which knows
nothing of ROOT; this module re-exports it name by name and then aliases itself to it, so a caller
here and a caller there share one module object and one set of globals.

Every module of this package is imported here first, so each wrapper registers its
alias before anything can ask for a submodule by name.
"""

from __future__ import annotations

from importlib import import_module as _import_module

from . import (
    background,
    background2,
    clipping,
    edges,
    extend,
    fit,
    fit2,
    fit2ders,
    fit2peaks,
    fit2result,
    fitengine,
    fitpeaks,
    gold,
    gold2,
    highres,
    lucy,
    markov,
    markov2,
    prepare2,
    search,
    search2,
    sums,
    transform,
    transform2,
    transform2general,
    transform2passes,
    transformfold,
    transformkernels,
    transformmixed,
    transformtypes,
    unfolding,
)

background = _import_module("pyspectrum.background")  # the engine's own object  # noqa: F811 - the engine's own binding
background2 = _import_module("pyspectrum.background2")  # the engine's own object  # noqa: F811 - the engine's own binding
clipping = _import_module("pyspectrum.clipping")  # the engine's own object  # noqa: F811 - the engine's own binding
edges = _import_module("pyspectrum.edges")  # the engine's own object  # noqa: F811 - the engine's own binding
extend = _import_module("pyspectrum.extend")  # the engine's own object  # noqa: F811 - the engine's own binding
fit = _import_module("pyspectrum.fit")  # the engine's own object  # noqa: F811 - the engine's own binding
fit2 = _import_module("pyspectrum.fit2")  # the engine's own object  # noqa: F811 - the engine's own binding
fit2ders = _import_module("pyspectrum.fit2ders")  # the engine's own object  # noqa: F811 - the engine's own binding
fit2peaks = _import_module("pyspectrum.fit2peaks")  # the engine's own object  # noqa: F811 - the engine's own binding
fit2result = _import_module("pyspectrum.fit2result")  # the engine's own object  # noqa: F811 - the engine's own binding
fitengine = _import_module("pyspectrum.fitengine")  # the engine's own object  # noqa: F811 - the engine's own binding
fitpeaks = _import_module("pyspectrum.fitpeaks")  # the engine's own object  # noqa: F811 - the engine's own binding
gold = _import_module("pyspectrum.gold")  # the engine's own object  # noqa: F811 - the engine's own binding
gold2 = _import_module("pyspectrum.gold2")  # the engine's own object  # noqa: F811 - the engine's own binding
highres = _import_module("pyspectrum.highres")  # the engine's own object  # noqa: F811 - the engine's own binding
lucy = _import_module("pyspectrum.lucy")  # the engine's own object  # noqa: F811 - the engine's own binding
markov = _import_module("pyspectrum.markov")  # the engine's own object  # noqa: F811 - the engine's own binding
markov2 = _import_module("pyspectrum.markov2")  # the engine's own object  # noqa: F811 - the engine's own binding
prepare2 = _import_module("pyspectrum.prepare2")  # the engine's own object  # noqa: F811 - the engine's own binding
search = _import_module("pyspectrum.search")  # the engine's own object  # noqa: F811 - the engine's own binding
search2 = _import_module("pyspectrum.search2")  # the engine's own object  # noqa: F811 - the engine's own binding
sums = _import_module("pyspectrum.sums")  # the engine's own object  # noqa: F811 - the engine's own binding
transform = _import_module("pyspectrum.transform")  # the engine's own object  # noqa: F811 - the engine's own binding
transform2 = _import_module("pyspectrum.transform2")  # the engine's own object  # noqa: F811 - the engine's own binding
transform2general = _import_module("pyspectrum.transform2general")  # the engine's own object  # noqa: F811 - the engine's own binding
transform2passes = _import_module("pyspectrum.transform2passes")  # the engine's own object  # noqa: F811 - the engine's own binding
transformfold = _import_module("pyspectrum.transformfold")  # the engine's own object  # noqa: F811 - the engine's own binding
transformkernels = _import_module("pyspectrum.transformkernels")  # the engine's own object  # noqa: F811 - the engine's own binding
transformmixed = _import_module("pyspectrum.transformmixed")  # the engine's own object  # noqa: F811 - the engine's own binding
transformtypes = _import_module("pyspectrum.transformtypes")  # the engine's own object  # noqa: F811 - the engine's own binding
unfolding = _import_module("pyspectrum.unfolding")  # the engine's own object  # noqa: F811 - the engine's own binding

__all__ = [
    "background",
    "background2",
    "clipping",
    "edges",
    "extend",
    "fit",
    "fit2",
    "fit2ders",
    "fit2peaks",
    "fit2result",
    "fitengine",
    "fitpeaks",
    "gold",
    "gold2",
    "highres",
    "lucy",
    "markov",
    "markov2",
    "prepare2",
    "search",
    "search2",
    "sums",
    "transform",
    "transform2",
    "transform2general",
    "transform2passes",
    "transformfold",
    "transformkernels",
    "transformmixed",
    "transformtypes",
    "unfolding",
]
