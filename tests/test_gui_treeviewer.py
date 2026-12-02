"""The tree viewer in a browser: the grid, the cut box and the plot, on one page.

The grid and the figure are plain functions, so everything but the Dash assembly is
tested without Dash installed — which is how a headless CI never needs it. The one
callback is the whole interactive contract: expression, cut and window, redrawn together.
"""

from __future__ import annotations

import sys
from typing import Any, ClassVar

import numpy as np
import pytest

from test_gui_and_html import _callback, _fake_dash_modules, _FakeDash
from xrdroot import create, open_root
from xrdroot.gui import treeviewer
from xrdroot.treeview import TTreeViewer


@pytest.fixture()
def fake_dash(monkeypatch: Any):
    """The established fakes, injected for one test and really gone after it.

    ``_fake_dash_modules()`` writes the fake modules into ``sys.modules`` itself,
    which no monkeypatch undoes - so they are popped first and then set, and
    teardown leaves nothing behind for a later test's no-dash refusal to find.
    """
    dash_module, html, dcc = _fake_dash_modules()
    for name, module in (("dash", dash_module), ("dash.html", html), ("dash.dcc", dcc)):
        sys.modules.pop(name, None)
        monkeypatch.setitem(sys.modules, name, module)
    _FakeDash.callbacks.clear()
    yield


@pytest.fixture(scope="module")
def viewer(tmp_path_factory):
    """A tree of the shapes a grid shows: numbers, a string, and a jagged column."""
    path = tmp_path_factory.mktemp("grid") / "grid.root"
    words = np.array(["alpha", "bb", "ccc", "dd", "e", "f"])
    jagged = np.array([np.array([1, 2, 3, 4, 5])] * 2 + [np.array([9])] * 4, dtype=object)
    with create(str(path)) as f:
        f["tree"] = {"x": np.arange(6, dtype=np.float64), "s": words, "j": jagged}
    return TTreeViewer(open_root(str(path))["tree"])  # open, never closed: the module's tree


def test_a_cell_shows_what_it_holds(viewer):
    cell = treeviewer._cell
    assert cell(7.25) == "7.25" and cell(np.float32(0.5)) == "0.5"
    assert cell(3) == "3" and cell(np.int32(9)) == "9"
    assert cell(True) == "1" and cell(False) == "0" and cell(np.bool_(True)) == "1"
    assert cell("alpha") == "alpha" and cell(None) == "—"
    assert cell(np.array([1, 2, 3])) == "[1, 2, 3]"
    assert cell(np.array([1, 2, 3, 4, 5])) == "[1, 2, 3 +2 more]"
    assert cell(np.array(["a", "b", "c"])) == "[a, b, c]"


def test_the_grid_is_a_table_with_each_columns_type_in_its_header(viewer):
    grid = treeviewer.grid_html(viewer, 0, 3)
    assert grid.startswith('<table class="grid"><thead>')
    assert '<th>x<span class="t">float64</span></th>' in grid
    assert "<td>alpha</td>" in grid and "<td>[1, 2, 3 +2 more]</td>" in grid
    assert "<td>ccc</td>" in grid and "<td>bb</td>" in grid


def test_the_grid_takes_roots_spelling_of_a_column_list(viewer):
    grid = treeviewer.grid_html(viewer, 0, 2, "x")
    assert "<th>x" in grid and "<th>s" not in grid


def test_the_status_line_says_which_rows_and_the_live_cut(viewer):
    assert treeviewer._count(viewer, 4, 2) == "rows 4-6 of 6 entries"
    viewer.cut = "x > 2"
    assert treeviewer._count(viewer, 0, 2) == "rows 0-2 of 6 entries, cut 'x > 2'"
    viewer.cut = ""


def test_the_opening_expression_is_the_first_column(viewer):
    assert treeviewer._first(viewer) == "x"
    assert treeviewer._type_of(viewer, "not a column") == "?"


def test_the_figure_is_the_plots_json_of_one_gesture(viewer):
    drawn = treeviewer.figure_json(viewer, "x")
    assert '"data"' in drawn and '"x"' in drawn
    viewer.cut = "x > 2"
    cut_drawn = treeviewer.figure_json(viewer, "x")
    assert '"data"' in cut_drawn  # the same gesture, answered through the live cut
    viewer.cut = ""


def test_serving_refuses_without_dash_and_points_at_the_python_face(monkeypatch: Any):
    """Blocked through the fromlist, not sys.modules: another module's fake Dash can
    be left behind there by tests that write it directly, and a real one may be
    installed — `from dash import Dash` consults the fromlist either way."""
    import builtins

    from xrdroot.errors import UnsupportedFeatureError

    real_import = builtins.__import__

    def without_dash(name: str, *arguments: Any, **given: Any) -> Any:
        fromlist = arguments[2] if len(arguments) > 2 else given.get("fromlist", ())
        if "Dash" in (fromlist or ()):
            raise ImportError(name)
        return real_import(name, *arguments, **given)

    monkeypatch.setattr(builtins, "__import__", without_dash)
    with pytest.raises(UnsupportedFeatureError, match="needs Dash"):
        treeviewer.serve(TTreeViewer(_empty_tree()))


def _empty_tree() -> Any:
    class _Empty:
        num_entries = 0
        branches: ClassVar[dict[str, Any]] = {}
        unreadable: ClassVar[dict[str, str]] = {}

        def arrays(self, *arguments: Any, **given: Any) -> dict:
            return {}

        def readable(self) -> list[str]:
            return []

        def groups(self) -> list[str]:
            return []

        def typenames(self) -> dict[str, str]:
            return {}

    return _Empty()


def test_the_served_page_is_the_workbench_with_a_pane_for_each_gesture(
    fake_dash: Any,
) -> None:
    made = TTreeViewer(_empty_tree())
    app = treeviewer.serve(made)
    assert isinstance(app, _FakeDash)
    panes = app.layout.children
    assert [pane.children[0].children for pane in panes] == [
        "plot", "cuts", "studies", "comparison", "rows", "export",
    ]
    plot = panes[0].children
    assert plot[1].kwargs["value"] == "" and plot[2].kwargs["value"] == ""
    assert plot[6].figure == {}  # no expression, no picture
    assert plot[7].kwargs["data"] is None  # and no region selected yet
    grid = panes[4].children
    assert 'class="grid"' in grid[4].children and "of 0 entries" in grid[5].children
    assert len(_FakeDash.callbacks) == 9  # one callback per group of controls, and the box


def test_the_callbacks_move_the_grid_the_figure_and_the_count_together(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    treeviewer.serve(viewer)
    figure, status = _callback("plot", "status-plot")("x", "", "", "", None, "")
    assert figure["data"] and status == "plotted x"
    viewer.cut = "x > 2"
    figure, status = _callback("plot", "status-plot")("x", "", "", "", None, "x > 2")
    assert figure["data"] and status == "plotted x under x > 2"
    viewer.cut = ""
    grid, count, page = _callback("grid", "count", "page")(None, None, "", 1)
    assert "rows 0-6 of 6 entries" in count and page == 0  # six rows are one page
    assert "<td>alpha</td>" in grid
