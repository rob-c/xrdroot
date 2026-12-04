"""A session is plain data: the cuts kept, the steps made, and JSON that round-trips exactly.

The steps are the export's only input, so what is held here is that every step survives
being written and read again — regions still pairs, tuples still tuples — and that
:func:`xrdroot.viewsession.join` spells a selection the way a ROOT macro would.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from xrdroot.errors import UnsupportedFeatureError
from xrdroot.viewsession import (
    STEPS,
    MarkedRegion,
    NamedCut,
    PeakStep,
    PlotStep,
    SaveStep,
    Session,
    SidebandStep,
    SplineStep,
    SubtractStep,
    SurfaceStep,
    join,
    same_file,
)


def _steps() -> list[Any]:
    """One of every step kind, each with the awkward field: a pair, a run of numbers,
    a region that is ``None``."""
    return [
        PlotStep(expression="m", cut="pt > 20", bins=50, low=0.0, high=10.0),
        PeakStep(expression="m", cut="", bins=100, low=2.0, high=8.0, model="gaus",
                 option="L R", fit_range=(4.0, 6.0), parameters=(1.5, 5.0, 0.3),
                 errors=(0.1, 0.01, 0.02), chi2=12.5, ndf=40),
        SplineStep(expression="m", cut="pt > 20", bins=100, low=2.0, high=8.0,
                   knots=(2.5, 4.0, 6.5), heights=(900.0, 120.0, 3.0),
                   errors=(30.0, 8.0, 1.0), chi2=2.5, ndf=3, fit_range=(2.0, 8.0),
                   shape="quintic", regions=((2.0, 4.5), (5.5, 8.0)),
                   covariance=((1.0, 0.1, 0.0), (0.1, 2.0, 0.2), (0.0, 0.2, 0.5))),
        SidebandStep(expression="m", cut="", bins=100, low=2.0, high=8.0,
                     window=(4.5, 5.5), sidebands=((2.0, 4.5), (5.5, 8.0)), model="expo",
                     observed=3115.0, expected=900.0),
        SubtractStep(target="p", expression="m", cut="n > 1", bins=50, low=2.0, high=8.0,
                     target_bins=40, target_low=0.0, target_high=20.0, window=(4.5, 5.5),
                     sidebands=None, model="expo", scale=0.25),
        SurfaceStep(expression="pt:m", cut="", xbins=40, xlow=0.0, xhigh=10.0, ybins=44,
                    ylow=0.5, yhigh=5.5, model="xygaus(0)+[5]+[6]*x+[7]*y", option="B",
                    fit_box=(0.0, 10.0, 0.5, 5.5), parameters=(1.0,) * 8, errors=(0.1,) * 8,
                    chi2=90.0, ndf=1373, initial=(2.0,) * 8, limits=(None,) * 8,
                    entries=17998.9, entries_error=167.892),
        SaveStep(path="pass.root", cut="n > 1", columns=("p", "n"), failed=True),
    ]


def _session() -> Session:
    return Session(
        file="/data/events.root",
        tree="t",
        cuts=[NamedCut("tight", "n > 50"), NamedCut("off", "n < 3", enabled=False)],
        steps=_steps(),
    )


def test_a_session_starts_empty_and_selects_everything():
    session = Session()
    assert session.file == "" and session.tree == "" and session.steps == []
    assert session.cuts == [] and session.selection() == ""


def test_a_cut_is_switched_on_unless_it_says_otherwise():
    assert NamedCut("tight", "n > 50").enabled is True
    assert NamedCut("loose", "n > 1", enabled=False).enabled is False


def test_one_part_of_a_selection_is_kept_exactly_as_it_was_written():
    assert join(["n > 50"]) == "n > 50"  # no parentheses round the one cut there is
    assert join(["(a > 1) && (b < 2)"]) == "(a > 1) && (b < 2)"


def test_empty_parts_of_a_selection_are_dropped():
    assert join(["", "n > 50", "   "]) == "n > 50"
    assert join([]) == "" and join(["", " "]) == ""


def test_several_parts_of_a_selection_are_each_parenthesised():
    assert join(["n > 50", "n % 2 == 0"]) == "(n > 50) && (n % 2 == 0)"
    assert join(["a", "b", "c"]) == "(a) && (b) && (c)"


def test_the_selection_is_the_cuts_that_are_switched_on():
    session = Session(cuts=[NamedCut("a", "a > 1"), NamedCut("b", "b < 2", enabled=False)])
    assert session.selection() == "a > 1"
    session.cuts[1].enabled = True
    assert session.selection() == "(a > 1) && (b < 2)"


def test_a_session_round_trips_through_json_exactly():
    session = _session()
    back = Session.from_json(session.to_json())
    assert back == session
    assert back.cuts == session.cuts and back.steps == session.steps


def test_the_written_session_tags_each_step_with_its_kind():
    held = json.loads(_session().to_json())
    assert held["file"] == "/data/events.root" and held["tree"] == "t"
    assert [one["name"] for one in held["cuts"]] == ["tight", "off"]
    assert [one["kind"] for one in held["steps"]] == [
        "plot", "peak", "spline", "sideband", "subtract", "surface", "save"
    ]


def test_regions_come_back_as_pairs_and_runs_of_numbers_as_tuples():
    plot, peak, _spline, side, subtract, _surface, save = Session.from_json(
        _session().to_json()
    ).steps
    assert isinstance(plot.low, float) and isinstance(plot.bins, int)
    assert peak.fit_range == (4.0, 6.0) and isinstance(peak.fit_range, tuple)
    assert peak.parameters == (1.5, 5.0, 0.3) and isinstance(peak.parameters, tuple)
    assert side.sidebands == ((2.0, 4.5), (5.5, 8.0))
    assert all(isinstance(band, tuple) for band in side.sidebands)
    assert subtract.sidebands is None and subtract.window == (4.5, 5.5)
    assert save.columns == ("p", "n") and save.failed is True


def test_a_surface_step_comes_back_with_its_box_and_its_seed():
    """A two-variable fit's box is four numbers and its seed is a run of them, as a tuple."""
    steps = Session.from_json(_session().to_json()).steps
    surface = steps[5]
    assert isinstance(surface, SurfaceStep)
    assert surface.fit_box == (0.0, 10.0, 0.5, 5.5) and isinstance(surface.fit_box, tuple)
    assert surface.parameters == (1.0,) * 8 and isinstance(surface.parameters, tuple)
    assert surface.limits == (None,) * 8


