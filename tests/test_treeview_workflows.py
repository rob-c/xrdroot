"""The viewer's workflows: a peak fit, a side-band extraction, the look past a cut, the flow.

Each test builds data whose answer is known, so the workflow is held to the numbers
and not to its own output. The cut flow's export is proven mechanically: the ROOT
macro is run under xrdroot's own C++ translator, and the file it writes is read back
and must agree with the flow the viewer showed.
"""

from __future__ import annotations

import subprocess
import sys
from typing import Any

import numpy as np
import pytest

from xrdroot import create, open_root
from xrdroot.cutflow import Cascade, write_c
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.treeview import TTreeViewer

WINDOW = (4.5, 5.5)


@pytest.fixture(scope="module")
def study(tmp_path_factory):
    """A peak on an exponential background, with a pt to cut on and a counter.

    Yields the viewer and the two arrays the distribution was made of, so the
    side-band's answers can be held to the construction, not to memory of it.
    """
    rng = np.random.default_rng(11)
    background = 2.0 + rng.exponential(2.0, 20000)
    peak = rng.normal(5.0, 0.3, 900)
    path = tmp_path_factory.mktemp("workflows") / "study.root"
    with create(str(path)) as f:
        f["t"] = {
            "m": np.concatenate([background, peak]),
            "p": np.resize(  # a clean peak column, tiled to the tree's own length
                np.concatenate([rng.normal(5.0, 0.3, 5000), rng.uniform(3.0, 7.0, 30)]),
                20900,
            ),
            "pt": rng.exponential(20.0, 20900),
            "n": rng.integers(0, 5, 20900),
            "name": np.array(["a", "b"] * 10450),
        }
    return TTreeViewer(open_root(str(path))["t"]), background, peak  # never closed


def test_a_peak_fit_of_one_gesture_finds_the_peak_the_data_was_made_of(study):
    viewer, _background, _peak = study
    fit = viewer.fit("p", "gaus", fit_range=(3.0, 7.0))  # the clean peak column
    assert fit.result.valid
    assert fit.parameters[1] == pytest.approx(5.0, abs=0.02)   # the mean
    assert fit.parameters[2] == pytest.approx(0.3, abs=0.03)  # the sigma
    assert fit.function is fit.histogram.functions[-1]


def test_a_peak_fit_takes_another_cut_and_a_range(study):
    viewer, _background, _peak = study
    fit = viewer.fit("p", "gaus", cut="pt > 100", fit_range=(3.0, 7.0))
    assert fit.result.valid and fit.histogram.selected < 20900


def test_a_sideband_reads_the_signal_off_the_background(study):
    viewer, background, peak = study
    made = viewer.sideband("m", WINDOW, "expo", span=(2.0, 8.0), bins=100)
    true_background = int(((background >= WINDOW[0]) & (background < WINDOW[1])).sum())
    true_peak = int(((peak >= WINDOW[0]) & (peak < WINDOW[1])).sum())
    assert made.observed == float(true_background + true_peak)  # the window's own count
    # the peak's own tails leak into the sidebands and bias the fitted slope a
    # little — the method's honest systematic, not a defect of the arithmetic.
    assert made.expected == pytest.approx(true_background, rel=0.2)
    assert made.signal == pytest.approx(true_peak, rel=0.2)
    assert made.histogram.functions == []  # the fit lives on the sideband, not the whole


def test_a_sideband_window_may_be_roots_cut_string_for_the_same_region(study):
    viewer, _background, _peak = study
    by_pair = viewer.sideband("m", WINDOW, "expo", span=(2.0, 8.0), bins=100)
    by_string = viewer.sideband("m", "4.5 < m && m < 5.5", "expo", span=(2.0, 8.0), bins=100)
    assert by_string.observed == by_pair.observed
    assert by_string.expected == pytest.approx(by_pair.expected, rel=0.05)


def test_a_sideband_window_that_names_no_two_numbers_is_refused(study):
    viewer, _background, _peak = study
    with pytest.raises(UnsupportedFeatureError, match="does not name two of them"):
        viewer.sideband("m", (4.5,), "expo")


def test_a_window_string_that_names_one_number_is_refused(study):
    viewer, _background, _peak = study
    with pytest.raises(UnsupportedFeatureError, match="does not name two of them"):
        viewer.sideband("m", "m > 5", "expo")


