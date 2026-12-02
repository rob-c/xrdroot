"""The pieces a browser workbench page is assembled from, with no Dash in them.

The page is a workbench: a plot to drag a region on, the cut list that selection is built
of, the cut flow beside it, the studies that read the region, a comparison of every branch
before and after, the grid, and the export bar. Each of those is a plain function here — it
takes the viewer and the boxes the user filled, presses the engine's own verb, and hands back
what the page shows: HTML, or a figure as the JSON a page takes. ``serve`` in
:mod:`xrdroot.gui.treeviewer` imports Dash, lays these out and wires them, and does nothing
else, so everything a user sees is testable without Dash installed.
"""

from __future__ import annotations

import pathlib
import tempfile
from collections.abc import Callable, Mapping
from html import escape as _escaped
from typing import Any

import numpy as np

from ..errors import UnsupportedFeatureError
from ..treeview import Column, TTreeViewer

__all__ = [
    "MODELS",
    "NO_PATH",
    "NO_REGION",
    "REFUSED",
    "added_cut",
    "attempt",
    "cut_list",
    "cut_options",
    "cutflow_figure",
    "cuts_html",
    "enabled_names",
    "export_pass",
    "export_session",
    "macro_download",
    "macro_file",
    "moved_cut",
    "numeric",
    "region",
    "refused",
    "removed_cut",
    "saved",
    "switched",
    "table_html",
]

#: The peak models the study panel offers, in the order it lists them: the shapes a mass
#: peak is fitted with, from the plainest to the one that can hold a radiative tail, and the
#: three sums a peak on a background is read with.
#:
#: Every sum is spelled the numbered way on purpose. ROOT's ``TF1("f", "gaus+expo")`` has
#: *three* parameters, not five: its two terms are both numbered from p0, so the Gaussian and
#: the exponential share p0..p2 and neither is a shape of its own. ``gaus(0)+expo(3)`` is the
#: five-parameter peak-plus-background a reader means, and it is the spelling this module
#: seeds and the summary reads a term off, so the shared-parameter spellings are never
#: offered.
MODELS = (
    "gaus",
    "gaus(0)+pol1(3)",
    "gaus(0)+pol2(3)",
    "gaus(0)+expo(3)",
    "crystalball",
    "landau",
)

#: What the page says when nothing has been dragged on the plot yet.
NO_REGION = "no region selected - drag across the plot to choose one"

#: How the status line marks an answer that did not come back: the prefix a refusal carries,
#: so a page can tell one from a sentence about what did work.
REFUSED = "refused: "

#: What the page says when a save's box holds no path.
NO_PATH = (
    "a save writes to the path typed in its box, and that box is empty; type the path to write"
)


def region(found: Any) -> tuple[float, float] | None:
    """The region a box-select covered, low end first, or ``None`` when there is none.

    Dash reports a drag as ``{"range": {"x": [low, high]}}`` and the studies are then handed
    the pair that reading left behind, so one reader answers for both shapes. The ends are put
    in order because a box dragged right to left covers the same range as one dragged left to
    right, and a study reads the same window either way.
    """
    ends = _selected(found) if isinstance(found, dict) else found
    if not isinstance(ends, list | tuple) or len(ends) != 2:
        return None
    try:
        low, high = (float(one) for one in ends)
    except (TypeError, ValueError):
        return None
    return min(low, high), max(low, high)


def _selected(found: Mapping[str, Any]) -> Any:
    """The x range of Dash's selectedData, or nothing when the gesture was not a box-select."""
    within = found.get("range")
    return within.get("x") if isinstance(within, dict) else None


def refused(why: BaseException) -> str:
    """A refusal as the status line says it: the engine's own sentence, after the word that
    tells the reader the number did not come back — never a raised callback, which would leave
    the page's answer empty instead of explaining itself."""
    return f"{REFUSED}{why}"


def attempt(call: Callable[[], tuple[Any, ...]], *filler: Any) -> tuple[Any, ...]:
    """A gesture's outputs, with a refusal answered rather than raised.

    ``filler`` is what each output before the last shows when the gesture refused — the
    empty figure and the empty table a panel starts with — and the status line, always the
    last output, carries the engine's sentence.
    """
    try:
        return call()
    except UnsupportedFeatureError as why:
        return (*filler, refused(why))