def test_a_spline_step_comes_back_with_its_knots_and_its_covariance():
    """A spline is its knots, and the covariance of their heights is a matrix of pairs."""
    spline = Session.from_json(_session().to_json()).steps[2]
    assert spline.knots == (2.5, 4.0, 6.5) and isinstance(spline.knots, tuple)
    assert spline.heights == (900.0, 120.0, 3.0) and spline.shape == "quintic"
    assert spline.regions == ((2.0, 4.5), (5.5, 8.0))
    assert spline.covariance is not None and isinstance(spline.covariance, tuple)
    assert spline.covariance[1] == (0.1, 2.0, 0.2) and isinstance(spline.covariance[1], tuple)


def test_a_step_that_named_no_region_comes_back_saying_so():
    peak = PeakStep(expression="m", cut="", bins=10, low=0.0, high=1.0, model="gaus",
                    option="", fit_range=None, parameters=(1.0, 2.0, 3.0), errors=(0.1,) * 3,
                    chi2=1.0, ndf=2)
    save = SaveStep(path="all.root", cut="", columns=None, failed=False)
    back = Session.from_json(Session(steps=[peak, save]).to_json())
    assert back.steps[0].fit_range is None
    assert back.steps[1].columns is None and back.steps[1].failed is False


def test_the_step_kinds_are_the_seven_steps_a_session_can_hold():
    assert sorted(STEPS) == [
        "peak", "plot", "save", "sideband", "spline", "subtract", "surface",
    ]  # fmt: skip
    assert STEPS["plot"] is PlotStep and STEPS["save"] is SaveStep
    assert STEPS["spline"] is SplineStep and STEPS["surface"] is SurfaceStep


def test_a_step_kind_this_version_does_not_know_is_refused():
    text = json.dumps(
        {"file": "", "tree": "", "cuts": [], "steps": [{"kind": "smooth", "expression": "m"}]}
    )
    with pytest.raises(UnsupportedFeatureError, match="was written by a version with a study"):
        Session.from_json(text)


