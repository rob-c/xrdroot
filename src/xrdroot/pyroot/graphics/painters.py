"""``THistPainter``: a histogram's pixels, asked for by a pad instead of by its own ``Draw``.

ROOT's pad finds the painter registered for a primitive and asks it; this is that painter for
the histograms, delegating to the drawing the canvas already does so that the two cannot
disagree. Nothing calls it yet - it is step 2 of routing every drawing path through painters,
exported and tested before ``TPad::Draw`` is moved onto it.
"""

from __future__ import annotations

from typing import Any

from ...painting import register

__all__ = ["THistPainter"]

#: The class names this painter draws: ROOT keeps one painter per class family.
HISTOGRAMS = ("TH1", "TH1F", "TH1D", "TH2", "TH2F", "TH2D", "TH3", "TH3F", "TProfile", "TProfile2D")


class THistPainter:
    """``THistPainter``: one histogram's painting, for the option string a pad is given."""

    classname = "THistPainter"

    def __init__(self, hist: Any = None) -> None:
        self.hist = hist

    def Paint(self, option: str = "") -> Any:
        """Draw the histogram as ``option`` asks, by the drawing the canvas already does."""
        if self.hist is None:
            return None
        return self.hist.Draw(option)

    def paint(self, pad: Any, primitive: Any, option: str = "") -> Any:
        """The painter seam's entry: the primitive's pixels, whatever pad asked."""
        self.hist = primitive
        return self.Paint(option)


def _register() -> None:
    """Give every histogram class this painter, which step 3's ``TPad::Draw`` will look up."""
    for name in HISTOGRAMS:
        register(name, THistPainter())


_register()
