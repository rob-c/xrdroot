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
from .frame import RDF, RDataFrame, RDisplay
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

__all__ = [
    "RDataFrame",
    "RDisplay",
    "RDF",
    "RVec",
    "RVecF",
    "RVecD",
    "RVecI",
    "RVecL",
    "RVecB",
    "RVecC",
    "RVecU",
    "RVecUL",
    "RVecLL",
    "RVecULL",
    "VecOps",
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
