"""Which axes the current pad draws logarithmically, as the ranges of graphs depend on it."""

from __future__ import annotations

import sys

__all__ = ["log_axes"]


def log_axes() -> tuple[bool, bool]:
    """Whether the current pad draws its x and y axes logarithmically.

    The pad belongs to the graphics component above this one, so it is reached through the
    namespace rather than imported - as ``TAxis::UnZoom`` reaches it - and ROOT's ``gPad &&
    gPad->GetLogx()`` is false for both when no canvas has been made.
    """
    pad = getattr(sys.modules.get("xrdroot.pyroot"), "gPad", None)
    if not pad:
        return False, False
    return bool(pad.GetLogx()), bool(pad.GetLogy())
