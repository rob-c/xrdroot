"""The viewer as a workbench: an ordered list of switchable cuts, studies that record what
they did, the most-sculpted column found in one gesture, and the pass saved as a tree.

Each study is held to the data it was made of, not to its own output: the peak's mean,
sigma and yield are the ones the fixture was generated with, the side band's observed
count is the count in the window, and the saved pass is read back out of the file it
wrote. Every gesture is also held to the step it recorded, because the steps are the only
input the exported macro has.
"""

from __future__ import annotations

import pathlib
from typing import Any, ClassVar

import numpy as np
import pytest

from xrdroot import create, open_root, treeview
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.hist import Histogram
from xrdroot.treeview import DEFAULT_BINS, Binning, TTreeViewer
from xrdroot.viewsession import NamedCut, PeakStep, PlotStep, SaveStep, SidebandStep, SubtractStep

ENTRY = np.arange(100)
WINDOW = (4.5, 5.5)


@pytest.fixture(scope="module")
def grid(tmp_path_factory) -> str:
    """go-hep's tree in a file, so a pass can be saved from it and the session reopened."""
    path = tmp_path_factory.mktemp("workbench") / "tree.root"
    with create(str(path)) as f:
        f["tree"] = {
            "x": ENTRY.astype(np.float64),
            "y": -ENTRY.astype(np.float64),
            "n": ENTRY.astype(np.int32),
            "ok": ENTRY % 2 == 0,
        }
    return str(path)


@pytest.fixture
def viewer(grid) -> TTreeViewer:
    """A viewer over the grid's tree, fresh per test so a cut cannot leak between them."""
    return TTreeViewer(open_root(grid)["tree"])


