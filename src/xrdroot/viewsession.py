"""What a tree viewer session did, backed by standalone ``pydatabrowse.session``."""

from __future__ import annotations

from pydatabrowse import errors as _pb_errors
from pydatabrowse import hooks as _pb_hooks
from pydatabrowse.session import (
    STEPS,
    MarkedRegion,
    MarkedShape,
    NamedCut,
    PeakStep,
    PlotStep,
    Region,
    SaveStep,
    Session,
    SidebandStep,
    SplineStep,
    Step,
    SubtractStep,
    SurfaceStep,
    join,
    local_file,
    refuse_to_write_over,
    same_file,
)

from .errors import ROOTError, UnsupportedFeatureError
from .transport import parse as _parse

_pb_errors.use_error_types(ROOTError, UnsupportedFeatureError)
_pb_hooks.use_url_parser(_parse)

__all__ = [
    "STEPS",
    "MarkedRegion",
    "MarkedShape",
    "NamedCut",
    "PeakStep",
    "PlotStep",
    "Region",
    "SaveStep",
    "Session",
    "SidebandStep",
    "SplineStep",
    "Step",
    "SubtractStep",
    "SurfaceStep",
    "join",
    "local_file",
    "refuse_to_write_over",
    "same_file",
]
