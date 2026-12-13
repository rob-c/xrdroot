"""The names of ROOT's that stand on a program or a library of somebody else's.

ROOT builds these only where it finds the other half: ``ROOT::R`` runs an R interpreter inside
the process, ``TMPIFile`` writes one file from the ranks ``mpirun`` starts, and
``TVirtualGeoConverter`` hands a geometry to VecGeom. Each says here what it would need, rather
than that the name is missing.
"""

from __future__ import annotations

from typing import Any, NoReturn

from ..errors import UnsupportedFeatureError
from .core import messages

__all__ = ["R", "TMPIFile", "TVirtualGeoConverter"]


class _RNamespace:
    """``ROOT::R``: ``TRInterface`` and what it exchanges with R, every one of them R's work."""

    def __getattr__(self, name: str) -> NoReturn:
        if name.startswith("__"):
            raise AttributeError(name)
        raise UnsupportedFeatureError(
            f"ROOT::R::{name} runs an R interpreter inside the program, and xrdroot embeds none: "
            f"neither R nor a binding to it is among what it needs. Run the R code with Rscript "
            f"on numbers saved to a file, or do the same step with SciPy or xrdroot's own fits"
        )


#: ``ROOT::R``, which a script reaches as ``ROOT.R``.
R = _RNamespace()


class TMPIFile:
    """``TMPIFile``: one file written by the ranks of an MPI program."""

    def __init__(self, *args: Any, **options: Any) -> None:
        raise UnsupportedFeatureError(
            "TMPIFile gathers what the ranks of an MPI program fill, and xrdroot has no MPI "
            "to start or to reach them with; let each process write a file of its own and join "
            "them with TFileMerger or 'xrdroot hadd'"
        )


class TVirtualGeoConverter:
    """``TVirtualGeoConverter``: the hand-over of a geometry's solids to VecGeom."""

    @staticmethod
    def Instance(geom: Any = None) -> None:
        """``Instance``: the converter a ROOT built with VecGeom has - and, as in one built
        without, nothing, with the reason said."""
        messages.Error(
            "TVirtualGeoConverter::Instance()",
            "VecGeom is not here to convert to: the geometry keeps its own solids",
        )