@pytest.fixture(scope="module")
def study(tmp_path_factory) -> tuple[str, np.ndarray, np.ndarray]:
    """A peak of 900 on a falling background, and a clean peak column beside them.

    The clean column is all peak, so a fit of it has an answer the fixture knows: 4900
    entries, mean 5, sigma 0.3. ``m`` carries the background as well, which is what the
    side band and the subtraction are made of.
    """
    rng = np.random.default_rng(5)
    background = 1.0 + rng.exponential(2.0, 4000)
    peak = rng.normal(5.0, 0.3, 900)
    count = 4900
    path = tmp_path_factory.mktemp("studies") / "study.root"
    with create(str(path)) as f:
        f["t"] = {
            "m": np.concatenate([background, peak]),
            "p": rng.normal(5.0, 0.3, count),
            "pt": rng.exponential(20.0, count),
            "n": rng.integers(0, 5, count),
            "name": np.array(["a", "b"] * (count // 2)),
        }
    return str(path), background, peak


@pytest.fixture
def bench(study) -> TTreeViewer:
    """A viewer over the study's tree, fresh per test."""
    path, _background, _peak = study
    return TTreeViewer(open_root(path)["t"])


class _Jagged:
    """A branch of one array per entry, which no histogram can be made of."""

    is_jagged = True


class _Arrays:
    """A tree whose only column is jagged, and which names no file, as one built in memory."""

    name = "memory"
    num_entries = 2
    branches: ClassVar[dict[str, Any]] = {"v": _Jagged()}
    unreadable: ClassVar[dict[str, str]] = {}

    def arrays(self, *arguments: Any, **given: Any) -> dict[str, Any]:
        return {"v": np.array([1.0, 2.0])}

    def readable(self) -> list[str]:
        return ["v"]

    def groups(self) -> list[str]:
        return []

    def typenames(self) -> dict[str, str]:
        return {"v": "float32"}


# -- the cuts: an ordered list that is switched on and off ---------------------------


def test_a_cut_kept_by_name_is_the_selection_everything_answers_to(viewer):
    assert viewer.cuts == [] and viewer.cut == "" and viewer.named_cuts == {}
    assert viewer.add_cut("tight", "n > 50") is viewer
    assert [one.name for one in viewer.cuts] == ["tight"]
    assert viewer.cut == "n > 50" and viewer.named_cuts == {"tight": "n > 50"}
    assert next(iter(viewer[0:100]["n"])) == 51  # the grid answers to it too


def test_several_cuts_kept_are_one_selection_joined_in_the_order_kept(viewer):
    viewer.add_cut("tight", "n > 50").add_cut("even", "n % 2 == 0")
    assert viewer.cut == "(n > 50) && (n % 2 == 0)"
    assert list(viewer.named_cuts) == ["tight", "even"]
    assert len(viewer[0:100]["n"]) == 24  # 52 up to 98, every second one


def test_the_scratch_is_the_cut_being_tried_and_is_cleared_when_it_is_kept(viewer):
    viewer.cut = "n > 10"
    assert viewer.scratch == "n > 10" and viewer.cut == "n > 10"
    viewer.add_cut("ten")  # kept from the cut box, with no expression of its own
    assert viewer.scratch == "" and viewer.cut == "n > 10"
    assert viewer.named_cuts == {"ten": "n > 10"}


def test_a_cut_switched_off_leaves_the_selection_but_keeps_its_place(viewer):
    viewer.add_cut("a", "n > 10").add_cut("b", "n < 90")
    assert viewer.enable("a", False) is viewer
    assert viewer.cut == "n < 90" and viewer.named_cuts == {"b": "n < 90"}
    assert [(one.name, one.enabled) for one in viewer.cuts] == [("a", False), ("b", True)]
    viewer.enable("a")
    assert viewer.cut == "(n > 10) && (n < 90)"
    assert len(viewer[0:100]["n"]) == 79  # 11 up to 89


def test_a_cut_kept_again_by_name_is_replaced_where_it_stands(viewer):
    viewer.add_cut("a", "n > 10").add_cut("b", "n < 90")
    viewer.add_cut("a", "n > 20")
    assert [one.name for one in viewer.cuts] == ["a", "b"]
    assert viewer.cut == "(n > 20) && (n < 90)"
    assert next(iter(viewer[0:100]["n"])) == 21


def test_a_cut_can_be_removed_and_moved_in_the_order_the_flow_reads_in(viewer):
    viewer.add_cut("a", "n > 10").add_cut("b", "n < 90").add_cut("c", "n % 2 == 0")
    assert viewer.remove("b") is viewer
    assert [one.name for one in viewer.cuts] == ["a", "c"]
    assert viewer.move("c", 0) is viewer
    assert [one.name for one in viewer.cuts] == ["c", "a"]
    assert viewer.cut == "(n % 2 == 0) && (n > 10)"


_QUESTIONS = {
    "enable": lambda viewer: viewer.enable("loose"),
    "remove": lambda viewer: viewer.remove("loose"),
    "move": lambda viewer: viewer.move("loose", 0),
    "n_minus_one": lambda viewer: viewer.n_minus_one("loose", "x"),
}


@pytest.mark.parametrize("question", sorted(_QUESTIONS))
def test_a_cut_name_never_kept_is_refused_naming_the_cuts_that_were(viewer, question):
    viewer.add_cut("tight", "n > 50")
    with pytest.raises(UnsupportedFeatureError, match="no cut called 'loose' is kept"):
        _QUESTIONS[question](viewer)


def test_a_cut_name_never_kept_is_refused_differently_when_there_are_none(viewer):
    with pytest.raises(UnsupportedFeatureError, match="none yet, which add_cut"):
        viewer.remove("loose")


def test_the_cuts_that_are_on_are_a_read_only_mapping(viewer):
    viewer.add_cut("tight", "n > 50")
    with pytest.raises(AttributeError):
        viewer.named_cuts = {}  # type: ignore[misc]


def test_the_cascade_walks_the_cuts_that_are_on_in_the_order_kept(viewer):
    viewer.add_cut("big", "x > 50").add_cut("even", "n % 2 == 0")
    viewer.enable("big", False)
    flow = viewer.cascade()
    assert [name for name, _ in flow.cuts] == ["even"]
    assert flow.survivors == [50] and flow.total == 100
    viewer.enable("big")
    assert viewer.cascade().survivors == [49, 24]  # cumulative: x > 50, then even too


def test_n_minus_one_draws_everything_but_the_cut_it_names(viewer):
    viewer.add_cut("big", "n > 10").add_cut("odd", "n % 2 == 1")
    assert viewer.n_minus_one("big", "x").selected == 50  # odd alone
    assert viewer.n_minus_one("odd", "x").selected == 89  # big alone
    assert viewer.plot("x", record=False).selected == 45  # both, which is the live cut
    viewer.cut = "n < 95"
    assert viewer.n_minus_one("odd", "x").selected == 84  # the scratch applies too
    assert viewer.session.steps[-1].cut == "(n > 10) && (n < 95)"
    kept = len(viewer.session.steps)
    viewer.n_minus_one("odd", "x", record=False)
    assert len(viewer.session.steps) == kept


# -- the recordings: every study is a step a macro can replay ------------------------


def test_a_plot_records_the_binning_its_own_axis_chose(bench):
    drawn = bench.plot("m")
    step = bench.session.steps[-1]
    assert isinstance(step, PlotStep) and step.expression == "m" and step.cut == ""
    assert Binning(step.bins, step.low, step.high) == Binning(
        drawn.axes[0].nbins, drawn.axes[0].low, drawn.axes[0].high
    )
    assert step.bins == DEFAULT_BINS  # a draw told nothing takes ROOT's own count


def test_a_plot_records_the_binning_it_was_given_and_the_selection_it_was_under(bench):
    bench.add_cut("low", "pt > 20")
    bench.plot("m", bins=50, low=1.0, high=11.0)
    step = bench.session.steps[-1]
    assert (step.bins, step.low, step.high) == (50, 1.0, 11.0)
    assert step.cut == "pt > 20"
    assert bench.plot("m", cut="pt > 100").selected < bench.plot("m").selected


def test_a_gesture_asked_not_to_record_leaves_the_session_alone(bench):
    before = len(bench.session.steps)
    bench.plot("m", record=False)
    bench.plot("pt:m", option="AP", record=False)  # a scatter books no binning at all
    bench.distributions()  # a look-around, as a comparison is
    bench.fit("p", "gaus", fit_range=(3.5, 6.5), record=False)
    bench.sideband("m", WINDOW, record=False)
    assert len(bench.session.steps) == before


def test_a_scatter_or_a_two_dimensional_draw_is_a_look_not_a_step(bench):
    assert bench.plot("pt:m", option="AP").selected == 4900  # a graph books no binning
    assert bench.plot("pt:m").axes[0].nbins  # a 2-D histogram books two axes, not one
    assert bench.session.steps == []


def test_half_a_binning_is_refused_and_a_whole_one_is_taken(viewer):
    with pytest.raises(UnsupportedFeatureError, match="only one end is here"):
        viewer.plot("x", low=1.0)
    assert viewer.plot("x", bins=10).axes[0].nbins == 10
    assert viewer.plot("x", low=0.0, high=10.0).axes[0].nbins == DEFAULT_BINS


def test_a_peak_fit_records_what_it_was_made_with_and_what_it_found(bench):
    fit = bench.fit("p", "gaus", fit_range=(3.5, 6.5), bins=60, low=3.0, high=7.0)
    step = bench.session.steps[-1]
    assert isinstance(step, PeakStep)
    assert (step.expression, step.model, step.option) == ("p", "gaus", "L R")
    assert (step.bins, step.low, step.high) == (60, 3.0, 7.0)
    assert step.fit_range == (3.5, 6.5)
    assert step.parameters[1] == pytest.approx(float(fit.parameters[1]))
    assert step.errors[2] == pytest.approx(float(fit.result.errors[2]))
    assert step.chi2 == pytest.approx(fit.result.chi2) and step.ndf == fit.result.ndf
    assert not [one for one in bench.session.steps if one.kind == "plot"]  # a fit is no plot


def test_a_fit_with_no_range_covers_the_histograms_own_axis(bench):
    fit = bench.fit("p", "gaus")
    step = bench.session.steps[-1]
    assert step.fit_range is None  # no range asked for, so the whole axis: same thing
    assert fit.result.valid and float(fit.parameters[1]) == pytest.approx(5.0, abs=0.05)


def test_a_gaussian_fits_summary_names_the_peaks_own_numbers(bench):
    answered = bench.fit("p", "gaus", fit_range=(3.5, 6.5), record=False).summary()
    assert set(answered) == {"mean", "sigma", "yield", "chi2", "ndf", "chi2/ndf"}
    assert answered["mean"] == pytest.approx(5.0, abs=0.02)
    assert answered["sigma"] == pytest.approx(0.3, abs=0.02)
    assert answered["yield"] == pytest.approx(4900, rel=0.02)  # every entry is in the peak
    assert answered["chi2/ndf"] == pytest.approx(answered["chi2"] / answered["ndf"])


def test_a_normalised_gaussian_fits_summary_finds_the_same_yield(bench):
    answered = bench.fit("p", "gausn", fit_range=(3.5, 6.5), record=False).summary()
    assert answered["yield"] == pytest.approx(4900, rel=0.02)  # one spelling of the area


def test_another_models_summary_is_its_parameters_by_name(bench):
    answered = bench.fit("p", "pol1", fit_range=(3.5, 6.5), record=False).summary()
    assert set(answered) == {"p0", "p1", "chi2", "ndf", "chi2/ndf"}
    assert "mean" not in answered and "yield" not in answered


def test_a_fit_with_no_degrees_of_freedom_left_reports_no_ratio():
    """A fit with as many parameters as points has no ndf to divide by, and says so
    rather than dividing by nothing."""

    class _Result:
        parameter_names = ("p0",)
        parameters = (1.0,)
        chi2 = 2.0
        ndf = 0

    from xrdroot.treeview import PeakFit

    answered = PeakFit(None, _Result(), None).summary()
    assert answered == {"p0": 1.0, "chi2": 2.0, "ndf": 0.0}


def test_a_sideband_records_what_it_observed_and_what_it_expected(bench, study):
    _path, background, peak = study
    made = bench.sideband("m", WINDOW, "expo", span=(1.0, 12.0), bins=110)
    true_background = int(((background >= WINDOW[0]) & (background < WINDOW[1])).sum())
    true_peak = int(((peak >= WINDOW[0]) & (peak < WINDOW[1])).sum())
    assert made.observed == float(true_background + true_peak)
    # the peak's own tails leak into the side bands and pull the fitted slope a little:
    # the method's honest systematic, and the reason for a tolerance and not equality.
    assert made.expected == pytest.approx(true_background, rel=0.2)
    assert made.signal == pytest.approx(true_peak, rel=0.1)
    step = bench.session.steps[-1]
    assert isinstance(step, SidebandStep) and step.sidebands is None
    assert (step.bins, step.low, step.high) == (110, 1.0, 12.0) and step.window == WINDOW
    assert (step.observed, step.expected) == (made.observed, made.expected)


def test_a_sideband_fits_the_side_bands_it_is_given_and_no_window_bins(bench, study):
    _path, background, _peak = study
    bands = [(1.0, 4.0), (6.0, 12.0)]
    made = bench.sideband("m", WINDOW, "expo", bins=110, low=1.0, high=12.0, sidebands=bands)
    in_window = int(((background >= WINDOW[0]) & (background < WINDOW[1])).sum())
    assert made.expected == pytest.approx(in_window, rel=0.25)
    assert bench.session.steps[-1].sidebands == ((1.0, 4.0), (6.0, 12.0))


def test_the_range_of_a_sideband_may_be_spelled_span_or_low_and_high(bench):
    by_span = bench.sideband("m", WINDOW, "expo", span=(1.0, 12.0), bins=110, record=False)
    by_ends = bench.sideband("m", WINDOW, "expo", low=1.0, high=12.0, bins=110, record=False)
    assert by_ends.expected == pytest.approx(by_span.expected, rel=0.01)
    with pytest.raises(UnsupportedFeatureError, match="once as span and once as low and high"):
        bench.sideband("m", WINDOW, "expo", span=(1.0, 12.0), low=1.0, high=12.0)


def test_side_bands_with_no_bin_in_them_are_refused(bench):
    with pytest.raises(UnsupportedFeatureError, match="no bin of m lies in the side bands"):
        bench.sideband("m", (1.0, 12.0), "expo", bins=110, low=1.0, high=12.0)
    with pytest.raises(UnsupportedFeatureError, match="no bin of m lies in the side bands"):
        bench.subtract("p", "m", WINDOW, sidebands=[(50.0, 60.0)], bins=110)


def test_a_subtraction_takes_the_side_bands_off_the_window_bin_by_bin(bench):
    made = bench.subtract("p", "m", WINDOW, bins=110, low=1.0, high=12.0, target_bins=50,
                          target_low=3.0, target_high=7.0)
    assert made.histogram.values() == pytest.approx(
        made.signal_region.values() - made.scale * made.sideband_region.values()
    )
    width = (7.0 - 3.0) / 50
    assert made.signal_region.axes[0].nbins == 50 == made.sideband_region.axes[0].nbins
    assert made.signal_region.axes[0].low == pytest.approx(3.0)
    assert width == pytest.approx(made.signal_region.axes[0].edges()[1] - 3.0)
    # the scale is what the fitted background says the window holds over the side bands
    assert 0.0 < made.scale < 1.0
    step = bench.session.steps[-1]
    assert isinstance(step, SubtractStep) and step.scale == made.scale
    assert (step.target, step.expression) == ("p", "m")
    assert (step.target_bins, step.target_low, step.target_high) == (50, 3.0, 7.0)


def test_a_subtraction_cuts_the_window_and_side_bands_on_the_mass_not_the_target(bench, study):
    # The window and side bands are regions of the fitted expression; the target is only
    # histogrammed inside them, so each region's count is the mass's count there.
    _path, background, peak = study
    mass = np.concatenate([background, peak])
    made = bench.subtract("pt", "m", WINDOW, sidebands=[(1.0, 3.0), (7.0, 12.0)], bins=110,
                          low=1.0, high=12.0, target_bins=40, target_low=0.0,
                          target_high=1e6, record=False)
    in_window = int(((mass >= WINDOW[0]) & (mass < WINDOW[1])).sum())
    in_sides = int((((mass >= 1.0) & (mass < 3.0)) | ((mass >= 7.0) & (mass < 12.0))).sum())
    assert made.signal_region.values().sum() == in_window
    assert made.sideband_region.values().sum() == in_sides


def test_a_subtraction_bins_its_target_over_the_targets_own_values(bench):
    made = bench.subtract("p", "m", WINDOW, bins=110, low=1.0, high=12.0, record=False)
    axis = made.signal_region.axes[0]
    assert axis.nbins == DEFAULT_BINS  # no target binning was asked for
    assert axis.low < 5.0 < axis.high  # and the target's own span was found instead
    assert bench.session.steps == []


def test_a_comparison_puts_the_column_the_cut_sculpted_first(bench):
    sculpted = bench.compare(cut="pt > 20")
    assert list(sculpted) == ["pt", "p", "n", "m"]  # pt is what the cut was made of
    assert sculpted["pt"].distance > 0.5 and sculpted["m"].distance < 0.05
    assert all(
        np.array_equal(found.before.axes[0].edges(), found.after.axes[0].edges())
        for found in sculpted.values()
    )  # one binning for the before and the after of every column
    assert all(
        float(found.after.values().sum()) < float(found.before.values().sum())
        for found in sculpted.values()
    )


def test_a_comparison_can_baseline_on_a_cut_and_narrow_the_columns(bench):
    narrowed = bench.compare(columns="pt:m", cut="pt > 20", baseline="pt > 10")
    assert list(narrowed) == ["pt", "m"]
    assert float(narrowed["pt"].before.values().sum()) < 4900  # the baseline was applied
    assert list(bench.compare(columns=["n"])) == ["n"]


def test_a_comparison_of_a_selection_that_kept_nothing_is_no_distance_away(bench):
    empty = bench.compare(cut="n > 100")
    assert [found.distance for found in empty.values()] == [0.0, 0.0, 0.0, 0.0]
    assert float(empty["pt"].after.values().sum()) == 0.0


def test_a_tree_of_arrays_has_no_distribution_to_show_or_compare():
    arrays = TTreeViewer(_Arrays())
    assert arrays.distributions() == {} and arrays.compare() == {}


# -- saving the pass -----------------------------------------------------------------


def test_a_saved_pass_writes_the_entries_the_cut_keeps(viewer, tmp_path):
    written = viewer.save_pass(tmp_path / "pass.root", cut="n > 90")
    assert written == str(tmp_path / "pass.root")
    with open_root(written) as f:
        assert f.keys() == ["tree"]  # a tree of the source tree's own name
        held = f["tree"]
        assert held.num_entries == 9
        assert list(held.arrays(["n"], 0, None)["n"]) == [91, 92, 93, 94, 95, 96, 97, 98, 99]
        assert list(held.arrays(["x"], 0, None)["x"]) == [float(n) for n in range(91, 100)]


def test_a_saved_pass_can_be_the_entries_the_cut_removed(viewer, tmp_path):
    written = viewer.save_pass(tmp_path / "failed.root", columns=["n", "x"], cut="n > 90",
                               failed=True)
    with open_root(written) as f:
        assert f["tree"].num_entries == 91
        assert sorted(f["tree"].readable()) == ["n", "x"]  # only the columns it was given


def test_a_saved_pass_may_be_asked_not_to_record_itself(viewer, tmp_path):
    written = viewer.save_pass(tmp_path / "quiet.root", columns="n:x", cut="n > 90",
                               record=False)
    assert viewer.session.steps == []
    with open_root(written) as f:
        assert f["tree"].num_entries == 9


def test_a_saved_pass_of_every_branch_keeps_them_all(viewer, tmp_path):
    written = viewer.save_pass(tmp_path / "all.root")
    with open_root(written) as f:
        assert sorted(f["tree"].readable()) == ["n", "ok", "x", "y"]
        assert f["tree"].num_entries == 100


def test_a_saved_pass_records_where_it_wrote_what(viewer, tmp_path):
    viewer.add_cut("late", "n > 90")
    written = viewer.save_pass(tmp_path / "pass.root")
    step = viewer.session.steps[-1]
    assert isinstance(step, SaveStep) and step.path == written
    assert (step.cut, step.columns, step.failed) == ("n > 90", None, False)


def test_a_pass_of_what_no_cut_removes_is_refused(viewer, tmp_path):
    with pytest.raises(UnsupportedFeatureError, match="and no cut is live"):
        viewer.save_pass(tmp_path / "nothing.root", failed=True)


def test_a_pass_of_a_tree_that_names_no_file_says_why():
    with pytest.raises(UnsupportedFeatureError, match="this tree names no file"):
        TTreeViewer(_Arrays()).save_pass("nowhere.root")


def test_a_pass_is_written_beside_its_destination_and_moved_into_place(viewer, tmp_path):
    """The destination is the only name left in its folder: the copy wrote beside it and moved
    over it, so nothing of the writing shows while it is going on."""
    written = viewer.save_pass(tmp_path / "pass.root", cut="n > 90")
    assert [one.name for one in tmp_path.iterdir()] == ["pass.root"]
    with open_root(written) as f:
        assert f["tree"].num_entries == 9


def test_a_pass_is_staged_to_a_hidden_name_in_the_folder_it_is_destined_for(
    viewer, tmp_path, monkeypatch
):
    """The name the copy is given is a hidden one beside the destination and not a folder of
    its own: a rename into place is only atomic within one directory."""
    real = treeview.copy_tree
    seen: dict[str, pathlib.Path] = {}

    def watching(*args, **kwargs):
        seen["aimed"] = pathlib.Path(str(args[1]))
        real(*args, **kwargs)
        seen["beside"] = sorted(one.name for one in tmp_path.iterdir())

    monkeypatch.setattr(treeview, "copy_tree", watching)
    viewer.save_pass(tmp_path / "pass.root")
    assert seen["aimed"].parent == tmp_path
    assert seen["aimed"].name.startswith(".pass.root.")
    assert seen["beside"] == [seen["aimed"].name]  # nothing at the destination's name yet
    assert [one.name for one in tmp_path.iterdir()] == ["pass.root"]


def test_a_moved_pass_calls_itself_the_name_it_was_asked_for(viewer, tmp_path):
    """A file written to a staging name would otherwise say inside that it is the staging
    name; it is the destination's own, as a copy made straight to it would say."""
    written = viewer.save_pass(tmp_path / "pass.root", cut="n > 90")
    inside = pathlib.Path(written).read_bytes()
    assert b"pass.root" in inside
    assert b".pass.root." not in inside


def test_a_pass_saved_through_the_file_url_of_its_destination_lands_on_that_file(
    viewer, tmp_path
):
    """The ``file://`` URL a save box may hold is the path it wraps, so the staging name is
    made beside the file itself rather than beside a directory called ``file:``."""
    goal = tmp_path / "pass.root"
    assert viewer.save_pass(goal.as_uri(), cut="n > 90") == goal.as_uri()
    with open_root(str(goal)) as f:
        assert f["tree"].num_entries == 9
    assert [one.name for one in tmp_path.iterdir()] == ["pass.root"]


def test_a_pass_cannot_be_staged_beside_a_file_on_another_host(viewer, tmp_path, monkeypatch):
    """A file on another host has no directory here to write beside and no rename from here,
    so the pass is refused in a sentence instead of being spelled into ``root:``."""
    monkeypatch.chdir(tmp_path)
    with pytest.raises(UnsupportedFeatureError, match="a file on another host"):
        viewer.save_pass("root://otherhost//data/pass.root")
    assert list(tmp_path.iterdir()) == []


def test_a_moved_pass_is_the_pass_a_direct_copy_writes(viewer, grid, tmp_path):
    """A pass saved the staging way holds what the engine's own copy of the same cut holds,
    entry for entry: the file's own uuid differs, and nothing else inside it does."""
    direct = tmp_path / "direct"
    direct.mkdir()
    treeview.copy_tree(grid, direct / "pass.root", ["tree"], cut="n > 90")
    staged = tmp_path / "staged"
    staged.mkdir()
    viewer.save_pass(staged / "pass.root", cut="n > 90")
    with open_root(str(direct / "pass.root")) as made, open_root(
        str(staged / "pass.root")
    ) as moved:
        assert made.keys() == moved.keys() == ["tree"]
        assert made["tree"].num_entries == moved["tree"].num_entries == 9
        for name in moved["tree"].readable():
            assert list(made["tree"].arrays([name], 0, None)[name]) == list(
                moved["tree"].arrays([name], 0, None)[name]
            )


def test_a_pass_that_fails_half_way_leaves_what_was_there_and_no_temporary_file(
    viewer, tmp_path
):
    destination = tmp_path / "pass.root"
    destination.write_bytes(b"what was there before")
    with pytest.raises(KeyError):
        viewer.save_pass(destination, columns=["nope"])
    assert destination.read_bytes() == b"what was there before"
    assert [one.name for one in tmp_path.iterdir()] == ["pass.root"]


def test_a_pass_that_is_cancelled_takes_its_temporary_file_with_it(
    viewer, tmp_path, monkeypatch
):
    def stopped(*_args, **_rest):
        raise KeyboardInterrupt

    monkeypatch.setattr(treeview, "copy_tree", stopped)
    destination = tmp_path / "pass.root"
    destination.write_bytes(b"what was there before")
    with pytest.raises(KeyboardInterrupt):
        viewer.save_pass(destination)
    assert destination.read_bytes() == b"what was there before"
    assert [one.name for one in tmp_path.iterdir()] == ["pass.root"]


# -- a write may not land on a file the view is reading ------------------------------------


@pytest.fixture
def own(tmp_path):
    """A file of this test's own and a viewer over it, so a refused write can be seen to leave
    it exactly as it was: the module's grid is shared and a mistake here would empty it."""
    path = tmp_path / "source.root"
    with create(str(path)) as f:
        f["tree"] = {"x": ENTRY.astype(np.float64), "n": ENTRY.astype(np.int32)}
    opened = open_root(path)
    yield str(path), TTreeViewer(opened["tree"])
    opened.close()


def test_a_pass_may_not_be_written_over_the_file_it_was_read_from(own):
    path, held = own
    before = pathlib.Path(path).read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        held.save_pass(path)
    assert pathlib.Path(path).read_bytes() == before
    assert held.session.steps == []  # nothing was recorded either


def test_the_refusal_names_the_destination_and_the_file_it_would_have_written_over(own):
    path, held = own
    with pytest.raises(UnsupportedFeatureError) as why:
        held.save_pass(path)
    assert str(path) in str(why.value) and "the file this view is reading" in str(why.value)


def test_a_pass_may_not_be_written_through_a_link_to_the_file_it_was_read_from(own, tmp_path):
    path, held = own
    link = tmp_path / "link.root"
    link.symlink_to(path)
    before = pathlib.Path(path).read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        held.save_pass(link)
    assert pathlib.Path(path).read_bytes() == before


def test_a_pass_may_not_be_written_through_a_relative_spelling_of_its_source(
    own, tmp_path, monkeypatch
):
    path, held = own
    monkeypatch.chdir(tmp_path)
    before = pathlib.Path(path).read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        held.save_pass("source.root")
    assert pathlib.Path(path).read_bytes() == before


def test_a_session_may_not_be_saved_over_the_file_its_view_is_reading(own):
    path, held = own
    before = pathlib.Path(path).read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        held.save_session(path)
    assert pathlib.Path(path).read_bytes() == before


def test_a_pass_may_not_be_written_through_the_file_url_of_its_source(own):
    path, held = own
    before = pathlib.Path(path).read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        held.save_pass(pathlib.Path(path).as_uri())
    assert pathlib.Path(path).read_bytes() == before


def test_a_session_may_not_be_saved_through_a_link_to_the_file_its_view_is_reading(
    own, tmp_path
):
    path, held = own
    link = tmp_path / "link.root"
    link.symlink_to(path)
    before = pathlib.Path(path).read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        held.save_session(link)
    assert pathlib.Path(path).read_bytes() == before


def test_a_session_may_not_be_saved_through_a_relative_spelling_of_its_source(
    own, tmp_path, monkeypatch
):
    path, held = own
    monkeypatch.chdir(tmp_path)
    before = pathlib.Path(path).read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        held.save_session("source.root")
    assert pathlib.Path(path).read_bytes() == before


def test_a_session_may_not_be_saved_through_the_file_url_of_its_source(own):
    path, held = own
    before = pathlib.Path(path).read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        held.save_session(pathlib.Path(path).as_uri())
    assert pathlib.Path(path).read_bytes() == before


def test_a_macro_may_not_be_exported_over_the_file_its_view_is_reading(own, tmp_path):
    path, held = own
    before = pathlib.Path(path).read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        held.export_c(tmp_path / "cuts.C", path)
    assert pathlib.Path(path).read_bytes() == before
    assert not (tmp_path / "cuts.C").exists()


def test_a_macro_may_not_be_exported_through_a_link_to_the_file_its_view_is_reading(
    own, tmp_path
):
    path, held = own
    link = tmp_path / "link.root"
    link.symlink_to(path)
    before = pathlib.Path(path).read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        held.export_c(tmp_path / "cuts.C", link)
    assert pathlib.Path(path).read_bytes() == before
    assert not (tmp_path / "cuts.C").exists()


def test_a_macro_may_not_be_exported_through_the_file_url_of_its_source(own, tmp_path):
    path, held = own
    before = pathlib.Path(path).read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        held.export_c(tmp_path / "cuts.C", pathlib.Path(path).as_uri())
    assert pathlib.Path(path).read_bytes() == before
    assert not (tmp_path / "cuts.C").exists()


def test_a_write_is_refused_over_any_file_the_window_has_open(viewer, grid, tmp_path):
    """The workbench hands the viewer the other files it has open, so a save cannot land on a
    second sample the window is showing either - whatever the save is of."""
    other = tmp_path / "other.root"
    with create(str(other)) as f:
        f["tree"] = {"x": ENTRY.astype(np.float64)}
    before = other.read_bytes()
    viewer.also_open = (str(other),)
    for write in (viewer.save_pass, viewer.save_session,
                  lambda path: viewer.export_c(tmp_path / "cuts.C", str(path))):
        with pytest.raises(UnsupportedFeatureError, match="choose another name"):
            write(other)
        assert other.read_bytes() == before
    assert not (tmp_path / "cuts.C").exists()
    viewer.also_open = ()
    assert viewer.save_pass(tmp_path / "pass.root") == str(tmp_path / "pass.root")


# -- the session: the source, the cuts and the steps, saved and opened again ----------


def test_a_session_names_the_file_and_tree_it_was_made_on(viewer, grid):
    assert viewer.session.file == grid and viewer.session.tree == "tree"
    assert viewer.session.cuts is viewer.cuts  # one list, so a cut kept is a cut recorded
    viewer.add_cut("tight", "n > 50")
    assert viewer.session.cuts == [NamedCut("tight", "n > 50")]
    assert viewer.session.selection() == "n > 50"


def test_a_session_names_no_file_for_a_tree_built_in_memory():
    held = TTreeViewer(_Arrays()).session
    assert held.file == "" and held.tree == "memory"


def test_a_session_is_saved_and_opened_again_with_its_cuts_and_steps(viewer, tmp_path, study):
    _path, _background, _peak = study
    viewer.add_cut("late", "n > 90")
    viewer.plot("x")
    viewer.save_pass(tmp_path / "pass.root")
    written = viewer.save_session(tmp_path / "session.json")
    assert written == str(tmp_path / "session.json")

    back = TTreeViewer.open_session(written)
    assert back.session == viewer.session  # the steps restored, never re-run
    assert [one.name for one in back.cuts] == ["late"] and back.cut == "n > 90"
    assert [step.kind for step in back.session.steps] == ["plot", "save"]
    assert len(back[0:100]["n"]) == 9  # the tree was opened, and the cut reached it


def test_a_session_that_names_no_file_cannot_be_opened(tmp_path):
    held = tmp_path / "session.json"
    held.write_text(TTreeViewer(_Arrays()).session.to_json(), encoding="utf-8")
    with pytest.raises(UnsupportedFeatureError, match="there is nothing for it to reopen"):
        TTreeViewer.open_session(held)


# -- a peak on a background: the seeded start ---------------------------------------

#: Where the seeded fixture's peak is, and how wide: the numbers a seed has to find.
PEAK, WIDTH, PEAK_ENTRIES = 5.0, 0.25, 3000


@pytest.fixture(scope="module")
def tall(tmp_path_factory) -> str:
    """A peak of 3000 on 17000 of a falling background: a composite fit's hard case.

    The background outnumbers the peak five to one and has no ceiling of its own, so a
    five- or six-parameter sum started from nothing can settle on the background alone.
    """
    rng = np.random.default_rng(11)
    peak = rng.normal(PEAK, WIDTH, PEAK_ENTRIES)
    background = 1.0 + rng.exponential(2.5, 17_000)
    path = tmp_path_factory.mktemp("seeded") / "seeded.root"
    with create(str(path)) as f:
        f["t"] = {"m": np.concatenate([background, peak])}
    return str(path)


@pytest.fixture()
def hill(tall) -> TTreeViewer:
    """A viewer over the seeded tree, fresh per test."""
    return TTreeViewer(open_root(tall)["t"])


def test_a_gaussian_on_an_exponential_is_seeded_and_finds_its_own_peak(hill):
    # The acceptance the design fixes: the seed has to put the fit on the peak, not on the
    # background's shoulder, so the three numbers the fixture was built with come back.
    answered = hill.fit(
        "m", "gaus(0)+expo(3)", fit_range=(1.0, 12.0), bins=150, low=0.0, high=15.0
    ).summary()
    assert answered["mean"] == pytest.approx(PEAK, abs=0.02)
    assert answered["sigma"] == pytest.approx(WIDTH, abs=0.02)
    assert answered["yield"] == pytest.approx(PEAK_ENTRIES, rel=0.05)
    # The background's own parameters are beside them, by name.
    assert set(answered) == {"mean", "sigma", "yield", "p3", "p4", "chi2", "ndf", "chi2/ndf"}


def test_the_same_seed_finds_a_gaussian_on_a_quadratic_over_a_narrow_range(hill):
    answered = hill.fit(
        "m", "gaus(0)+pol2(3)", fit_range=(3.0, 7.0), bins=150, low=0.0, high=15.0
    ).summary()
    assert answered["mean"] == pytest.approx(PEAK, abs=0.02)
    assert answered["sigma"] == pytest.approx(WIDTH, abs=0.02)
    assert answered["yield"] == pytest.approx(PEAK_ENTRIES, rel=0.05)
    assert {"p3", "p4", "p5"} < set(answered)  # the quadratic's three, named


def test_the_start_a_seeded_fit_was_given_is_recorded_beside_its_answer(hill):
    fit = hill.fit("m", "gaus(0)+expo(3)", fit_range=(1.0, 12.0), bins=150, low=0.0, high=15.0)
    step = hill.session.steps[-1]
    assert isinstance(step, PeakStep) and step.initial is not None
    assert len(step.initial) == 5  # the Gaussian's three and the exponential's two
    # A seed is only a start, so it is near the answer and not the answer: the mean is the
    # centre of the highest point of what is left once the background is taken off, the width
    # its half-maximum crossing, and the background the tail's own fit.
    assert step.initial[1] == pytest.approx(float(fit.parameters[1]), abs=0.1)
    assert step.initial[2] == pytest.approx(float(fit.parameters[2]), abs=0.1)
    assert step.initial[0] == pytest.approx(float(fit.parameters[0]), rel=0.5)
    assert step.initial[3] == pytest.approx(float(fit.parameters[3]), abs=0.1)


def test_a_start_given_by_hand_is_used_as_it_is_and_recorded(hill):
    # A model the engine initialises itself keeps doing so, unless it is told where to start.
    hill.fit("m", "gaus", fit_range=(4.0, 6.0), initial=(100.0, 5.0, 0.2))
    assert hill.session.steps[-1].initial == (100.0, 5.0, 0.2)
    hill.fit("m", "gaus", fit_range=(4.0, 6.0))
    assert hill.session.steps[-1].initial is None


def test_a_plain_gaussian_is_left_to_the_engines_own_initialisation(hill):
    """A three-parameter Gaussian is started where ROOT's own ``gaus`` is defined, and that is
    what the macro reproduces: nothing was given by hand, so nothing is recorded as given."""
    hill.fit("m", "gaus", fit_range=(4.0, 6.0))
    step = hill.session.steps[-1]
    assert isinstance(step, PeakStep) and step.initial is None


def test_a_model_that_is_no_numbered_sum_is_not_seeded(hill):
    histogram = hill.plot("m", bins=150, low=0.0, high=15.0, record=False)
    assert treeview._seeded(histogram, "crystalball", (1.0, 12.0)) is None
    assert treeview._seeded(histogram, "gaus+expo", (1.0, 12.0)) is None  # three parameters
    assert treeview._seeded(histogram, "gaus(0)+expo(3)", (1.0, 12.0)) is not None


def test_a_range_holding_too_few_bins_to_fit_the_background_cannot_seed_it(hill):
    # Two bins are not enough to fit the background to, and without it the sum's other two
    # parameters have nowhere to come from: the whole model falls back to the engine's own
    # initialisation rather than to a guess.
    histogram = hill.plot("m", bins=150, low=0.0, high=15.0, record=False)
    assert treeview._seeded(histogram, "gaus(0)+expo(3)", (4.9, 5.1)) is None


def test_a_range_that_holds_no_bin_outside_the_peak_seeds_from_the_whole_range(hill):
    # Nothing is more than three sigma from the peak there, so no bin is left to read the
    # background off a second time; the fit over the whole range stands in, which is a worse
    # estimate of the background and still a better start than the engine's flat default.
    histogram = hill.plot("m", bins=150, low=0.0, high=15.0, record=False)
    seeds = treeview._seeded(histogram, "gaus(0)+expo(3)", (4.5, 5.5))
    assert seeds is not None and len(seeds) == 5
    assert seeds[1] == pytest.approx(PEAK, abs=0.1)  # put on the peak, not on the background


def test_a_peak_whose_content_never_halves_takes_a_tenth_of_the_range():
    flat = Histogram.book("flat", (5, 0.0, 5.0))
    flat.fill([0.5, 1.5, 2.5, 3.5, 4.5])
    height, mean, sigma = treeview._peak_seed(flat, (0.0, 5.0))
    assert (height, mean) == (1.0, 0.5)  # the first bin of a histogram that is all one level
    assert sigma == pytest.approx(0.5)  # a tenth of the range, so the fit still has room


def test_a_range_holding_no_bin_seeds_from_the_first_bin(hill):
    histogram = hill.plot("m", bins=10, low=0.0, high=1.0, record=False)
    height, mean, sigma = treeview._peak_seed(histogram, (4.95, 4.96))
    assert (height, mean) == (1.0, 0.05)  # no content in the range, so the first bin stands in
    assert sigma == pytest.approx(0.001)  # a tenth of a range that holds nothing


def test_a_bin_holding_nothing_is_fitted_with_an_error_of_one():
    # A zero error is an infinite weight: the background would be told to reproduce an empty
    # bin exactly, and an empty bin holds no information to weigh anything with.
    assert list(treeview._poisson(np.array([0.0, 4.0, 9.0]))) == [1.0, 2.0, 3.0]


def test_the_excess_is_averaged_over_a_window_cut_short_at_the_ranges_ends():
    # Five bins centred on each bin, so the first and the last average over the three they
    # have: the window never reaches past the range, whose bins are not the fit's to use.
    smoothed = treeview._smoothed(np.array([9.0, 0.0, 0.0, 0.0, 9.0]))
    assert list(smoothed) == pytest.approx([3.0, 2.25, 3.6, 2.25, 3.0])


def test_a_smoothed_excess_that_never_halves_takes_a_tenth_of_the_range():
    flat = Histogram.book("flat", (5, 0.0, 5.0))
    flat.fill([0.5, 1.5, 2.5, 3.5, 4.5])
    # A background that accounts for every bin exactly leaves no excess at all: nothing is
    # left to halve, so the width falls back to the range the fit is made in.
    taken = treeview._Background((1.0,), lambda x: np.ones_like(np.asarray(x, dtype=float)))
    height, mean, sigma = treeview._peak_seed(flat, (0.0, 5.0), taken)
    assert (height, mean) == (1.0, 0.5)  # the first bin, under the floor of an excess of nought
    assert sigma == pytest.approx(0.5)  # a tenth of the range


# -- a weak peak on a falling background: the seed reads what is left of the content --------

#: The three cases the seed was repaired for, as the brief gives them: the generator's seed,
#: how many peak entries it makes, the model, the fit range, and what the fit settles on. The
#: width and the count are the generated ones wherever the data lets the fit find them. The
#: 600-entry case is the exception, and not because of its start: its background sits under
#: the peak's right flank, and holding the width at the generated 0.25 is worth one unit of
#: chi-square there (111.405/104 against the free fit's 110.370/103), so this histogram cannot
#: tell the two widths apart and the fit answers the wider peak. ROOT 6.40.04, handed the same
#: start, fits it to the same 0.321079 +- 0.0317913 and the same yield of 689.7, so what the
#: seed is held to here is landing on the peak. Before the repair these three answered a mean
#: of -17.921651254929127,
#: 0.10552890608128836 and 1.998682386202604 - the background's own edge, not the peak.
WEAK = (
    (21, 1000, "gaus(0)+expo(3)", (1.5, 12.0), 0.25, 1000.0),
    (22, 600, "gaus(0)+expo(3)", (1.2, 12.0), 0.3211, 690.0),
    (23, 1000, "gaus(0)+pol2(3)", (2.0, 8.0), 0.25, 1000.0),
)


@pytest.fixture(scope="module")
def weak(tmp_path_factory) -> dict[int, str]:
    """One file per case: a modest peak on 17000 entries of a background that outnumbers it.

    The background is highest at the range's own left edge, so the highest bin inside the
    range is the background and not the peak, which is the whole difficulty.
    """
    where = tmp_path_factory.mktemp("weak")
    paths = {}
    for seed, count, _model, _span, _sigma, _entries in WEAK:
        rng = np.random.default_rng(seed)
        peak = rng.normal(PEAK, WIDTH, count)
        background = 1.0 + rng.exponential(2.5, 17_000)
        path = where / f"weak{seed}.root"
        with create(str(path)) as f:
            f["t"] = {"m": np.concatenate([peak, background])}
        paths[seed] = str(path)
    return paths


@pytest.mark.parametrize("case", WEAK, ids=[f"seed{row[0]}" for row in WEAK])
def test_a_weak_peak_on_a_falling_background_is_seeded_on_the_peak(weak, case):
    seed, _count, model, span, sigma, entries = case
    viewer = TTreeViewer(open_root(weak[seed])["t"])
    answered = viewer.fit("m", model, option="Q", fit_range=span, bins=150,
                          low=0.0, high=15.0).summary()
    assert answered["mean"] == pytest.approx(PEAK, abs=0.03)
    assert answered["sigma"] == pytest.approx(sigma, abs=0.03)
    assert answered["yield"] == pytest.approx(entries, rel=0.10)


@pytest.fixture(scope="module")
def bare(tmp_path_factory) -> str:
    """500 of a peak and nothing else: taking a background off must not cost more than it
    finds, and here there is no background to take off."""
    rng = np.random.default_rng(31)
    path = tmp_path_factory.mktemp("bare") / "bare.root"
    with create(str(path)) as f:
        f["t"] = {"m": rng.normal(PEAK, WIDTH, 500)}
    return str(path)


def test_a_peak_with_no_background_at_all_is_still_seeded_on_it(bare):
    answered = TTreeViewer(open_root(bare)["t"]).fit(
        "m", "gaus(0)+pol1(3)", option="Q", fit_range=(3.0, 7.0), bins=150,
        low=0.0, high=15.0,
    ).summary()
    assert answered["mean"] == pytest.approx(PEAK, abs=0.03)