def test_the_start_a_peak_was_given_round_trips_as_a_run_of_numbers():
    peak = PeakStep(expression="m", cut="", bins=10, low=0.0, high=1.0, model="gaus(0)+expo(3)",
                    option="L R", fit_range=(0.2, 0.9), parameters=(1.0, 2.0, 3.0, 4.0, 5.0),
                    errors=(0.1,) * 5, chi2=1.0, ndf=2, initial=(1.0, 2.0, 3.0, 4.0, 5.0))
    back = Session.from_json(Session(steps=[peak]).to_json()).steps[0]
    assert back.initial == (1.0, 2.0, 3.0, 4.0, 5.0)
    assert isinstance(back.initial, tuple)  # a run of numbers, as the seed was


def test_a_session_written_before_starts_were_recorded_still_loads():
    # A step's last field is new, so an older session holds no record of where its fit
    # started: it reads back as "the engine's own initialisation", which is what it was.
    old = {
        "file": "/data/events.root", "tree": "t", "cuts": [],
        "steps": [
            {"kind": "peak", "expression": "m", "cut": "", "bins": 10, "low": 0.0, "high": 1.0,
             "model": "gaus", "option": "L R", "fit_range": None,
             "parameters": [1.0, 2.0, 3.0], "errors": [0.1, 0.1, 0.1], "chi2": 1.0, "ndf": 2}
        ],
    }
    step = Session.from_json(json.dumps(old)).steps[0]
    assert isinstance(step, PeakStep) and step.initial is None


def test_the_chart_a_session_was_left_in_is_written_and_read_back():
    session = Session(file="/data/events.root", tree="t", chart="LEGO2")
    assert json.loads(session.to_json())["chart"] == "LEGO2"
    assert Session.from_json(session.to_json()).chart == "LEGO2"


def test_a_plot_step_keeps_the_chart_it_was_drawn_as():
    step = PlotStep(expression="pt:m", cut="", bins=30, low=0.0, high=16.0, chart="LEGO2")
    back = Session.from_json(Session(steps=[step]).to_json()).steps[0]
    assert back == step and back.chart == "LEGO2"


def test_a_session_written_before_the_charts_existed_reads_back_as_it_was_drawn():
    # A session from before a chart was kept holds no chart and no step's option: it opens
    # drawn the default way for its number of expressions, which is how it was drawn.
    text = json.dumps(
        {
            "file": "/data/events.root",
            "tree": "t",
            "cuts": [],
            "steps": [
                {"kind": "plot", "expression": "m", "cut": "", "bins": 10, "low": 0.0,
                 "high": 1.0}
            ],
        }
    )
    session = Session.from_json(text)
    assert session.chart == ""
    assert session.steps[0] == PlotStep(expression="m", cut="", bins=10, low=0.0, high=1.0)


def test_a_session_keeps_the_regions_marked_on_each_expression() -> None:
    """A region belongs to the column it was dragged on, and a session is what was dragged."""
    session = Session(
        file="a.root", tree="t",
        regions={
            "mass": [
                MarkedRegion("band 1", 5203.0, 5318.0),
                MarkedRegion("band 2", 5424.0, 5551.0),
            ],
            "time": [MarkedRegion("peak", 0.5, 1.5)],
        },
    )  # fmt: skip
    back = Session.from_json(session.to_json())
    assert {name: [(one.name, one.low, one.high) for one in held]
            for name, held in back.regions.items()} == {
        "mass": [("band 1", 5203.0, 5318.0), ("band 2", 5424.0, 5551.0)],
        "time": [("peak", 0.5, 1.5)],
    }  # fmt: skip


def test_a_session_written_before_regions_existed_reads_back_with_none() -> None:
    """An older session has no regions in its JSON, and reading it must not need any."""
    held = Session(file="a.root", tree="t").to_json()
    without = held.replace(',\n  "regions": {}', "")
    assert Session.from_json(without).regions == {}


def test_a_file_url_and_the_path_it_wraps_are_one_file(tmp_path) -> None:
    """A view opened on a ``file://`` URL holds that URL, and the path typed into a save box is
    the same file: comparing the two strings would let a save land on the sample."""
    path = tmp_path / "source.root"
    path.write_bytes(b"sample")
    assert same_file(path.as_uri(), str(path))
    assert same_file(str(path), path.as_uri())


def test_a_url_on_another_host_is_not_the_local_file_of_the_same_path(tmp_path) -> None:
    """``root://host//some/path`` names a file on ``host``, so it is never this machine's
    ``/some/path`` however alike the two spellings look."""
    held = tmp_path / "source.root"
    held.write_bytes(b"sample")
    assert not same_file(f"root://otherhost{held}", str(held))
