"""What ``Draw`` does: put the object on the current pad, as ROOT's ``AppendPad`` does.

With no canvas yet, drawing makes ROOT's default one - ``c1``, 700 by 500 -
as ``gROOT->MakeDefCanvas`` does. Data drawn without ``SAME`` clears the
pad first, as ``TH1::Draw`` does: a histogram, a function, a stack or an
efficiency always, and a graph or multigraph when it draws its axes, with
``A``. Everything else - text, lines, legends, pads - is added over what
is there.
"""

from __future__ import annotations

import re
from typing import Any

from ...graph import Graph
from ...hist import Histogram
from ...stacks import MultiGraph
from ..core import set_draw_hook
from ..core.hooks import set_pad_refresh, set_pad_update
from .canvas import default_canvas
from .pads import TPad, current
from .snapshot import data_of, is_data

__all__ = ["draw", "install"]

#: ``same``, out of square brackets, where it is part of a cut's name.
SAME = re.compile(r"same(?![^\[]*\])", re.IGNORECASE)


def _clears(obj: Any, option: str) -> bool:
    """Whether drawing ``obj`` with ``option`` starts the pad afresh."""
    upper = option.upper()
    if not is_data(obj) or SAME.search(option):
        return False
    if isinstance(data_of(obj), (Graph, MultiGraph)):
        return "A" in upper
    return True


def _first(obj: Any, option: str, pad: TPad) -> str:
    """``option`` without ``SAME`` when ``obj`` is a histogram and ``pad`` is as it was made:
    there is nothing to be drawn the same as, and ``TH1::Draw`` gives it its own axes."""
    whole = (pad.GetX1(), pad.GetY1(), pad.GetX2(), pad.GetY2()) == (0, 0, 1, 1)
    if pad.primitives or not whole or not isinstance(data_of(obj), Histogram):
        return option
    return SAME.sub("", option, count=1)


def draw(obj: Any, option: str = "") -> None:
    """Add ``obj`` to the current pad, drawn with ``option``, making a canvas if there is none."""
    pad = current() or default_canvas()
    if isinstance(obj, TPad):
        obj.Draw(option)
        return
    option = _first(obj, option, pad)
    if _clears(obj, option):
        pad.Clear()
    pad.add(obj, option)
    pad.Modified()


def install() -> None:
    """Make :func:`draw` what ``TObject::Draw`` does, and the current pad what updates."""
    set_draw_hook(draw)
    set_pad_update(_update_current)
    set_pad_refresh(_refresh)


def _update_current() -> None:
    """``gPad->Update()``: the current pad's drawing worked out, when there is a pad."""
    pad = current()
    if pad is not None:
        pad.Update()


def _refresh(obj: Any) -> bool:
    """Whether the current pad draws ``obj`` already; it is then due to be painted again."""
    pad = current()
    if pad is None or not any(shown is obj for shown, _ in pad.primitives):
        return False
    pad.Modified()
    return True
