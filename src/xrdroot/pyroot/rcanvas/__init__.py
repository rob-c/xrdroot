"""ROOT 7's graphics: ``RCanvas``, its pads and frames, the primitives on them, and styles.

A canvas is a scene - its primitives in the order they were drawn, each
with its attributes - which ROOT draws in a web browser. Run in batch,
as xrdroot runs, there is no browser: the scene is built and kept as
ROOT's is, what would show it, ``Show``, does nothing anyone sees, as
ROOT's batch mode does without one, and ``SaveAs`` draws the scene with
matplotlib and writes the image its suffix names (:mod:`.pads` and
:mod:`.paint` say how). The names are ``ROOT::Experimental``'s, and are
also the namespace's own, which is where a macro's ``using namespace
ROOT::Experimental`` finds them.
"""

from __future__ import annotations

from .attrs import RColor
from .axes import RAttrAxis, RAttrAxisLabels, RAttrAxisTicks, RAttrAxisTitle, RAttrLineEnding
from .drawables import (
    RAxisDrawable,
    RBox,
    RFont,
    RFrameTitle,
    RLegend,
    RLegendCustomDrawable,
    RLegendEntry,
    RLine,
    RMarker,
    RPave,
    RPaveText,
    RText,
    TObjectDrawable,
)
from .kinds import (
    RAttrBorder,
    RAttrFill,
    RAttrFont,
    RAttrLine,
    RAttrMargins,
    RAttrMarker,
    RAttrText,
)
from .lengths import RPadExtent, RPadLength, RPadPos
from .pads import RCanvas, RFrame, RPad
from .style import RStyle

__all__ = [
    "RCanvas", "RPad", "RFrame", "RStyle", "RColor", "RPadLength", "RPadPos", "RPadExtent",
    "RLine", "RBox", "RText", "RMarker", "RPave", "RPaveText", "RLegend",
    "RLegendEntry", "RLegendCustomDrawable", "RFrameTitle", "RAxisDrawable",
    "TObjectDrawable", "RFont", "RAttrLine", "RAttrFill", "RAttrBorder", "RAttrFont",
    "RAttrText", "RAttrMarker", "RAttrMargins", "RAttrAxis", "RAttrAxisTitle", "RAttrAxisTicks",
    "RAttrAxisLabels", "RAttrLineEnding",
]  # fmt: skip


