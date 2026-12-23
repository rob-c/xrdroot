"""``ROOT::RDF::SaveGraph``: a frame's graph in the DOT language, as ROOT spells and colours it.

What the steps are, and their numbers, is the engine's (:mod:`xrdroot.rdf.lineage`). Here each
is given ROOT's label, shape and colour: a filter its name, a ``Define`` its column, the data
its data source's label, and a result what it makes - a histogram by its class and its name,
which is its name now, whatever it was booked under.
"""

from __future__ import annotations

from typing import Any

from ...rdf.actions import AutoHisto, FillObject, Histo, HistoND
from ...rdf.graph import Definition, Filter, Range
from ...rdf.lineage import Box, lineage_of
from ...rdf.sources import Empty, Source

__all__ = ["save_graph"]

#: The colours of a result still to be filled and of one that has been.
RESULT, RUN = "#e47c7e", "#e6e5e6"
#: The actions ROOT's label of is not their own name.
RENAMED = {"AsNumpy": "Take", "Reduce": "Aggregate"}


def save_graph(node: Any, output_file: str = "") -> str:
    """``SaveGraph(node, file)``: the graph as DOT, written to a file too when one is named.

    The frame everything was made from is drawn with all that was; any other node, or a
    result, with what led to it."""
    text = _dot(lineage_of(node._inner))
    if output_file:
        with open(str(output_file), "w", encoding="utf-8") as written:
            written.write(text)
    return text


def _dot(leaves: list[Box]) -> str:
    """Each leaf followed back to the first box already drawn: the boxes, and then the lines."""
    boxes: dict[int, str] = {}
    lines: list[str] = []
    for leaf in leaves:
        box: Box | None = leaf
        while box is not None and box.number not in boxes:
            boxes[box.number] = _box(box)
            if box.above is not None:
                lines.append(f"\t{box.above.number} -> {box.number};\n")
            box = box.above
    return "digraph {\n" + "".join(boxes.values()) + "".join(lines) + "}"


def _box(box: Box) -> str:
    label, colour, shape = _look(box.step)
    return (
        f'\t{box.number} [label="{label}", style="filled", fillcolor="{colour}", '
        f'shape="{shape}"];\n'
    )


def _look(step: Any) -> tuple[str, str, str]:
    """The label, colour and shape of a step."""
    if isinstance(step, Filter):
        return step.name or "Filter", "#0f9d58", "hexagon"
    if isinstance(step, Range):
        return "Range", "#9574b4", "diamond"
    if isinstance(step, Definition):
        return f"Define\\n{step.name}", "#4285f4", "ellipse"
    if isinstance(step, Source):
        return _data(step), "#f4b400", "ellipse"
    if step.IsReady():
        return f"{_made(step)}\\n(already run)", RUN, "box"
    return _made(step), RESULT, "box"


def _data(source: Source) -> str:
    """The data: what ROOT calls its data source, or how many entries are made of nothing."""
    if isinstance(source, Empty):
        return f"Empty source\\nEntries: {len(source)}"
    return source.data_source


def _fill_label(target: Any) -> str:
    """Graph label for a ``Fill`` target: ROOT class and name, or custom action."""
    if hasattr(target, "ClassName") or hasattr(target, "classname"):
        return _called(target)
    return "Fill custom object"


def _action_label(action: Any) -> str:
    """Graph label for a non-histogram, non-fill action."""
    if action.kind == "Stats":
        return "TStatistic\\n"
    named = getattr(getattr(action, "helper", None), "GetActionName", None)
    if named is not None:
        return str(named())
    return str(RENAMED.get(action.kind, action.kind))


def _made(result: Any) -> str:
    """What a result makes: an object's class and name, else what the action is called."""
    action = result._action
    if isinstance(action, AutoHisto) and not result.IsReady():
        return f"TH1D\\n{action.named()[0]}"
    if isinstance(action, (AutoHisto, Histo, HistoND)):
        made = result.GetValue() if result.IsReady() else action.model  # type: ignore[union-attr]
        return _called(made)
    if isinstance(action, FillObject):
        # A ROOT object a ``Fill`` is given - a ``TEfficiency``, a ``TStatistic`` - is drawn as
        # its class and its name. A program's own helper has neither of ROOT's names, and ROOT
        # draws the custom action it makes one of with this label
        # (``RCustomActionBase::GetActionName``).
        return _fill_label(action.target)
    return _action_label(action)


def _called(made: Any) -> str:
    """An object's class and name, asked of the engine's object or of ROOT's."""
    if hasattr(made, "ClassName"):
        return f"{made.ClassName()}\\n{made.GetName()}"
    return f"{made.classname}\\n{made.name}"