def table_html(rows: Mapping[str, Any]) -> str:
    """A study's answer as the table the panel shows beside its picture, a named number a row.

    Six significant figures throughout: a fit's answer is not more precise than that, and
    printing it to the last digit would say it was.
    """
    body = "".join(
        f"<tr><th>{_escaped(str(name))}</th><td>{_number(value)}</td></tr>"
        for name, value in rows.items()
    )
    return f'<table class="study">{body}</table>'


def _number(value: Any) -> str:
    """One answer as the table prints it: six significant figures, or the value as text."""
    if isinstance(value, bool | np.bool_):
        return "yes" if value else "no"
    if isinstance(value, int | float | np.integer | np.floating):
        return f"{float(value):.6g}"
    return _escaped(str(value))


def cuts_html(viewer: TTreeViewer) -> str:
    """The cut list as a table: each cut's name, whether it is switched on, and what it says.

    A cut switched off stays in the list and in its place: it is a cut being tried, and the
    order it sits in is the order the flow applies the ones that are on.
    """
    if not viewer.cuts:
        return '<table class="cuts"><tbody><tr><td>no cut kept yet</td></tr></tbody></table>'
    rows = "".join(
        f'<tr class="{_on(cut.enabled)}"><th>{_escaped(cut.name)}</th>'
        f"<td>{_on(cut.enabled)}</td>"
        f"<td><code>{_escaped(cut.expression)}</code></td></tr>"
        for cut in viewer.cuts
    )
    head = "<thead><tr><th>cut</th><th>on</th><th>expression</th></tr></thead>"
    return f'<table class="cuts">{head}<tbody>{rows}</tbody></table>'


def _on(enabled: bool) -> str:
    """A cut's state, as the list says it and as its row is classed for the page's styles."""
    return "on" if enabled else "off"


def cutflow_figure(viewer: TTreeViewer) -> dict[str, Any]:
    """The cut flow as a plotly bar chart: the tree's total first, then what each switched-on
    cut leaves, cumulatively — the flow's shape as a picture rather than a column of numbers.

    A viewer with no cut switched on has no flow, and :meth:`TTreeViewer.cascade` refuses in
    a full sentence rather than drawing an empty chart.
    """
    flow = viewer.cascade()
    return {
        "data": [
            {
                "type": "bar",
                "name": "passed",
                "x": ["total", *(name for name, _ in flow.cuts)],
                "y": [flow.total, *flow.survivors],
            }
        ],
        "layout": {
            "title": {"text": "cut flow"},
            "xaxis": {"title": {"text": "cut"}},
            "yaxis": {"title": {"text": "entries passed"}},
            "margin": {"l": 60, "r": 10, "t": 40, "b": 50},
        },
    }


def cut_options(viewer: TTreeViewer) -> list[dict[str, str]]:
    """The kept cuts as a menu's options, in the list's order."""
    return [{"label": cut.name, "value": cut.name} for cut in viewer.cuts]


def enabled_names(viewer: TTreeViewer) -> list[str]:
    """The names of the cuts switched on: what the checklist opens holding."""
    return [cut.name for cut in viewer.cuts if cut.enabled]


def numeric(viewer: TTreeViewer) -> list[str]:
    """The columns a numeric study covers: one number per entry, which is what a histogram is
    made of — the same rule the engine's own studies apply, so the menu offers only binnable
    branches."""
    return [column.name for column in viewer.columns() if _single(column)]


def _single(column: Column) -> bool:
    """Whether a column is one number per entry, jagged and string columns being neither."""
    return not column.jagged and column.type.startswith(("float", "int", "uint", "bool"))


# -- the cut list's edits ------------------------------------------------------------------


def added_cut(viewer: TTreeViewer, name: Any, expression: Any) -> str:
    """Keep the cut box's text under the name typed beside it, named for its place when that
    box is empty, and hand back what the status line says."""
    text = str(expression or "").strip()
    if not text:
        raise UnsupportedFeatureError(
            "the cut box is empty, so there is nothing to keep; type the expression being tried "
            "into the cut box and press add"
        )
    held = str(name or "").strip() or f"cut{len(viewer.cuts) + 1}"
    viewer.add_cut(held, text)
    return f"kept {held} = {text}"


def switched(viewer: TTreeViewer, values: Any) -> str:
    """Switch each kept cut on or off to match the checkboxes, and say what the list is now."""
    on = {str(one) for one in (values or [])}
    for cut in viewer.cuts:
        viewer.enable(cut.name, cut.name in on)
    return f"{len(on)} of {len(viewer.cuts)} cuts switched on"