def test_a_sideband_answers_under_the_live_cut_too(study):
    viewer, _background, _peak = study
    whole = viewer.sideband("m", WINDOW, "expo", span=(2.0, 8.0), bins=100)
    viewer.cut = "pt > 20"
    part = viewer.sideband("m", WINDOW, "expo", span=(2.0, 8.0), bins=100)
    assert 0 < part.expected < whole.expected  # the cut reached the study
    assert part.observed < whole.observed
    viewer.cut = ""


def test_the_window_outside_the_axis_counts_nothing():
    made = viewer_engine_of({"x": np.array([1.0, 2.0, 3.0])})
    study = made.sideband("x", (100.0, 200.0), "expo", bins=4)
    assert study.observed == 0.0  # no value lies in the window: nothing to extract


def test_distributions_show_every_numeric_branch_after_a_cut(study):
    viewer, _background, _peak = study
    viewer.cut = "pt > 20"
    shown = viewer.distributions()
    assert sorted(shown) == ["m", "n", "p", "pt"]  # the string column stays out
    assert all(histogram.selected < 20900 for histogram in shown.values())
    assert set(viewer.distributions("m:pt")) == {"m", "pt"}
    listed = viewer.distributions(["n"])  # ROOT's list spelling too
    assert set(listed) == {"n"}
    viewer.cut = ""


def test_the_cascade_counts_what_each_kept_cut_leaves(study):
    viewer, _background, _peak = study
    flow = TTreeViewer(viewer.tree).add_cut("tight", "pt > 20").add_cut("multi", "n >= 2").cascade()
    assert flow.total == 20900
    assert flow.survivors[0] == pytest.approx(20900 * np.exp(-1.0), rel=0.02)
    assert flow.survivors[1] < flow.survivors[0]
    assert flow.fails() == [
        flow.total - flow.survivors[0],
        flow.survivors[0] - flow.survivors[1],
    ]


def test_the_cascade_refuses_to_show_what_was_never_kept(study):
    viewer, _background, _peak = study
    with pytest.raises(UnsupportedFeatureError, match="add them with add_cut"):
        TTreeViewer(viewer.tree).cascade()


def test_the_exported_macro_reapplies_the_cuts_and_saves_each_result(tmp_path):
    data = tmp_path / "data.root"
    with create(str(data)) as f:
        f["t"] = {"x": np.arange(100, dtype=np.float64), "n": np.arange(100, dtype=np.int32) % 7}
    engine = TTreeViewer(open_root(str(data))["t"])
    engine.add_cut('the "big" one', "x > 50").add_cut("even", "n % 2 == 0")
    flow = engine.cascade()
    macro = tmp_path / "cuts.C"
    assert engine.cascade().export_c(str(macro), str(data), "t") == str(macro)

    held = tmp_path
    subprocess.run(  # the mechanical proof: the macro runs, under xrdroot's own translator
        [sys.executable, "-m", "xrdroot", "run", "cuts.C"],
        cwd=str(held), check=True, env=_env(),
    )
    with open_root(str(tmp_path / "cutflow.root")) as f:
        results = f["cut_results"]
        names = list(results.arrays(["cut"], entries=None)["cut"])
        passed = list(results.arrays(["passed"], entries=None)["passed"])
        failed = list(results.arrays(["failed"], entries=None)["failed"])
    assert names == ['the "big" one', "even"]  # the quotes survived C, escaped
    assert passed == flow.survivors and failed == flow.fails()


def test_the_macros_entry_name_is_roots_convention_for_its_file(tmp_path):
    flow = Cascade([("one", "x > 1")], [5], 10)
    at = str(tmp_path / "9 lives.C")
    assert write_c(flow, at).endswith("9 lives.C")
    with open(at, encoding="utf-8") as held:
        text = held.read()
    assert "void cuts_9_lives(" in text  # a C identifier, and findable by .x and by run
    assert 'const char *cuts[] = {"x > 1"};' in text


def viewer_engine_of(columns: dict[str, Any]):
    """A viewer over a tree made in memory, for the paths the fixtures do not reach."""
    import tempfile

    from xrdroot.treeview import TTreeViewer as Viewer

    with tempfile.NamedTemporaryFile(suffix=".root") as held:
        with create(held.name) as f:
            f["t"] = columns
        return Viewer(open_root(held.name)["t"])


def _env() -> dict[str, str]:
    import os
    import pathlib

    given = dict(os.environ)
    source = str(pathlib.Path(__file__).resolve().parents[1] / "src")
    given["PYTHONPATH"] = source + os.pathsep + given.get("PYTHONPATH", "")
    return given
