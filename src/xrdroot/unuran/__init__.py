"""Non-uniform random numbers of a distribution given by its density, as UNU.RAN makes them.

A generator is set up once and gives a number at a call, from the uniform numbers of a source
it is given. The methods are the published ones UNU.RAN's manual names, under its names:

``tdr``
    transformed density rejection, between tangents and secants of ``-1/sqrt(f)`` or ``log(f)``
    (Gilks and Wild; Hoermann) - :mod:`.transformed`;
``arou``, ``nrou``, ``vnrou``, ``hitro``
    the ratio of two uniforms: in a polygon round the region (Leydold), in a rectangle round it
    in one or more dimensions (Wakefield, Gelfand and Smith), or on a walk inside it
    (Karawatzki, Leydold and Poetzelberger) - :mod:`.polygon` and :mod:`.ratio`;
``dgt``, ``dau``, ``dari``
    for integers: a guide table (Chen and Asau), Walker's aliases, and rejection from a hat
    that is inverted (Hoermann and Derflinger) - :mod:`.discrete`;
``empk``, ``vempk``, ``empl``, ``hist``
    for data: smoothed by a kernel - in one or in more variables -, by straight lines, or as
    the histogram it is - :mod:`.empirical`;
``hinv``, ``ninv``
    the inverse of a cumulative distribution, found for each number - :mod:`.inverse`.

A distribution a method cannot do is refused by :class:`SetupError` when it is set up.
"""

from __future__ import annotations

from .discrete import AliasTable, GuideTable, RejectionInversion, probabilities
from .empirical import Binned, Interpolated, Smoothed, SmoothedRows
from .inverse import Inverse
from .polygon import Polygon
from .ratio import HitAndRun, Rectangle
from .setup import SetupError
from .transformed import Tangents

__all__ = [
    "AliasTable", "Binned", "GuideTable", "HitAndRun", "Interpolated", "Inverse", "Polygon",
    "Rectangle", "RejectionInversion", "SetupError", "Smoothed", "SmoothedRows", "Tangents",
    "probabilities",
]  # fmt: skip
