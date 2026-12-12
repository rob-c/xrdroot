"""``TGraphTime``: objects drawn step after step, as something moves.

ROOT's ``TGraphTime`` (``TGraphTime.h``) is built with a number of steps and a frame -
``TGraphTime(nsteps, xmin, ymin, xmax, ymax)`` - and keeps a list of objects for each step,
each put there by ``Add(object, step, option)``. ``Draw`` goes through the steps, emptying the
pad and drawing the frame and the step's objects in it, so that what a batch canvas is left
showing is the last step; ``SaveAnimatedGif`` prints each as a frame of one GIF. It is written
as ROOT writes it - the numbers, the array of lists and the frame's histogram - and one read
back is drawn the same way.

``AddPoint`` is a short cut of this library's own: points kept a step at a time, for a caller
with no objects to make of them, which ``Paint`` joins with lines.
"""

from __future__ import annotations

import itertools
from typing import Any, ClassVar

import numpy as np

from ...writer import Record
from ..core.collections import TList, TObjArray
from ..core.messages import message
from ..core.records import MEMBERS, recorded
from ..core.wrapping import register_members, wrap
from . import pads
from .drawn import Drawn
from .paves import TPave

__all__ = ["TGraphTime"]

#: The steps a graph asked for none, or fewer, is given.
DEFAULT_STEPS = 100
#: How many bins the frame's histogram has: only its axes are drawn.
FRAME_BINS = 100


class TGraphTime(Drawn):
    """Objects added a step at a time, drawn step by step."""

    classname = "TGraphTime"
    groups: ClassVar[tuple[str, ...]] = ("line", "marker")
    fields: ClassVar[dict[str, type]] = {"Nsteps": int}

    def __init__(self, *args: Any) -> None:
        super().__init__()
        given = [*args, *(0, 0.0, 0.0, 1.0, 1.0)[len(args):]]  # fmt: skip
        steps = int(given[0])
        if args and steps <= 0:
            message("Warning", "TGraphTime::TGraphTime", "Number of steps %d changed to %d",
                    steps, DEFAULT_STEPS)  # fmt: skip
            steps = DEFAULT_STEPS
        self._frame = tuple(float(value) for value in given[1:5])
        xmin, ymin, xmax, ymax = self._frame
        self.members.update(fNsteps=steps, fSleepTime=0, fXmin=xmin, fXmax=xmax, fYmin=ymin,
                            fYmax=ymax)  # fmt: skip
        self._lists = TObjArray(steps + 1)
        self._histogram = _frame_histogram(*self._frame) if args else None
        self._steps: list[list[tuple[float, float]]] = [[] for _ in range(steps)]
        self._current = -1
        self._animated = -1

    # -- objects, a step at a time --------------------------------------------------

    def Add(self, obj: Any, slot: int, option: str = "") -> int:
        """``Add(object, step[, option])``: ``obj`` drawn with ``option`` at that step. The
        step, or -1 for one the graph does not have."""
        slot = int(slot)
        if not 0 <= slot < self.GetNsteps():
            return -1
        held = self._lists.At(slot) if slot < len(self._lists) else None
        if held is None:
            held = TList()
            self._lists.AddAt(held, slot)
        held.link(obj, str(option))
        return slot

    def GetSteps(self) -> TObjArray:
        """``GetSteps``: the array of each step's list of objects, null where a step has none."""
        return self._lists

    def SetSleepTime(self, stime: int = 0) -> None:
        """``SetSleepTime``: how many milliseconds an animation rests between steps."""
        self.members["fSleepTime"] = int(stime)

    def GetNsteps(self) -> int:
        return int(self.members["fNsteps"])

    def Draw(self, option: str = "") -> None:
        """``Draw``: every step in turn in the current pad, which keeps the last. No window
        shows the steps passing here, so there is no rest between them."""
        pad = self._pad()
        drawn = [step for step in range(self.GetNsteps()) if self._draw_step(step, pad)]
        if drawn:
            pad.Update()

    def _pad(self) -> Any:
        """The current pad - or, when there is none, a new canvas of the colours ROOT gives one
        made for an animation - with the frame titled as the graph is."""
        pad = pads.current()
        if pad is None:
            from .canvas import default_canvas

            pad = default_canvas()
            pad.SetFillColor(41)
            pad.SetFrameFillColor(19)
            pad.SetGrid()
        if self._histogram is not None:
            self._histogram.SetTitle(self.GetTitle())
        return pad

    def _draw_step(self, step: int, pad: Any) -> bool:
        """``DrawStep``: the pad emptied, then the frame and the step's objects put in it.
        Whether the step has any."""
        held = self._lists.At(step) if step < len(self._lists) else None
        if held is None:
            return False
        pad.primitives = [] if self._histogram is None else [(self._histogram, "")]
        reach = _pad_reach(pad, self._frame)
        for obj in held:
            pad.Add(obj, held.option_of(obj))
            if isinstance(obj, TPave):
                obj.note_painted(reach)
        return True

    def Animate(self, enable: bool = True) -> None:
        """``Animate``: start drawing a step at a time from a timer, or stop. A batch session
        ends without going back to the loop timers run from, so the first is all it shows -
        and :meth:`HandleTimer` shows each next one to a program that calls it."""
        self._animated = 0 if enable else -1
        if enable:
            self._pad()

    def HandleTimer(self, timer: Any = None) -> bool:
        """``HandleTimer``: the next step of an animation drawn, the first after the last."""
        pad = pads.current()
        if self._animated < 0 or pad is None:
            return True
        if self._animated > self._lists.GetLast():
            self._animated = 0
        step, self._animated = self._animated, self._animated + 1
        if self._draw_step(step, pad):
            pad.Update()
        return True

    def SaveAnimatedGif(self, filename: str = "") -> None:
        """``SaveAnimatedGif([file])``: each step a frame of one GIF, named after the graph
        when it is given no name."""
        pad = pads.current()
        if pad is None:
            message("Error", "TGraphTime::SaveAnimatedGif",
                    "Not possible to create animated GIF without gPad")  # fmt: skip
            return
        name = str(filename) or f"{self.GetName()}.gif"
        for step in range(self.GetNsteps()):
            if self._draw_step(step, pad):
                pad.Print(f"{name}+")

    # -- points, a step at a time ---------------------------------------------------

    def AddPoint(self, x: float, y: float, option: str = "") -> None:
        """A point in the step now being filled; ``option`` names the step when it moves on."""
        if option:
            self._current += 1
        if not self._steps:
            self._steps.append([])
        if self._current < 0:
            self._current = 0
        while self._current >= len(self._steps):
            self._steps.append([])
        self._steps[self._current].append((float(x), float(y)))

    def TakeTime(self, x: float, y: float, option: str = "") -> None:
        """``TakeTime`` is ``AddPoint`` under another name."""
        self.AddPoint(x, y, option)

    def GetStep(self, step: int) -> list[tuple[float, float]]:
        """The points of one step, which is what ``Paint`` draws."""
        return list(self._steps[step]) if 0 <= step < len(self._steps) else []

    def GetFrame(self) -> tuple[float, ...]:
        return self._frame

    def Paint(self, option: str = "") -> Any:
        """Each step's points in turn, joined by lines. A graph with objects is drawn by
        ``Draw``, and says so in ROOT's words."""
        from .shapes import TLine

        if len(self._lists):
            message("Error", "TGraphTime::Paint", "Not implemented, use Draw() instead")
        for step in self._steps:
            for (x1, y1), (x2, y2) in itertools.pairwise(step):
                TLine(x1, y1, x2, y2).Draw(option)
        return self


