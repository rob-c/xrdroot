"""ROOT's core classes by ROOT's names: objects, files, histograms, graphs, functions, maths.

Each submodule is one family - :mod:`.objects` for ``TObject`` and the
``TAtt`` mixins, :mod:`.files` for ``TFile``, :mod:`.hists` for ``TH1`` and
its kin, :mod:`.funcs` for ``TF1`` - and this gathers their names into one
namespace, as ROOT has them in one. ``TMath`` is the :mod:`.tmaths` module and
``Math`` the :mod:`.maths` module, since both are namespaces in ROOT too.

:func:`draw_hook` and :func:`set_draw_hook` are how the graphics part of the
kit takes over ``Draw``; see :mod:`.hooks`.
"""

from __future__ import annotations

import importlib
from typing import Any

from .hooks import DRAWN, draw_hook, set_draw_hook
from .hooks import _remember as _remember  # the default hook, which the graphics restore

#: The families, in the order their names are gathered: a later one's wins.
FAMILIES = (
    "colors",
    "cformat",
    "messages",
    "minuit",
    "fumili",
    "fitters_extra",
    "objects",
    "reflection",
    "classedit",
    "collectionproxy",
    "datatypes",
    "tiofeatures",
    "buffers",
    "jsonbuffer",
    "collections",
    "rangecast",
    "strings",
    "kahan",
    "principal",
    "regexp",
    "urls",
    "complexes",
    "timing",
    "system",
    "tpython",
    "metautils",
    "net",
    "environ",
    "uuids",
    "directories",
    "troot",
    "randoms",
    "mulmod",
    "vectors",
    "jsonbuffer",
    "axes",
    "hists",
    "histrange",
    "tkdtree",
    "candles",
    "profiles",
    "stacks",
    "funcs",
    "fits",
    "fitters",
    "fractionfit",
    "graphs",
    "graphs2d",
    "graphsmooth",
    "splines",
    "tkde",
    "normsum",
    "scatters",
    "efficiencies",
    "files",
    "compressions",
    "references",
    "bits",
    "merging",
    "parallel",
    "rootns",
    "typedefs",
)


def _gather(namespace: dict[str, Any]) -> list[str]:
    """Each family's ``__all__``, put in ``namespace``, and the names gathered."""
    names: list[str] = []
    for family in FAMILIES:
        found = importlib.import_module(f"{__name__}.{family}")
        for name in found.__all__:
            namespace[name] = getattr(found, name)
            names.append(name)
    return names


from . import maths as Math  # noqa: E402

#: ``ROOT.Maths``: the same namespace under the spelling this project writes. ROOT itself only
#: declares ``ROOT::Math``, so this is an addition for our own code and for callers who use it.
Maths = Math
from . import fitresult as _fitresult  # noqa: E402
from . import tmaths as TMath  # noqa: E402
from .fitters_extra import (  # noqa: E402, F401 - ROOT's extra fitters, gathered into __all__
    TBinomialEfficiencyFitter,
    TFitEditor,
    TFitPanel,
    TFractionFitFCN,
    TMultiDimFit,
)
from .fumili import TFumili, TFumiliMinimizer  # noqa: E402, F401 - gathered into __all__
from .mathstools import Fit  # noqa: E402

#: ROOT declares one FitResult and one MinimizerOptions; a macro reaches them as
#: ROOT::Fit::FitResult and ROOT::Math::MinimizerOptions, and a Python script spells
#: whichever namespace it read, so both answer. The names exist on the namespaces
#: only through this wiring, which no declaration anywhere announces.
Fit.FitResult = _fitresult.FitResult  # type: ignore[attr-defined]
Fit.MinimizerOptions = Math.MinimizerOptions  # type: ignore[attr-defined]
Math.Minuit2Minimizer = _fitresult.Minuit2Minimizer  # type: ignore[attr-defined]
for _constant in ("kMigrad", "kSimplex", "kCombined", "kScan", "kFumili",
                   "kMigradBFGS", "kFumili2"):
    setattr(Math, _constant, getattr(_fitresult, _constant))

__all__ = [*_gather(globals()), "TMath", "Math", "Maths", "Fit", "draw_hook",
           "set_draw_hook", "DRAWN"]  # fmt: skip

from . import mathsformula as _mathformula  # noqa: E402, F401 - ROOT::Math in formulas
from . import treelinks  # noqa: E402

treelinks.connect()
