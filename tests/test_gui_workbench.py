"""The browser workbench: every piece of the page, tested without Dash installed.

The page is assembled from plain functions — the region a drag covers, the cut list and its
flow, the three study panels, the comparison's small multiples, the grid's paging and the
export bar — and only ``serve`` imports Dash. So this file tests the page where a reader of
the code will look for it: the figure each gesture draws and the table it answers in, and
then, through the fake Dash of ``test_gui_and_html``, that the callbacks leave those on the
page and nothing else.
"""

from __future__ import annotations

import base64
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from test_gui_and_html import _callback, _fake_dash_modules, _FakeDash
from xrdroot import create, open_root
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui import studies, treeviewer, workbench
from xrdroot.treeview import TTreeViewer
from xrdroot.viewsession import PeakStep

#: Where the peak is, as the fixture's data was built.
WINDOW = (4.5, 5.5)
#: The plot's binning, fine enough to resolve a peak of width 0.3.
BINS = (200, 0.0, 20.0)


@pytest.fixture(scope="module")
def study(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A gaussian peak on an exponential background, with branches to cut on and to subtract."""
    rng = np.random.default_rng(7)
    background = 2.0 + rng.exponential(2.0, 900)
    peak = rng.normal(5.0, 0.3, 300)
    mass = np.concatenate([background, peak])
    path = tmp_path_factory.mktemp("workbench") / "study.root"
    with create(str(path)) as held:
        held["t"] = {
            "m": mass,
            "pt": rng.exponential(20.0, len(mass)),
            "q": rng.integers(0, 5, len(mass)).astype(np.int32),
            "s": np.array(["a"] * len(mass)),
            # Ragged on purpose: a column of equal-length arrays is written as a matrix,
            # and what a study has to leave out is the one whose rows differ in length.
            "j": np.array(
                [np.array([1.0] * (1 + at % 3)) for at in range(len(mass))], dtype=object
            ),
        }
    return path


@pytest.fixture(scope="module")
def wide(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A tree with more numeric columns than a comparison draws at once."""
    rng = np.random.default_rng(11)
    path = tmp_path_factory.mktemp("wide") / "wide.root"
    with create(str(path)) as held:
        held["t"] = {f"c{at}": rng.normal(float(at), 1.0, 400) for at in range(15)}
    return path


@pytest.fixture()
def viewer(study: Path) -> TTreeViewer:
    """A viewer over the study tree, with the two cuts a session is worked out under."""
    made = TTreeViewer(open_root(str(study))["t"])
    return made.add_cut("mass", "m > 3.0").add_cut("pt", "pt > 10.0")


@pytest.fixture()
def fake_dash(monkeypatch: Any):
    """The established fakes, injected for one test and really gone after it.

    ``_fake_dash_modules()`` writes the fake modules into ``sys.modules`` itself, which no
    monkeypatch undoes — so they are popped first and then set, and teardown leaves nothing
    behind for a later test's no-dash refusal to find.
    """
    dash_module, html, dcc = _fake_dash_modules()
    for name, module in (("dash", dash_module), ("dash.html", html), ("dash.dcc", dcc)):
        sys.modules.pop(name, None)
        monkeypatch.setitem(sys.modules, name, module)
    _FakeDash.callbacks.clear()
    _FakeDash.runs.clear()
    yield dash_module


# -- the region a box-select covers --------------------------------------------------------


def test_a_dragged_region_is_the_x_range_dash_reports() -> None:
    assert workbench.region({"range": {"x": [4.5, 5.5]}, "points": []}) == (4.5, 5.5)
    # A box dragged right to left is the same window, and a study reads it the same way.
    assert workbench.region({"range": {"x": [5.5, 4.5]}}) == (4.5, 5.5)
    # What the page keeps of it, read back by the studies, is the pair itself.
    assert workbench.region([4.5, 5.5]) == (4.5, 5.5)


def test_nothing_selected_reads_as_no_region() -> None:
    assert workbench.region(None) is None
    assert workbench.region({"points": []}) is None
    assert workbench.region({"range": {"y": [0.0, 1.0]}}) is None
    assert workbench.region({"range": {"x": [1.0]}}) is None
    assert workbench.region({"range": {"x": ["a", "b"]}}) is None
    assert workbench.region("not a selection") is None


def test_a_studys_table_prints_each_kind_of_answer_as_it_reads(
) -> None:
    table = workbench.table_html(
        {
            "mean": 4.98964884,
            "yield": np.int32(1166),
            "lenient": True,
            "strict": False,
            "model": "<gaus & co>",
        }
    )
    assert "<th>mean</th><td>4.98965</td>" in table  # six significant figures
    assert "<th>yield</th><td>1166</td>" in table
    assert "<th>lenient</th><td>yes</td><td>" not in table  # one row per number
    assert "<td>yes</td>" in table and "<td>no</td>" in table
    assert "<td>&lt;gaus &amp; co&gt;</td>" in table  # a model's name is text, not markup


def _refusing() -> tuple[Any, ...]:
    """A gesture the engine refuses, as every study answers when it cannot be done."""
    raise UnsupportedFeatureError("nothing here")


def test_a_refusal_is_the_status_line_and_never_a_raised_callback() -> None:
    assert workbench.refused(UnsupportedFeatureError("no such study")) == (
        "refused: no such study"
    )
    assert workbench.attempt(lambda: (1, "ready"), "") == (1, "ready")
    assert workbench.attempt(_refusing, "") == ("", "refused: nothing here")


# -- the cut list and its flow -------------------------------------------------------------


def test_the_cut_list_says_which_cuts_are_kept_and_which_are_switched_on(
    viewer: TTreeViewer,
) -> None:
    viewer.enable("pt", False)
    listed = workbench.cuts_html(viewer)
    assert '<tr class="on"><th>mass</th><td>on</td><td><code>m &gt; 3.0</code></td>' in listed
    assert '<tr class="off"><th>pt</th><td>off</td><td><code>pt &gt; 10.0</code></td>' in listed
    assert workbench.enabled_names(viewer) == ["mass"]


def test_an_empty_cut_list_says_so_rather_than_showing_an_empty_table(study: Path) -> None:
    bare = TTreeViewer(open_root(str(study))["t"])
    assert "no cut kept yet" in workbench.cuts_html(bare)


def test_the_flow_draws_the_total_then_each_cut_cumulatively(viewer: TTreeViewer) -> None:
    flow = workbench.cutflow_figure(viewer)
    (bars,) = flow["data"]
    assert bars["type"] == "bar" and bars["x"] == ["total", "mass", "pt"]
    assert bars["y"][0] == viewer.entries == len(viewer)
    assert bars["y"][1:] == viewer.cascade().survivors
    assert flow["layout"]["yaxis"]["title"]["text"] == "entries passed"


def test_a_viewer_with_no_cut_switched_on_has_no_flow_to_draw(viewer: TTreeViewer) -> None:
    viewer.enable("mass", False).enable("pt", False)
    with pytest.raises(UnsupportedFeatureError, match="cut cascade shows the cuts kept"):
        workbench.cutflow_figure(viewer)


def test_the_menus_offer_the_kept_cuts_by_name(viewer: TTreeViewer) -> None:
    assert workbench.cut_options(viewer) == [
        {"label": "mass", "value": "mass"},
        {"label": "pt", "value": "pt"},
    ]


def test_a_studys_menus_offer_only_the_columns_a_histogram_can_hold(
    viewer: TTreeViewer,
) -> None:
    # The string and the jagged column are not one number per entry, so no histogram is made
    # of them and no menu offers them; the count beside a jagged column is one number.
    assert workbench.numeric(viewer) == ["m", "pt", "q", "nj"]


def test_a_cut_is_kept_under_the_name_typed_and_the_box_cleared(viewer: TTreeViewer) -> None:
    assert workbench.added_cut(viewer, "quality", "q >= 2") == "kept quality = q >= 2"
    assert viewer.named_cuts["quality"] == "q >= 2"
    # A cut kept with no name typed is named for its place, so it can still be found.
    assert workbench.added_cut(viewer, "", "q < 4") == "kept cut4 = q < 4"  # the fourth cut
    assert "cut4" in viewer.named_cuts


def test_a_cut_with_no_expression_is_refused_rather_than_kept_empty(
    viewer: TTreeViewer,
) -> None:
    with pytest.raises(UnsupportedFeatureError, match="cut box is empty"):
        workbench.added_cut(viewer, "empty", "  ")
    assert "empty" not in viewer.named_cuts


def test_the_checkboxes_switch_the_cuts_they_name(viewer: TTreeViewer) -> None:
    assert workbench.switched(viewer, ["pt"]) == "1 of 2 cuts switched on"
    assert viewer.named_cuts == {"pt": "pt > 10.0"}
    assert workbench.switched(viewer, None) == "0 of 2 cuts switched on"
    assert viewer.named_cuts == {}


def test_a_cut_is_removed_by_name(viewer: TTreeViewer) -> None:
    assert workbench.removed_cut(viewer, "pt") == "removed pt"
    assert [cut.name for cut in viewer.cuts] == ["mass"]
    with pytest.raises(UnsupportedFeatureError, match="no cut called 'gone' is kept"):
        workbench.removed_cut(viewer, "gone")


def test_a_cut_moves_one_place_at_a_time_and_stops_at_the_ends(viewer: TTreeViewer) -> None:
    assert workbench.moved_cut(viewer, "pt", -1) == "moved pt to place 1 of 2"
    assert [cut.name for cut in viewer.cuts] == ["pt", "mass"]
    # Down from the bottom is where it already is, and up from the top likewise.
    assert workbench.moved_cut(viewer, "mass", 1) == "moved mass to place 2 of 2"
    assert [cut.name for cut in viewer.cuts] == ["pt", "mass"]
    assert workbench.moved_cut(viewer, "pt", -1) == "moved pt to place 1 of 2"


def test_a_move_with_no_cut_chosen_is_refused_with_a_sentence(viewer: TTreeViewer) -> None:
    with pytest.raises(UnsupportedFeatureError, match="none is chosen in the list's menu"):
        workbench.removed_cut(viewer, None)
    with pytest.raises(UnsupportedFeatureError, match="no cut called 'gone' is kept, so there"):
        workbench.moved_cut(viewer, "gone", -1)


def test_one_function_answers_for_every_control_beside_the_cut_list(
    viewer: TTreeViewer,
) -> None:
    assert workbench.cut_list(viewer, "add-cut", "mass", "m > 3.0") == "kept mass = m > 3.0"
    assert workbench.cut_list(viewer, "cut-on", on=["mass", "pt"]) == "2 of 2 cuts switched on"
    assert workbench.cut_list(viewer, "move-up", chosen="mass") == "moved mass to place 1 of 2"
    assert workbench.cut_list(viewer, "move-down", chosen="mass") == "moved mass to place 2 of 2"
    assert workbench.cut_list(viewer, "remove-cut", chosen="pt") == "removed pt"
    assert workbench.cut_list(viewer, None).startswith("the cut list:")


# -- the export bar ------------------------------------------------------------------------


def test_the_macro_is_written_to_a_temporary_file_and_offered_as_a_download(
    viewer: TTreeViewer, tmp_path: Path,
) -> None:
    path = workbench.macro_file(viewer, tmp_path)
    assert path == str(tmp_path / "cuts.C")
    assert "void cuts(" in Path(path).read_text(encoding="utf-8")
    download, said = workbench.macro_download(viewer, lambda where: {"filename": where})
    assert Path(download["filename"]).name == "cuts.C"
    assert said == f"wrote the macro to {download['filename']}"
    # With no directory named, the macro lands in one of its own, never over a path typed.
    assert Path(workbench.macro_file(viewer)).parent != tmp_path


def test_the_pass_and_the_session_are_saved_where_the_box_says(
    viewer: TTreeViewer, tmp_path: Path,
) -> None:
    pass_path = tmp_path / "pass.root"
    session_path = tmp_path / "session.json"
    assert workbench.saved(viewer, "save-pass", str(pass_path), str(session_path)) == (
        f"wrote {pass_path}"
    )
    assert str(workbench.saved(viewer, "save-session", str(pass_path), str(session_path))) == (
        f"wrote {session_path}"
    )
    assert session_path.exists() and pass_path.exists()


def test_a_save_with_no_path_is_refused_rather_than_raised(viewer: TTreeViewer) -> None:
    with pytest.raises(UnsupportedFeatureError, match="that box is empty"):
        workbench.export_pass(viewer, "")
    with pytest.raises(UnsupportedFeatureError, match="that box is empty"):
        workbench.export_session(viewer, None)
    with pytest.raises(UnsupportedFeatureError, match="neither button was pressed"):
        workbench.saved(viewer, None, "pass.root", "session.json")


# -- the plots and the studies -------------------------------------------------------------


def test_the_plot_pane_draws_the_expression_with_a_horizontal_box_select(
    viewer: TTreeViewer,
) -> None:
    figure = studies.plot_figure(viewer, "m", *BINS)
    assert figure["data"]
    assert figure["layout"]["dragmode"] == "select"
    assert figure["layout"]["selectdirection"] == "h"
    # A preview is a look: only the Plot button records a step the export would replay.
    assert viewer.session.steps == []


def test_an_empty_expression_draws_nothing_at_all(viewer: TTreeViewer) -> None:
    assert studies.plot_figure(viewer, "   ") == {}


@pytest.mark.parametrize(("bins", "said"), [("none", "is not one"), ("2.5", "whole number")])
def test_a_binning_box_that_is_not_a_bin_count_is_refused(
    viewer: TTreeViewer, bins: str, said: str,
) -> None:
    with pytest.raises(UnsupportedFeatureError, match=said):
        studies.plot_figure(viewer, "m", bins)
    with pytest.raises(UnsupportedFeatureError, match="whole number of bins"):
        studies.plot_figure(viewer, "m", "0")


def test_a_peak_is_fitted_drawn_with_its_curve_and_shaded_where_it_looked(
    viewer: TTreeViewer,
) -> None:
    figure, table = studies.peak_panel(viewer, "m", "gaus", WINDOW, *BINS)
    # The histogram's own traces, then the fitted curve drawn over them as a line.
    assert {trace["type"] for trace in figure["data"]} == {"scatter"}
    assert len(figure["data"]) == 3
    assert figure["layout"]["shapes"][0]["x0"] == WINDOW[0]
    assert "<th>mean</th>" in table and "<th>chi2/ndf</th>" in table
    # The button was pressed on purpose, so a step was recorded for the export to replay.
    assert len(viewer.session.steps) == 1


def test_a_peak_fitted_over_the_whole_axis_shades_nothing(viewer: TTreeViewer) -> None:
    figure, table = studies.peak_panel(viewer, "m", "gaus", None, *BINS)
    assert "shapes" not in figure["layout"] or not figure["layout"]["shapes"]
    assert "<th>yield</th>" in table


def test_a_side_band_draws_its_background_over_the_window_it_counts(
    viewer: TTreeViewer,
) -> None:
    figure, table = studies.sideband_panel(viewer, "m", WINDOW, None, "expo", *BINS)
    assert len(figure["data"]) > 1  # the distribution, then the fitted background's graph
    assert figure["layout"]["shapes"][0]["x1"] == WINDOW[1]
    for name in ("observed", "expected", "signal"):
        assert f"<th>{name}</th>" in table


def test_a_side_band_with_no_region_selected_is_refused_with_a_sentence(
    viewer: TTreeViewer,
) -> None:
    with pytest.raises(UnsupportedFeatureError, match="drag across the plot"):
        studies.sideband_panel(viewer, "m", None, None, "expo", *BINS)
    with pytest.raises(UnsupportedFeatureError, match="drag across the plot"):
        studies.subtract_panel(viewer, "pt", "m", None, None, "expo", *BINS)


def test_a_subtraction_draws_what_is_left_and_reports_the_scale(viewer: TTreeViewer) -> None:
    figure, table = studies.subtract_panel(viewer, "pt", "m", WINDOW, None, "expo", *BINS)
    assert figure["data"] and "less" in figure["layout"]["title"]["text"]
    assert "<th>scale</th>" in table and "<th>target</th>" in table


def test_a_side_band_named_in_the_boxes_is_the_one_fitted(viewer: TTreeViewer) -> None:
    figure, _table = studies.sideband_panel(
        viewer, "m", WINDOW, studies.named_bands("0", "4.5"), "expo", *BINS
    )
    assert figure["data"]
    # The background was fitted to one band, so it is a different graph from the default's.
    assert viewer.session.steps[0].sidebands == ((0.0, 4.5),)


def test_half_a_named_side_band_is_refused_rather_than_guessed(viewer: TTreeViewer) -> None:
    assert studies.named_bands("", None) is None
    with pytest.raises(UnsupportedFeatureError, match="a side band is two numbers"):
        studies.named_bands("0", "")


def test_one_function_answers_for_the_three_study_buttons(viewer: TTreeViewer) -> None:
    figure, table, said = studies.studied(
        "fit-peak", viewer, "m", "gaus", "pt", WINDOW, *BINS
    )
    assert figure["data"] and "<th>sigma</th>" in table
    assert said == "fitted gaus to m over 4.5 to 5.5"
    _figure, _table, said = studies.studied("side-band", viewer, "m", "expo", "pt", WINDOW, *BINS)
    assert said == "side band of m in 4.5 to 5.5"
    _figure, _table, said = studies.studied(
        "subtract", viewer, "m", "expo", "pt", WINDOW, *BINS
    )
    assert said == "subtracted pt in the window under m"
    with pytest.raises(UnsupportedFeatureError, match="none of them was pressed"):
        studies.studied(None, viewer, "m", "gaus", "pt", WINDOW)


def test_a_study_pressed_over_the_whole_axis_says_so_without_a_range(
    viewer: TTreeViewer,
) -> None:
    _figure, _table, said = studies.studied("fit-peak", viewer, "m", "gaus", "pt", None, *BINS)
    assert said == "fitted gaus to m"


def test_the_model_menu_offers_the_numbered_sums_and_no_shared_one(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    """ROOT's unnumbered ``gaus+expo`` gives both terms the same p0..p2, so it is three
    parameters and no background of its own; only ``gaus(0)+expo(3)`` is a peak on a
    background, and it is the spelling the seed and the summary are written for."""
    assert workbench.MODELS == (
        "gaus", "gaus(0)+pol1(3)", "gaus(0)+pol2(3)", "gaus(0)+expo(3)", "crystalball",
        "landau",
    )
    page = treeviewer.serve(viewer).layout
    menu = [one["value"] for one in _control(page, "model").kwargs["options"]]
    assert menu == list(workbench.MODELS)


def test_the_page_fits_quietly_and_seeds_a_sum_from_the_menu(viewer: TTreeViewer) -> None:
    """A page fits on every click, so Minuit's banner stays off the server's console; and a
    numbered sum is fitted from the seed the engine reads off the histogram."""
    figure, table = studies.peak_panel(viewer, "m", "gaus(0)+pol2(3)", (3.0, 7.0), 150, 0.0,
                                       15.0)
    assert figure["data"]
    step = viewer.session.steps[-1]
    assert isinstance(step, PeakStep) and step.initial is not None
    assert step.option == studies.FIT_OPTION == "L R Q"
    assert "<th>mean</th>" in table and "<th>p3</th>" in table  # the term, then the rest


# -- the comparison ------------------------------------------------------------------------


def test_the_comparison_draws_every_branch_before_and_after_most_sculpted_first(
    viewer: TTreeViewer,
) -> None:
    figure = studies.compare_figure(viewer)
    titles = [one["text"] for one in figure["layout"]["annotations"] if one.get("text")]
    distances = [float(one.rsplit("d=", 1)[1]) for one in titles]
    assert distances == sorted(distances, reverse=True)  # most sculpted first
    assert {one.rsplit(" d=", 1)[0] for one in titles} == set(workbench.numeric(viewer))
    assert len(figure["data"]) == 2 * len(workbench.numeric(viewer))
    assert figure["layout"]["dragmode"] == "select"


def test_a_comparison_draws_at_most_two_rows_of_twelve_tiles(wide: Path) -> None:
    made = TTreeViewer(open_root(str(wide))["t"]).add_cut("c0", "c0 > 0")
    figure = studies.compare_figure(made)
    titles = [one["text"] for one in figure["layout"]["annotations"] if one.get("text")]
    assert titles[0].startswith("c0 d=")
    assert len(titles) == 15 and studies.MAX_COLUMNS == 12  # fifteen tiles, two rows of twelve
    assert len(figure["data"]) == 2 * 15
    # Twelve tiles across and fifteen columns is two rows: the grid has twenty-four axes and
    # no twenty-fifth, whatever a reader of the titles alone would take the count for.
    assert "yaxis24" in figure["layout"] and "yaxis25" not in figure["layout"]


def test_a_tree_with_no_numeric_column_has_nothing_to_compare(tmp_path: Path) -> None:
    path = tmp_path / "words.root"
    with create(str(path)) as held:
        held["t"] = {"s": np.array(["a", "b", "c"])}
    with pytest.raises(UnsupportedFeatureError, match="a column of one number per entry"):
        studies.compare_figure(TTreeViewer(open_root(str(path))["t"]))


def test_n_minus_one_draws_under_every_cut_but_the_one_chosen(viewer: TTreeViewer) -> None:
    figure = studies.n_minus_one_figure(viewer, "mass", "m", *BINS)
    assert figure["data"] and figure["layout"]["selectdirection"] == "h"
    assert viewer.session.steps == []  # a look, recorded as nothing


def test_n_minus_one_needs_both_a_cut_and_an_expression(viewer: TTreeViewer) -> None:
    with pytest.raises(UnsupportedFeatureError, match="no cut is chosen"):
        studies.n_minus_one_figure(viewer, "", "m")
    with pytest.raises(UnsupportedFeatureError, match="no expression is typed"):
        studies.n_minus_one_figure(viewer, "mass", " ")


# -- the page: the callbacks over the fake Dash --------------------------------------------


def _page(viewer: TTreeViewer) -> TTreeViewer:
    """Serve a viewer's page and hand it back: the callbacks are what is under test."""
    treeviewer.serve(viewer)
    return viewer


def _entries(figure: dict[str, Any]) -> float:
    """The entries a plot holds: its bin contents added up.

    A figure is handed to a page as JSON, where plotly keeps a numeric array base64-encoded
    in ``bdata`` rather than as a list, so the contents are decoded from it here instead of
    read off.
    """
    held = figure["data"][0]["y"]
    values = np.frombuffer(base64.b64decode(held["bdata"]), dtype=held["dtype"])
    return float(np.sum(values))


def _rows(grid: str) -> int:
    """How many entries a page of the grid shows: one ``<tr>`` each, the header aside."""
    return grid.count("<tr>") - 1


def _control(component: Any, wanted: str) -> Any:
    """The component holding one id, found by walking the page the way ``_shown`` walks it."""
    if getattr(component, "kwargs", {}).get("id") == wanted:
        return component
    children = getattr(component, "children", None)
    for child in children if isinstance(children, list) else [children]:
        if child is not None and hasattr(child, "kwargs"):
            found = _control(child, wanted)
            if found is not None:
                return found
    return None


def test_the_page_keeps_the_selection_and_the_scratch_in_stores(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    """The stores are the page's memory of what everything is drawn under, and the cut box
    is debounced: one draw per pause in the typing, not one per letter."""
    page = treeviewer.serve(viewer).layout
    assert _control(page, "selection").kwargs["data"] == viewer.cut
    assert viewer.cut == "(m > 3.0) && (pt > 10.0)"
    assert _control(page, "scratch").kwargs["data"] == viewer.scratch == ""
    assert _control(page, "cut").kwargs["debounce"] is True


def test_switching_a_kept_cut_off_redraws_the_picture_and_the_grid_count(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    """A cut switched off is the page's own gesture — no button is pressed — and the picture
    and the count both have to answer it, or the page shows a selection it is not using."""
    _page(viewer)
    edited = _callback("cuts", "cutflow", "cut-pick", "cut-on", "cut", "selection",
                       "status-cuts")
    draw = _callback("plot", "status-plot")
    paged = _callback("grid", "count", "page")
    fake_dash.ctx.triggered_id = "cut-on"
    both = edited(None, None, None, None, ["mass", "pt"], "", "", "mass")[5]
    assert both == "(m > 3.0) && (pt > 10.0)"
    drawn = draw("m", "200", "0", "20", None, both)[0]
    rows = _rows(paged(None, None, both, 0)[0])
    without = edited(None, None, None, None, ["pt"], "", "", "mass")[5]
    assert without == "pt > 10.0"
    # The cut that was switched off was keeping entries out of both the picture and the rows.
    assert _entries(draw("m", "200", "0", "20", None, without)[0]) > _entries(drawn)
    assert _rows(paged(None, None, without, 0)[0]) > rows
    assert paged(None, None, without, 0)[1].endswith(", cut 'pt > 10.0'")


def test_typing_a_scratch_cut_redraws_the_picture_and_the_grid_count(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    """The cut box is the other road to the same answer: a cut being tried, before it is kept
    under a name, is part of the selection everything is drawn under."""
    _page(viewer)
    typed = _callback("scratch")
    edited = _callback("cuts", "cutflow", "cut-pick", "cut-on", "cut", "selection",
                       "status-cuts")
    draw = _callback("plot", "status-plot")
    paged = _callback("grid", "count", "page")
    live = viewer.cut
    drawn = draw("m", "200", "0", "20", None, live)[0]
    rows = _rows(paged(None, None, live, 0)[0])
    assert typed(None) == ""  # an empty box tries nothing
    scratch = typed("q >= 3")
    fake_dash.ctx.triggered_id = "scratch"
    selection = edited(None, None, None, None, ["mass", "pt"], scratch, "", "mass")[5]
    assert selection == f"{live} && (q >= 3)"
    assert _entries(draw("m", "200", "0", "20", None, selection)[0]) < _entries(drawn)
    assert _rows(paged(None, None, selection, 0)[0]) < rows
    assert paged(None, None, selection, 0)[1].endswith(f", cut {selection!r}")
    assert viewer.session.steps == []  # a look at a cut is not a step the macro replays




def test_the_plot_pane_redraws_and_reports_what_it_drew(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    _page(viewer)
    redraw = _callback("plot", "status-plot")
    figure, said = redraw("m", "200", "0", "20", None, viewer.cut)
    assert figure["data"] and said == "plotted m under (m > 3.0) && (pt > 10.0)"
    assert viewer.session.steps == []  # typing in the boxes is a look, not a step
    figure, said = redraw("m", "no bins", "", "", None, viewer.cut)
    assert figure == {} and said.startswith("refused: a binning box holds a number")


def test_the_plot_button_draws_the_same_picture_and_records_the_step(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    _page(viewer)
    fake_dash.ctx.triggered_id = "record-plot"
    figure, said = _callback("plot", "status-plot")("m", "200", "0", "20", 1, viewer.cut)
    assert figure["data"]
    assert said == "plotted m under (m > 3.0) && (pt > 10.0), recorded for the export"
    assert len(viewer.session.steps) == 1  # the macro will replay this plot


def test_the_region_a_drag_covers_is_kept_beside_the_plot(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    _page(viewer)
    region, said = _callback("region", "region-text")({"range": {"x": [4.5, 5.5]}})
    assert region == [4.5, 5.5] and said == "selected 4.5 to 5.5"
    assert _callback("region", "region-text")(None) == (None, workbench.NO_REGION)


def _edited(viewer: TTreeViewer) -> Any:
    """The cut list's one callback, found by the seven outputs it writes."""
    _page(viewer)
    return _callback("cuts", "cutflow", "cut-pick", "cut-on", "cut", "selection", "status-cuts")


def test_the_cut_list_leaves_the_page_together_whichever_control_fired(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    """The list, the flow, both menus, the box and the selection leave in one answer, so they
    can never disagree about what is kept — and the selection is what the plot redraws under."""
    edited = _edited(viewer)
    fake_dash.ctx.triggered_id = None
    viewer.scratch = "q >= 2"
    listed, flow, _options, _on, cut_box, selection, said = edited(
        None, None, None, None, [], "q >= 2", "mass", "mass"
    )
    # Nothing fired: the page shows what it already shows, and the box keeps what was typed.
    assert "mass" in listed and flow["data"] and cut_box == "q >= 2" and said == "ready"
    assert selection == "(m > 3.0) && (pt > 10.0) && (q >= 2)"  # the live cut, as recorded
    assert viewer.session.steps == []  # a look at the list is not a step the macro replays


def test_a_cut_kept_from_the_box_clears_the_box_and_joins_the_selection(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    edited = _edited(viewer)
    fake_dash.ctx.triggered_id = "add-cut"
    listed, _flow, options, on_options, cut_box, selection, said = edited(
        None, None, None, None, ["mass", "pt"], "m > 4.5", "tight", "mass"
    )
    assert said == "kept tight = m > 4.5" and "tight" in listed
    assert cut_box == ""  # the box clears: what it held has been kept
    assert selection == "(m > 3.0) && (pt > 10.0) && (m > 4.5)"
    assert [one["value"] for one in options] == ["mass", "pt", "tight"]
    assert [one["value"] for one in on_options] == ["mass", "pt", "tight"]


def test_a_cut_switched_off_or_removed_leaves_the_selection_agreeing(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    edited = _edited(viewer)
    fake_dash.ctx.triggered_id = "remove-cut"
    listed, _flow, _options, _on, _box, selection, said = edited(
        None, None, None, None, [], "", "", "gone"
    )
    assert said.startswith("refused: no cut called 'gone' is kept")
    assert "mass" in listed  # the page still shows the list it had
    assert selection == "(m > 3.0) && (pt > 10.0)"  # refused: nothing changed, not nothing shown

    fake_dash.ctx.triggered_id = "cut-on"
    _listed, _flow, _options, _on, _box, selection, said = edited(
        None, None, None, None, ["pt"], "", "", "mass"
    )
    assert said == "1 of 2 cuts switched on"
    assert selection == "pt > 10.0"  # a cut switched off leaves the selection at once

    fake_dash.ctx.triggered_id = "remove-cut"
    listed, _flow, _options, _on, _box, selection, said = edited(
        None, None, None, None, [], "", "", "pt"
    )
    assert said == "removed pt" and "pt" not in listed
    assert selection == ""  # the last cut switched on is gone, so nothing is selected


def test_each_study_button_draws_in_the_one_panel_the_page_has(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    _page(viewer)
    studied = _callback("study", "study-table", "status-study")
    assert studied(None, None, None, "m", "gaus", "pt", None, "", "", "", "", "") == (
        {}, "", "ready"
    )

    fake_dash.ctx.triggered_id = "fit-peak"
    figure, table, said = studied(
        1, None, None, "m", "gaus", "pt", [4.5, 5.5], "200", "0", "20", "", ""
    )
    assert figure["data"] and "<th>mean</th>" in table
    assert said == "fitted gaus to m over 4.5 to 5.5"

    fake_dash.ctx.triggered_id = "side-band"
    figure, table, said = studied(None, 1, None, "m", "expo", "pt", None, "", "", "", "", "")
    assert figure == {} and table == "" and said.startswith("refused: a side-band study reads")

    fake_dash.ctx.triggered_id = "subtract"
    figure, _table, said = studied(
        None, None, 1, "m", "expo", "pt", [4.5, 5.5], "200", "0", "20", "0", "4.5"
    )
    assert figure["data"] and said == "subtracted pt in the window under m"


def test_the_comparison_button_draws_the_multiples_and_n_minus_one(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    _page(viewer)
    compared = _callback("compare", "nminus", "status-compare")
    assert compared(None, "mass", "m") == ({}, {}, "ready")
    figure, n_minus_one, said = compared(1, "mass", "m")
    assert figure["data"] and n_minus_one["data"]
    assert said == "compared every numeric column; N-1 for mass"
    # No cut chosen: N-1 refuses, and the comparison the reader pressed for is still drawn.
    figure, n_minus_one, said = compared(1, None, "m")
    assert figure["data"] and n_minus_one == {}
    assert said.startswith("refused: N-1 draws a column under every switched-on cut except one")


def test_the_grid_moves_one_page_and_stops_at_the_last_one(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    _page(viewer)
    paged = _callback("grid", "count", "page")
    fake_dash.ctx.triggered_id = None
    grid, count, page = paged(None, None, viewer.cut, 0)
    assert "<td>" in grid and "rows 0-50 of 1200 entries" in count and page == 0
    assert count.endswith(", cut '(m > 3.0) && (pt > 10.0)'")
    fake_dash.ctx.triggered_id = "page-next"
    _grid, count, page = paged(None, 1, viewer.cut, 0)
    assert page == 50 and "rows 50-100" in count
    fake_dash.ctx.triggered_id = "page-back"
    _grid, _count, page = paged(1, None, viewer.cut, 50)
    assert page == 0
    fake_dash.ctx.triggered_id = "page-next"
    _grid, count, page = paged(None, 1, viewer.cut, 1150)
    assert page == 1150 and "rows 1150-1200" in count  # the last page is the last full one


def test_the_export_bar_writes_the_macro_the_pass_and_the_session(
    fake_dash: Any, viewer: TTreeViewer, tmp_path: Path,
) -> None:
    _page(viewer)
    download = _callback("download", "status-download")
    assert download(None) == (None, "ready")
    sent, said = download(1)
    assert Path(sent["filename"]).name == "cuts.C" and said.startswith("wrote the macro to ")

    keep = _callback("status")
    assert keep(None, None, "", "") == "ready"
    fake_dash.ctx.triggered_id = "save-pass"
    said = keep(1, None, str(tmp_path / "pass.root"), "")
    assert said == f"wrote {tmp_path / 'pass.root'}"
    fake_dash.ctx.triggered_id = "save-session"
    said = keep(None, 1, "", str(tmp_path / "session.json"))
    assert said == f"wrote {tmp_path / 'session.json'}"
    fake_dash.ctx.triggered_id = "save-pass"
    assert keep(1, None, "", "") == workbench.refused(UnsupportedFeatureError(workbench.NO_PATH))


def _shown(component: Any) -> set[str]:
    """Every id on a page: each fake component kept what it was given, children and all."""
    found = getattr(component, "kwargs", {}).get("id")
    here = {found} if isinstance(found, str) else set()
    children = getattr(component, "children", None)
    for child in children if isinstance(children, list) else [children]:
        if child is not None and hasattr(child, "kwargs"):
            here |= _shown(child)
    return here


def test_every_control_a_callback_reads_is_one_the_page_shows(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    """Dash refuses a page that reads a component it never showed, and a callback with no
    control could never fire: the two lists are the same list, in both directions."""
    app = treeviewer.serve(viewer)
    shown = _shown(app.layout)
    wired = {end[1] for wired, _ in _FakeDash.callbacks for end in wired}
    assert shown == wired


def test_no_two_callbacks_write_the_same_thing_on_the_page(
    fake_dash: Any, viewer: TTreeViewer,
) -> None:
    """Dash refuses one output written by two callbacks, and a page with a status line per
    pane is where that is easiest to do by accident."""
    treeviewer.serve(viewer)
    written = [end[1:] for wired, _ in _FakeDash.callbacks for end in wired if end[0] == "out"]
    assert len(written) == len(set(written))


def test_paging_one_window_never_runs_past_the_last_page() -> None:
    assert treeviewer.page_around(0, None, 1, 120) == 50
    assert treeviewer.page_around(0, 1, None, 120) == 0
    assert treeviewer.page_around(50, 1, 1, 120) == 50
    assert treeviewer.page_around(100, None, 1, 120) == 70
    assert treeviewer.page_around(0, None, 1, 6) == 0  # six rows are one page


def test_the_page_opens_on_the_first_cut_or_on_nothing(study: Path) -> None:
    bare = TTreeViewer(open_root(str(study))["t"])
    assert treeviewer._picked(bare) is None
    bare.add_cut("mass", "m > 3.0").add_cut("pt", "pt > 10.0")
    assert treeviewer._picked(bare) == "mass"