def _pad_reach(pad: Any, frame: tuple[float, ...]) -> tuple[float, float, float, float]:
    """The ends of the pad in its own units once the frame is painted in it: the frame's, and
    the margins round it - which are single precision in ROOT, as what they leave of the pad
    is, and so are here."""
    xmin, ymin, xmax, ymax = frame
    left, right, bottom, top = (
        np.float32(pad.members[f"f{side}Margin"]) for side in ("Left", "Right", "Bottom", "Top")
    )
    one = np.float32(1.0)
    across = (xmax - xmin) / float(one - left - right)
    up = (ymax - ymin) / float(one - bottom - top)
    return (xmin - across * float(left), ymin - up * float(bottom),
            xmax + across * float(right), ymax + up * float(top))  # fmt: skip


def _frame_histogram(xmin: float, ymin: float, xmax: float, ymax: float) -> Any:
    """The histogram whose axes are the frame's: empty, with no statistics box. ROOT's is in
    ``gDirectory`` as any is; one of that name already there would be deleted for it, so here
    it belongs to the graph."""
    from ..core.hists import TH1D

    made = TH1D("frame", "", FRAME_BINS, xmin, xmax)
    made.SetDirectory(None)
    made.SetMinimum(ymin)
    made.SetMaximum(ymax)
    made.SetStats(False)
    return made


# -- in a file --------------------------------------------------------------------------


def _members(obj: TGraphTime, writer: Any) -> dict[str, Any]:
    """The members ROOT writes of a ``TGraphTime``: its numbers, a list of objects for each
    step with the option each is drawn with, and the frame."""
    from .padfile import listed_record

    steps = [held and listed_record(held, writer) for held in obj.GetSteps()._items]
    frame = obj._histogram
    return {
        **obj.members,
        "fSteps": Record("TObjArray", steps),
        "fFrame": None if frame is None else recorded(frame, writer),
    }


def _read(members: dict[str, Any]) -> TGraphTime:
    """A ``TGraphTime`` read back: its numbers, and every step's objects made again."""
    from .readback import object_from

    named = members["TNamed"]
    made = TGraphTime()
    made.members.update({key: value for key, value in members.items() if key[0] == "f"})
    made.members.update(fName=named["fName"], fTitle=named["fTitle"])
    made._frame = tuple(members[key] for key in ("fXmin", "fYmin", "fXmax", "fYmax"))
    made._histogram = wrap(made.members.pop("fFrame"))
    for step, held in enumerate(made.members.pop("fSteps") or []):
        for at, item in enumerate(held or []):
            made.Add(object_from(item, held.classes[at]), step, held.options[at])
    return made


MEMBERS["TGraphTime"] = _members
register_members("TGraphTime", _read)
