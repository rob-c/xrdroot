"""``ROOT.RDataFrame``, ``ROOT.RDF``, ``ROOT.RVec`` and ``ROOT.VecOps``, for PyROOT scripts.

See :mod:`.frame` for the frame and its results, and :mod:`.rvec` for
``RVec`` and ``VecOps``. ``EnableImplicitMT`` and its kin are xrdroot's own,
which share an event loop across worker processes.
"""

from __future__ import annotations

from ... import stdio as _stdio
from ...rdf import (
    DisableImplicitMT,
    EnableImplicitMT,
    GetThreadPoolSize,
    IsImplicitMTEnabled,
    use_stdio,
)
from .experimental import RDatasetSpec, RMetaData, RSample
from .frame import RDF, RDataFrame, RDisplay, RInterface
from .printvalue import cling
from .rvec import (
    RVec,
    RVecB,
    RVecC,
    RVecD,
    RVecF,
    RVecI,
    RVecL,
    RVecLL,
    RVecU,
    RVecUL,
    RVecULL,
    VecOps,
)

# ``RDatasetSpec::REntryRange`` - the C++ type name a ``std::vector`` of ranges is made of -
# is resolved by walking ROOT's namespaces from the top, as every type name a translation
# spells is, so the class ROOT keeps in ``RDF.Experimental`` is named at the top too.
__all__ = [
    "RDatasetSpec",
    "RMetaData",
    "RSample",
    "RDataFrame",
    "RInterface",
    "RDisplay",
    "RDF",
    "RVec",
    "RVecB",
    "RVecC",
    "RVecD",
    "RVecF",
    "RVecI",
    "RVecLL",
    "RVecU",
    "RVecUL",
    "RVecULL",
    "RVecL",
    "RVecB",
    "RVecC",
    "RVecLL",
    "RVecU",
    "RVecUL",
    "RVecULL",
    "VecOps",
    "cling",
    "EnableImplicitMT",
    "DisableImplicitMT",
    "IsImplicitMTEnabled",
    "GetThreadPoolSize",
]


def _print_table(text: str) -> None:
    """A display follows cout's stream buffer, including a temporary redirection."""
    from ...cppstd.streams import cout

    if cout.redirected:
        cout.write(text)
    else:
        _stdio.printf(text)


use_stdio(_print_table)
