"""Reading a persisted ``RooStats::HistFactory::Measurement`` as the engine's own object.

``TFile.Get`` hands a key the map of members its streamer described until a
wrapper claims it.  A measurement is claimed here, by its ROOT class name, and
made through the engine's reader so a macro asking a measurement read from a
file for its channels and systematics gets the same objects as one it built.
The histograms nested in the member map are dressed as the pyroot objects a
key of their own would answer.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ...hist import Histogram
from ...histfactory.readback import measurement_from as _measurement_from
from ..core.wrapping import register_members, wrap

__all__ = []


def _wrapped(value: Any) -> Any:
    """Nested members with each histogram made the pyroot object it stands for."""
    if isinstance(value, Mapping):
        return {key: _wrapped(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_wrapped(item) for item in value]
    if isinstance(value, Histogram):
        return wrap(value)
    return value


def measurement_from(members: Any) -> Any:
    """The engine's ``Measurement`` with its nested histograms dressed for a macro."""
    return _measurement_from(_wrapped(members))


register_members("RooStats::HistFactory::Measurement", measurement_from)