def removed_cut(viewer: TTreeViewer, name: Any) -> str:
    """Drop a kept cut from the list, saying which one went."""
    chosen = _chosen(name)
    viewer.remove(chosen)
    return f"removed {chosen}"


def moved_cut(viewer: TTreeViewer, name: Any, step: int) -> str:
    """Move a kept cut one place up (``step`` -1) or down (+1) the list — the order the flow
    applies them in, so where a cut sits is part of the selection."""
    chosen = _chosen(name)
    kept = [cut.name for cut in viewer.cuts]
    moved = max(0, min(_place(kept, chosen) + int(step), len(kept) - 1))
    viewer.move(chosen, moved)
    return f"moved {chosen} to place {moved + 1} of {len(kept)}"


def _place(kept: list[str], chosen: str) -> int:
    """Where a kept cut sits in the list, refused by name when it is not kept at all — with
    the cuts that are, so the reader can see it was a slip and which name to use."""
    try:
        return kept.index(chosen)
    except ValueError:
        raise UnsupportedFeatureError(
            f"no cut called {chosen!r} is kept, so there is none to move; the cuts kept are "
            f"{', '.join(repr(one) for one in kept) or 'none yet'}"
        ) from None


def _chosen(name: Any) -> str:
    """The cut a button acts on, refused when the page's menu stands empty."""
    chosen = str(name or "").strip()
    if not chosen:
        raise UnsupportedFeatureError(
            "the cut buttons act on one cut, and none is chosen in the list's menu; choose the cut "
            "to remove or move, or keep one first"
        )
    return chosen


# -- the export bar ------------------------------------------------------------------------


def macro_file(viewer: TTreeViewer, held: Any = None) -> str:
    """Write the session's macro and hand back its path, which is what a download sends.

    The file lands in a fresh temporary directory unless ``held`` names one: the macro is a
    thing to keep, and writing it over a path typed in the page's own box would be a surprise
    the first time someone pressed the button only to look.
    """
    where = pathlib.Path(str(held) if held is not None else tempfile.mkdtemp(prefix="xrdroot-"))
    where.mkdir(parents=True, exist_ok=True)
    return viewer.export_c(where / "cuts.C")


def macro_download(viewer: TTreeViewer, send: Callable[[str], Any]) -> tuple[Any, str]:
    """The macro written and handed to Dash's download, with the status line saying where it
    went — ``send`` is ``dcc.send_file``, passed in so this reads without Dash."""
    path = macro_file(viewer)
    return send(path), f"wrote the macro to {path}"


def export_pass(viewer: TTreeViewer, path: Any) -> str:
    """Save the entries the selection keeps to ``path``, and say what was written."""
    return f"wrote {viewer.save_pass(_path(path))}"


def export_session(viewer: TTreeViewer, path: Any) -> str:
    """Save the session's JSON — the cuts and every step — to ``path``, and say what was
    written."""
    return f"wrote {viewer.save_session(_path(path))}"


def _path(path: Any) -> str:
    """The path a save box holds, refused when it holds nothing: a save with nowhere to write
    would otherwise fail inside a callback with a sentence about a directory."""
    if path is None or not str(path).strip():
        raise UnsupportedFeatureError(NO_PATH)
    return str(path).strip()


def cut_list(
    viewer: TTreeViewer, action: Any, name: Any = None, expression: Any = None,
    on: Any = None, chosen: Any = None,
) -> str:
    """The one cut-list edit the page asked for, and what the status line says about it.

    ``action`` is the id of the control that fired, because the four buttons and the
    checkboxes all leave the same list, the same flow and the same two menus on the page:
    one callback owns them, so they can never disagree about which cuts are kept.
    """
    if action == "add-cut":
        return added_cut(viewer, name, expression)
    if action == "remove-cut":
        return removed_cut(viewer, chosen)
    if action == "cut-on":
        return switched(viewer, on)
    if action == "move-up":
        return moved_cut(viewer, chosen, -1)
    if action == "move-down":
        return moved_cut(viewer, chosen, 1)
    return "the cut list: add the cut box's text, switch a cut on or off, or remove or move one"


def saved(viewer: TTreeViewer, action: Any, pass_path: Any, session_path: Any) -> str:
    """The save the export bar's button asked for — the pass, or the session — and where it
    went. ``action`` is the id of the button that was pressed."""
    if action == "save-pass":
        return export_pass(viewer, pass_path)
    if action == "save-session":
        return export_session(viewer, session_path)
    raise UnsupportedFeatureError(
        "the export bar saves the pass or the session, and neither button was pressed; press "
        "save pass or save session"
    )
