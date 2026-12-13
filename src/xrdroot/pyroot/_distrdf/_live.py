"""``LiveVisualize``: a distributed graph's results drawn as they come in, task by task.

What is asked for is only kept here, on the head of the graph - which results to draw, and
what to do to each before it is drawn - as nothing is drawn until the graph runs. A callback
may look and add to what is drawn, a fit being the usual one, but the object it is given is the
one the rest of the results are still to be added to: one whose source changes the contents is
left out with a warning, as ROOT leaves it out.
"""

from __future__ import annotations

import ast
import inspect
import math
import textwrap
import warnings
from collections.abc import Callable, Iterable, Mapping
from functools import partial
from typing import TYPE_CHECKING, Any, NamedTuple

if TYPE_CHECKING:
    from .Backends.Base import TaskResult

__all__ = ["LiveVisualize", "LiveCanvas", "Drawn", "drawn_results"]

#: What is done to a result before it is drawn.
Callback = Callable[[Any], Any]

#: The methods a callback may not call, by name: each changes what the object holds.
BLOCKED = frozenset({
    "Add", "AddBinContent", "BufferFill", "Build", "ClearUnderflowAndOverflow", "Delete",
    "Divide", "DoFillN", "Fill", "FillN", "FillRandom", "LabelsDeflate", "Merge", "Multiply",
    "Rebin", "Rebuild", "RecursiveRemove", "Reset", "Scale", "SetBinContent", "SetBinError",
    "SetBins", "SetBinsLength", "SetBuffer", "SetCellContent", "SetCellError", "SetContent",
    "SetDirectory", "SetEntries", "SetError", "SetMaximum", "SetMinimum", "Smooth",
    "TransformHisto", "UpdateBinContent",
})  # fmt: skip
#: The operations whose results can be drawn while they are added up.
DRAWABLE = ["Histo1D", "Histo2D", "Histo3D", "Graph", "GraphAsymmErrors", "Profile1D",
            "Profile2D"]  # fmt: skip


class Drawn(NamedTuple):
    """One result to draw: its place among the graph's, the operation it is of, and the
    callbacks it is given to first."""

    place: int
    operation: str
    callbacks: tuple[Callback, ...]


def LiveVisualize(
    drawables: Mapping[Any, Callback | None] | Iterable[Any], callback: Callback | None = None
) -> None:
    """``LiveVisualize({h: fit, g: None}, style)`` or ``LiveVisualize([h, g], style)``: draw
    each booked result every time more of it returns from the cluster, having given it to the
    callback of its own and then to the one for all."""
    if not isinstance(drawables, Mapping):
        drawables, callback = dict.fromkeys(drawables, callback), None
    if any(each.proxied_node.value is not None for each in drawables):
        warnings.warn(
            "LiveVisualize should be called before triggering the computation graph. "
            "Skipping live visualization.", stacklevel=2,
        )  # fmt: skip
        return
    for_all = _usable(callback)
    asked = {
        _drawable(each).node_id: _given(own, for_all) for each, own in drawables.items()
    }
    for head in _one_graph(drawables):
        head.drawables = asked


def _given(own: Any, for_all: Callback | None) -> tuple[Callback, ...]:
    """The callbacks one result is given to: its own, then the one for all."""
    return tuple(each for each in (_usable(own), for_all) if each is not None)


def _one_graph(drawables: Iterable[Any]) -> list[Any]:
    """The head of the graph the results are all of; none for no results."""
    heads = {id(head): head for head in (each.proxied_node.get_head() for each in drawables)}
    if len(heads) > 1:
        raise ValueError(
            "Live visualization is not supported for operations belonging to different "
            "RDataFrame graphs."
        )
    return list(heads.values())


def _drawable(proxy: Any) -> Any:
    """The node of a result that can be drawn; a ``ValueError`` for any other."""
    node = proxy.proxied_node
    if node.operation is None or node.operation.name not in DRAWABLE:
        raise ValueError(f"Allowed operations are: {DRAWABLE}. Skipping live visualization.")
    return node


def drawn_results(
    asked: Mapping[int, tuple[Callback, ...]], nodes: Iterable[Any]
) -> list[Drawn]:
    """What was asked for, found among the ``nodes`` whose results the run gives back."""
    return [
        Drawn(index, node.operation.name, asked[node.node_id])
        for index, node in enumerate(nodes) if node.node_id in asked
    ]  # fmt: skip


def _usable(callback: Any) -> Callback | None:
    """The callback, or nothing - and a warning that says why - for one that cannot be used."""
    if callback is None:
        return None
    trouble = _trouble(callback)
    if not trouble:
        return callback  # type: ignore[no-any-return]
    warnings.warn(f"{trouble} Skipping callback.", stacklevel=3)
    return None


def _trouble(callback: Any) -> str:
    """Why a callback is not one to give a drawable to, in ROOT's words, or nothing."""
    if not callable(callback):
        return "The provided callback is not callable."
    open_ones = [each for each in inspect.signature(callback).parameters.values()
                 if each.default is each.empty]  # fmt: skip
    if len(open_ones) != 1:
        return "The callback function should have exactly one parameter to fill."
    if _changes_contents(callback):
        return "The provided callback function contains blocked actions."
    return ""


def _changes_contents(callback: Any) -> bool:
    """Does the source of the callback call a method that changes what an object holds?"""
    plain = callback.func if isinstance(callback, partial) else callback
    source = ast.parse(textwrap.dedent(inspect.getsource(plain)))
    return any(
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in BLOCKED
        for node in ast.walk(source)
    )


class LiveCanvas:
    """The canvas the results are drawn in as they come, a pad for each."""

    #: The width and the height of one pad.
    WIDE, HIGH = 800, 400

    def __init__(self, drawn: list[Drawn]) -> None:
        from ..graphics import TCanvas
        from ..graphics.pads import current

        self.drawn = drawn
        #: The pad a script was drawing in, which it finds again once this canvas is gone.
        self._before = current()
        across = math.ceil(math.sqrt(len(drawn)))
        down = math.ceil(len(drawn) / across)
        self.canvas = TCanvas("distrdf_backend", "distrdf_backend",
                              self.WIDE * across, self.HIGH * down)  # fmt: skip
        self.canvas.Divide(across, down)

    def show(self, merged: TaskResult) -> None:
        """Draw what the results are so far. The object drawn is the one the result keeps, so
        that what a callback left on it - a fit's function - is on the result at the end."""
        assert merged.mergeables is not None, "a graph with a result to draw has results"
        for number, each in enumerate(self.drawn, 1):
            found = merged.mergeables[each.place].GetValue()
            pad = self.canvas.cd(number)
            for callback in each.callbacks:
                callback(found)
            found.Draw("AP" if each.operation.startswith("Graph") else "")
            pad.Update()

    def close(self) -> None:
        from ..graphics.pads import set_current

        self.canvas.Close()
        set_current(self._before)
