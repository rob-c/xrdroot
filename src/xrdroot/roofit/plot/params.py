"""``paramOn``: a box of a density's parameters and their errors, on a frame.

``pdf.paramOn(frame, Layout(0.55))`` adds a ``TPaveText`` - borderless,
unfilled, text size 0.04 - of one line per free parameter, each as
``RooRealVar::format(2, "NELU")`` writes it, from 0.06 of the pad down per
line from its top. What the pave is, is the graphics layer's: it is made by
the function :func:`set_pave` installs.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..cmdargs import commands
from ..collections import as_list
from ..formatting import format_command, format_var

__all__ = ["Pave", "param_on", "set_pave"]


class _PaveLine:
    """One line of the stand-in pave: ROOT's ``TText``, of which a caller asks ``GetTitle``."""

    def __init__(self, title: str) -> None:
        self._title = str(title)

    def GetTitle(self) -> str:
        return self._title


class Pave:
    """A pave's corners, option and lines: what a frame keeps until the graphics layer makes one."""

    def __init__(self, x1: float, y1: float, x2: float, y2: float, option: str) -> None:
        self.corners = (x1, y1, x2, y2)
        self.option = option
        self.lines: list[str] = []
        self.name = ""
        self.attributes: dict[str, Any] = {}

    def GetX1NDC(self) -> float:
        """``GetX1NDC`` and its three siblings: the corners in order, as ROOT's pave keeps them."""
        return min(self.corners[0], self.corners[2])

    def GetX2NDC(self) -> float:
        return max(self.corners[0], self.corners[2])

    def GetY1NDC(self) -> float:
        return min(self.corners[1], self.corners[3])

    def GetY2NDC(self) -> float:
        return max(self.corners[1], self.corners[3])

    def AddText(self, text: str) -> None:
        self.lines.append(str(text))

    def GetListOfLines(self) -> list[_PaveLine]:
        """``GetListOfLines()``: the text added, each wrapped as ROOT's ``TText`` answers it."""
        return [_PaveLine(line) for line in self.lines]

    def SetName(self, name: str) -> None:
        self.name = str(name)

    def GetName(self) -> str:
        return self.name

    def ClassName(self) -> str:
        return "TPaveText"

    def __getattr__(self, name: str) -> Any:
        """ROOT's setters, and the getters that read them back, on the one attribute table."""
        if name.startswith("Set"):
            return lambda value: self.__dict__["attributes"].__setitem__(name[3:], value)
        if name.startswith("Get"):
            attribute = name[3:]
            if attribute in self.__dict__["attributes"]:
                return lambda: self.__dict__["attributes"][attribute]
        raise AttributeError(name)


#: What makes a pave: the pyroot layer's ``TPaveText``, or the stand-in above.
PAVE: list[Callable[..., Any]] = [Pave]


def set_pave(fn: Callable[..., Any]) -> None:
    PAVE[0] = fn


def param_on(pdf: Any, frame: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
    options = commands([a for a in args if hasattr(a, "name")], kwargs)
    label = str(options.get("Label", 0, "") or "")
    shown = _shown(pdf, frame, options)
    lines = label.split("\n") if label else []
    box = _box(pdf, options, len(shown), len(lines))
    command = options.every("Format")
    for param in shown:
        box.AddText(format_command(param, command[-1]) if command else format_var(param, 2, "NELU"))
    for line in lines:
        box.AddText(line)
    frame.addObject(box)
    return frame


def _shown(pdf: Any, frame: Any, options: Any) -> list[Any]:
    """The parameters the box lists: those asked for, the constant ones only if asked."""
    params = pdf.getParameters(frame.norm_vars or [])
    if "Parameters" in options:
        wanted = {one.GetName() for one in as_list(options.get("Parameters"))}
        params = [one for one in params if one.GetName() in wanted]
    show_constants = bool(options.get("ShowConstants", 0, False))
    return [p for p in params if show_constants or not p.isConstant()]


def _box(pdf: Any, options: Any, params: int, lines: int) -> Any:
    """The empty box where ``Layout`` puts it, tall enough for its parameters and label lines."""
    xmin = float(options.get("Layout", 0, 0.65))
    xmax = float(options.get("Layout", 1, 0.9))
    ymax = int(float(options.get("Layout", 2, 0.9)) * 10000) / 10000.0
    box = PAVE[0](xmin, ymax, xmax, ymax - 0.06 * params - 0.06 * lines, "BRNDC")
    box.SetName(f"{pdf.GetName()}_paramBox")
    box.SetFillColor(0)
    box.SetBorderSize(0)
    box.SetTextAlign(12)
    box.SetTextSize(0.04)
    box.SetFillStyle(0)
    return box
