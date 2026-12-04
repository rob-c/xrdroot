"""The session's export: a ROOT macro that replays every gesture, proven by running it.

The macro is the one artefact a user keeps, so these tests do not read its text and take
it on trust. They build a session over a tree whose answer is known, run the macro through
xrdroot's own C++ translator, and hold the file it wrote to the numbers the session was
made of - each answer worked out a second time, from the engine, rather than remembered
from the macro's own output.
"""

from __future__ import annotations

import contextlib
import io
import math
import os
import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from xrdroot import create, open_root
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.graph import Graph
from xrdroot.gui.bench import _format
from xrdroot.pycint.execute import run
from xrdroot.pycxx import cache
from xrdroot.spline import CUBIC, Spline
from xrdroot.treedraw import draw
from xrdroot.treeview import TTreeViewer
from xrdroot.viewmacro import macro_text, write_macro
from xrdroot.viewsession import (
    NamedCut,
    PeakStep,
    PlotStep,
    SaveStep,
    Session,
    SidebandStep,
    SplineStep,
    Step,
    SubtractStep,
)

#: The plot's explicit binning: fine enough to resolve a peak of width 0.3.
BINS = (400, 0.0, 20.0)
#: Where the peak is, as the data was built: the window a side-band study reads off.
WINDOW = (4.5, 5.5)
#: The range the peak is fitted over: wide enough to hold the peak, too narrow to fit the
#: background's falling shoulder instead of it.
FIT = (4.4, 5.6)
#: The first cut of every session's list, and the second, which the studies were made under.
FIRST = "m > 3.0"
SECOND = "pt > 10.0 && q >= 1"
#: Both of them, as the studies recorded the selection they were made under.
CUT = f"({FIRST}) && ({SECOND})"
#: A cut's name as a user may type it: a quote and a backslash both have to survive C.
AWKWARD = 'the "big" \\ one'


@pytest.fixture(scope="module")
def data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A gaussian peak on an exponential background, with a pt and a count to cut on."""
    rng = np.random.default_rng(23)
    background = 2.0 + rng.exponential(2.0, 2000)
    peak = rng.normal(5.0, 0.3, 800)
    mass = np.concatenate([background, peak])
    path = tmp_path_factory.mktemp("viewmacro") / "study.root"
    with create(str(path)) as held:
        held["t"] = {
            "m": mass,
            "pt": rng.exponential(20.0, len(mass)),
            "q": rng.integers(0, 5, len(mass)).astype(np.int32),
        }
    return path


def _tree(path: Path) -> Any:
    """The source tree, read by the engine - the tests' own reading of the same file."""
    return open_root(str(path))["t"]


# -- the answers, worked out a second time, without the macro ------------------------------


def _plotted(tree: Any, expression: str, cut: str, bins: tuple[int, float, float] = BINS) -> Any:
    """The histogram the viewer's plot gesture books: ``TTree::Draw`` with explicit binning."""
    return draw(tree, expression, cut, bins=bins)


def _fitted_background(tree: Any, expression: str, cut: str,
                       sidebands: tuple[tuple[float, float], ...] | None) -> tuple[Any, float]:
    """The background a side-band study fits, and what it says one bin of the window holds.

    The side bins only are points of the fitted graph - the window's own bins are not, so
    their emptiness can tell the fit nothing - and a function fitted to bin contents is
    calibrated in counts, so its integral is divided by the bin width.
    """
    histogram = _plotted(tree, expression, cut)
    edges = np.asarray(histogram.edges())
    centres = (edges[:-1] + edges[1:]) / 2
    counts = np.asarray(histogram.values())
    kept = _side_bins(centres, sidebands)
    sides = Graph.new("background", centres[kept], counts[kept], yerr=np.sqrt(counts[kept]))
    sides.fit("expo")
    width = (BINS[2] - BINS[1]) / BINS[0]
    fitted = sides.functions[-1]
    return fitted, float(fitted.integral(*WINDOW)) / width


def _side_bins(centres: np.ndarray[Any, Any],
               sidebands: tuple[tuple[float, float], ...] | None) -> np.ndarray[Any, Any]:
    """Which bin centres are the background's: outside the window, or inside a named band."""
    if sidebands is None:
        return (centres < WINDOW[0]) | (centres >= WINDOW[1])
    kept = np.zeros(len(centres), dtype=bool)
    for low, high in sidebands:
        kept |= (centres >= low) & (centres < high)
    return kept


def _side_integral(fitted: Any, sidebands: tuple[tuple[float, float], ...] | None) -> float:
    """The background's integral over the side bands, which the window's own is scaled by."""
    if sidebands is not None:
        return sum(float(fitted.integral(low, high)) for low, high in sidebands)
    return float(fitted.integral(BINS[1], WINDOW[0])) + float(fitted.integral(WINDOW[1], BINS[2]))


def _in_window(tree: Any, expression: str, cut: str) -> int:
    """How many entries the selection leaves inside the window: an exact count."""
    values = np.asarray(tree.arrays([expression], 0, None, cut=cut)[expression], dtype=float)
    return int(((values >= WINDOW[0]) & (values < WINDOW[1])).sum())


def _session(path: Path) -> Session:
    """A session with two cuts switched on, one off, and one step of every kind.

    The answers the steps record are the ones the viewer would have found, worked out here
    with the engine, so the macro's comment and the macro's replay can be read as one.
    """
    tree = _tree(path)
    fitted, expected = _fitted_background(tree, "m", CUT, None)
    peak = _plotted(tree, "m", CUT).fit("gaus", "", FIT)
    return Session(
        file=str(path),
        tree="t",
        cuts=[
            NamedCut(AWKWARD, FIRST),
            NamedCut("switched off", "q > 3", enabled=False),
            NamedCut("pt", SECOND),
        ],
        steps=[
            PlotStep(expression="m", cut=CUT, bins=BINS[0], low=BINS[1], high=BINS[2]),
            PeakStep(
                expression="m",
                cut=CUT,
                bins=BINS[0],
                low=BINS[1],
                high=BINS[2],
                model="gaus",
                option="",
                fit_range=FIT,
                parameters=tuple(float(one) for one in peak.parameters),
                errors=tuple(float(one) for one in peak.errors),
                chi2=float(peak.chi2),
                ndf=int(peak.ndf),
            ),
            SidebandStep(
                expression="m",
                cut=CUT,
                bins=BINS[0],
                low=BINS[1],
                high=BINS[2],
                window=WINDOW,
                sidebands=None,
                model="expo",
                observed=float(_in_window(tree, "m", CUT)),
                expected=expected,
            ),
            SubtractStep(
                target="pt",
                expression="m",
                cut=CUT,
                bins=BINS[0],
                low=BINS[1],
                high=BINS[2],
                target_bins=40,
                target_low=0.0,
                target_high=40.0,
                window=WINDOW,
                sidebands=None,
                model="expo",
                scale=float(fitted.integral(*WINDOW)) / _side_integral(fitted, None),
            ),
            SaveStep(path="pass.root", cut=CUT, columns=("m", "q"), failed=False),
        ],
    )


def _variant(path: Path) -> Session:
    """The same tree studied the other way round: named side bands, no fit range, and the
    entries a cut *removes* saved instead of the ones it keeps."""
    tree = _tree(path)
    bands = ((0.0, WINDOW[0]), (WINDOW[1], 20.0))
    fitted, expected = _fitted_background(tree, "m", f"({FIRST})", bands)
    whole = _plotted(tree, "m", f"({FIRST})", (60, 0.0, 20.0)).fit("gaus")
    return Session(
        file=str(path),
        tree="t",
        cuts=[NamedCut("q", "q >= 1")],
        steps=[
            PeakStep(
                expression="m",
                cut=f"({FIRST})",
                bins=60,
                low=0.0,
                high=20.0,
                model="gaus",
                option="",
                fit_range=None,
                parameters=tuple(float(one) for one in whole.parameters),
                errors=tuple(float(one) for one in whole.errors),
                chi2=float(whole.chi2),
                ndf=int(whole.ndf),
            ),
            SidebandStep(
                expression="m",
                cut=f"({FIRST})",
                bins=BINS[0],
                low=BINS[1],
                high=BINS[2],
                window=WINDOW,
                sidebands=bands,
                model="expo",
                observed=float(_in_window(tree, "m", f"({FIRST})")),
                expected=expected,
            ),
            SubtractStep(
                target="pt",
                expression="m",
                cut=f"({FIRST})",
                bins=BINS[0],
                low=BINS[1],
                high=BINS[2],
                target_bins=40,
                target_low=0.0,
                target_high=40.0,
                window=WINDOW,
                sidebands=bands,
                model="expo",
                scale=float(fitted.integral(*WINDOW)) / _side_integral(fitted, bands),
            ),
            SaveStep(path="failed.root", cut=f"({FIRST})", columns=None, failed=True),
        ],
    )


# -- the macro, written and run ------------------------------------------------------------


def _replay(held: Path, session: Session, name: str) -> tuple[str, str, str]:
    """Write the session's macro, run it in-process exactly as ``xrdroot run`` does, and
    return its text, the file it wrote, and what it printed."""
    macro = write_macro(session, held / f"{name}.C")
    printed = io.StringIO()
    here = os.getcwd()
    os.chdir(held)
    try:
        with contextlib.redirect_stdout(printed):
            run(macro, use_cache=False)
    finally:
        os.chdir(here)
    written = str(held / f"{name}_out.root")
    return Path(macro).read_text(encoding="utf-8"), written, printed.getvalue()


@contextlib.contextmanager
def _kept_quiet(held: Path) -> Iterator[None]:
    """The translator's cache kept inside the test's own directory, not the user's."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(cache.ENVIRONMENT, str(held / "cache"))
        yield


@pytest.fixture(scope="module")
def replayed(tmp_path_factory: pytest.TempPathFactory, data: Path) -> tuple[str, str, str]:
    """The session's macro, written and run once: its text, its file, and its own words."""
    held = tmp_path_factory.mktemp("replay")
    with _kept_quiet(held):
        return _replay(held, _session(data), "replay")


@pytest.fixture(scope="module")
def variant(tmp_path_factory: pytest.TempPathFactory, data: Path) -> tuple[str, str, str]:
    """The other flavours of every step, written and run once."""
    held = tmp_path_factory.mktemp("variant")
    with _kept_quiet(held):
        return _replay(held, _variant(data), "varied")


def _figure(printed: str, pattern: str) -> tuple[float, ...]:
    """The numbers a printf line said, found by the words around them."""
    found = re.search(pattern, printed)
    assert found is not None, printed
    return tuple(float(one) for one in found.groups())


# -- what the macro said and wrote ---------------------------------------------------------


def test_the_macro_is_named_after_its_file_and_defaults_to_the_session(
    replayed: tuple[str, str, str], data: Path,
) -> None:
    text, _written, _printed = replayed
    assert "void replay(" in text  # `root -l -b -q replay.C` finds the function by its stem
    assert f'const char *file = "{data}",' in text
    assert 'const char *tree = "t",' in text
    assert 'const char *output = "replay_out.root") {' in text


def test_a_cut_name_with_a_quote_and_a_backslash_survives_c(
    replayed: tuple[str, str, str],
) -> None:
    _text, written, _printed = replayed
    with open_root(written) as held:
        names = list(held["cut_results"].arrays(["cut"], 0, None)["cut"])
    assert names == [AWKWARD, "pt"]  # the switched-off cut is not part of the flow


def test_the_cut_flow_is_the_flow_the_enabled_cuts_make(
    replayed: tuple[str, str, str], data: Path,
) -> None:
    _text, written, printed = replayed
    arrays = _tree(data).arrays(["m", "pt", "q"], 0, None)
    first = arrays["m"] > 3.0
    both = first & (arrays["pt"] > 10.0) & (arrays["q"] >= 1)
    with open_root(written) as held:
        flow = held["cut_results"].arrays(["passed", "failed"], 0, None)
    assert list(flow["passed"]) == [int(first.sum()), int(both.sum())]
    assert list(flow["failed"]) == [
        len(first) - int(first.sum()),
        int(first.sum()) - int(both.sum()),
    ]
    # The macro prints the same flow it filled, in the format the design fixes.
    assert f"cut {AWKWARD:<20} passed {int(first.sum())} failed " in printed


def test_the_pass_is_the_entries_the_selection_keeps(
    replayed: tuple[str, str, str], data: Path,
) -> None:
    _text, written, _printed = replayed
    arrays = _tree(data).arrays(["m", "pt", "q"], 0, None)
    kept = arrays["m"] > 3.0
    kept &= (arrays["pt"] > 10.0) & (arrays["q"] >= 1)
    with open_root(written) as held:
        assert held["t"].num_entries == int(kept.sum())  # the pass, under the source's name


def test_every_plot_step_is_the_histogram_the_viewer_booked(
    replayed: tuple[str, str, str], data: Path,
) -> None:
    _text, written, _printed = replayed
    booked = _plotted(_tree(data), "m", CUT)
    with open_root(written) as held:
        np.testing.assert_array_equal(held["h0_m"].values(), booked.values())


def test_the_saved_step_keeps_the_columns_it_was_given(
    replayed: tuple[str, str, str], data: Path,
) -> None:
    _text, written, _printed = replayed
    with open_root(written) as held:
        saved = held["t_0"]  # the source tree's name and the step's own index
        assert sorted(saved.arrays(["m", "q"], 0, None)) == ["m", "q"]
        arrays = _tree(data).arrays(["m", "pt", "q"], 0, None)
        kept = arrays["m"] > 3.0
        kept &= (arrays["pt"] > 10.0) & (arrays["q"] >= 1)
        assert saved.num_entries == int(kept.sum())


def test_the_peak_the_macro_reports_is_the_engines_fit_of_the_same_histogram(
    replayed: tuple[str, str, str], data: Path,
) -> None:
    _text, _written, printed = replayed
    # The same histogram, fitted by the engine the macro runs on: one minimiser, one answer,
    # but the macro prints six significant figures, so this is a tolerance and not equality.
    fitted = _plotted(_tree(data), "m", CUT).fit("gaus", "", FIT)
    for position in range(3):
        value, error = _figure(printed, rf"peak gaus p{position} = (\S+) \+- (\S+)")
        assert value == pytest.approx(float(fitted.parameters[position]), rel=1e-5)
        assert error == pytest.approx(float(fitted.errors[position]), rel=1e-5)
    chi2, ndf = _figure(printed, r"peak gaus chi2/ndf = (\S+) / (\d+)")
    assert chi2 == pytest.approx(float(fitted.chi2), rel=1e-5)
    assert ndf == fitted.ndf
    # The peak is where the data was built, so the fit is a fit and not a tautology: the
    # background under it pulls the mean down and the width out by a few per cent, which is
    # why this is a loose tolerance rather than the exactness a bare peak would allow.
    assert float(fitted.parameters[1]) == pytest.approx(5.0, abs=0.05)
    assert float(fitted.parameters[2]) == pytest.approx(0.3, abs=0.06)


def test_the_side_band_counts_are_exact_and_its_expectation_the_engines(
    replayed: tuple[str, str, str], data: Path,
) -> None:
    _text, _written, printed = replayed
    recorded = _session(data).steps[2]
    assert isinstance(recorded, SidebandStep)
    observed, expected = _figure(printed, r"sideband m observed (\S+) expected (\S+)")
    # A count is printed whole; the expectation is a fit read off at six significant figures,
    # so it is held to the viewer's own number rather than to the digit.
    assert observed == recorded.observed == float(_in_window(_tree(data), "m", CUT))
    assert expected == pytest.approx(recorded.expected, rel=1e-5)


def test_the_subtractions_scale_is_the_backgrounds_share_of_the_window(
    replayed: tuple[str, str, str], data: Path,
) -> None:
    _text, _written, printed = replayed
    recorded = _session(data).steps[3]
    assert isinstance(recorded, SubtractStep)
    assert _figure(printed, r"subtract pt scale (\S+)")[0] == pytest.approx(
        recorded.scale, rel=1e-5)


def test_the_other_flavours_of_every_step_run_and_write_what_they_promised(
    variant: tuple[str, str, str], data: Path,
) -> None:
    _text, written, printed = variant
    assert "peak gaus p1 =" in printed  # a fit over the whole axis, no range given
    assert "sideband m observed" in printed  # named side bands, fitted and read off
    assert "subtract pt scale" in printed
    tree = _tree(data)
    passing = int((tree.arrays(["m"], 0, None)["m"] > 3.0).sum())
    with open_root(written) as held:
        failed = held["t_0"]  # the step saved what its cut removes, every column of it
        assert failed.num_entries == tree.num_entries - passing
        assert sorted(failed.arrays(["m", "pt", "q"], 0, None)) == ["m", "pt", "q"]


def test_a_session_with_no_cut_switched_on_exports_a_flow_with_no_rows(tmp_path: Path) -> None:
    session = Session(file="data.root", tree="t", cuts=[NamedCut("off", "m > 1", enabled=False)])
    text = Path(write_macro(session, tmp_path / "plain.C")).read_text(encoding="utf-8")
    assert "const char *names[]" not in text  # nothing to loop over
    assert "results.Write();  // no cut is switched on, so the flow is empty" in text
    assert 'void plain(const char *file = "data.root",' in text
    assert 'const char *output = "plain_out.root") {' in text


def test_the_output_file_is_named_by_the_caller_when_one_is_given(tmp_path: Path) -> None:
    session = Session(file="data.root", tree="t")
    macro = write_macro(session, tmp_path / "named.C", "elsewhere.root")
    text = Path(macro).read_text(encoding="utf-8")
    assert macro == str(tmp_path / "named.C")
    assert 'const char *output = "elsewhere.root") {' in text


def test_every_embedded_string_is_escaped_for_c(tmp_path: Path) -> None:
    session = Session(
        file='a "quoted" file.root',
        tree="t\tx",
        cuts=[NamedCut('one "two" \\ three\nfour', 'q == "x"')],
        steps=[PlotStep(expression='m\nThe "x"', cut='q == "x"', bins=4, low=0.0, high=2.0)],
    )
    text = Path(write_macro(session, tmp_path / "escape.C")).read_text(encoding="utf-8")
    assert '"a \\"quoted\\" file.root"' in text
    assert '"t\\tx"' in text
    assert '"one \\"two\\" \\\\ three\\nfour"' in text
    assert 't->Draw("m\\nThe \\"x\\">>h0_m_The__x_(4,0.0,2.0)"' in text


def test_a_histogram_name_keeps_only_ascii_letters_and_digits(tmp_path: Path) -> None:
    # A C++ identifier is ASCII: an expression written in Greek, as a true mass often is,
    # has to become underscores or the compiler refuses the name the macro books.
    session = Session(
        file="d.root",
        tree="t",
        # \u03b3 written as an escape: the character is the point, not the glyph in the file
        steps=[PlotStep(expression="m_1 \u03b3(2)", cut="", bins=2, low=0.0, high=1.0)],
    )
    text = Path(write_macro(session, tmp_path / "names.C")).read_text(encoding="utf-8")
    assert ">>h0_m_1___2_(2,0.0,1.0)" in text


def test_a_study_made_under_no_selection_replays_on_every_entry(
    tmp_path: Path, data: Path,
) -> None:
    # A side band or a subtraction made before any cut was kept records an empty cut;
    # the window and the side bands must then stand alone, not dangle after an "&&".
    studies: list[Step] = [replace(step, cut="") for step in _variant(data).steps
               if isinstance(step, SidebandStep | SubtractStep)]
    session = Session(file=str(data), tree="t", steps=studies)
    with _kept_quiet(tmp_path):
        _text, _written, printed = _replay(tmp_path, session, "uncut")
    observed, = _figure(printed, r"sideband m observed (\S+) ")
    assert observed == _in_window(_tree(data), "m", "1")  # "1" keeps every entry
    assert "subtract pt scale" in printed


@pytest.mark.parametrize("stem", ["export", "class", "int"])
def test_a_macro_file_named_for_a_reserved_word_is_refused(tmp_path: Path, stem: str) -> None:
    with pytest.raises(UnsupportedFeatureError, match="rename the file"):
        write_macro(Session(file="data.root", tree="t"), tmp_path / f"{stem}.C")
    assert not (tmp_path / f"{stem}.C").exists()


def test_the_macro_text_is_the_text_write_macro_puts_in_the_file(
    data: Path, tmp_path: Path,
) -> None:
    session = _session(data)
    written = write_macro(session, tmp_path / "replay.C")
    assert macro_text(session, "replay") == Path(written).read_text(encoding="utf-8")


def test_the_macro_text_says_what_output_the_macro_writes(tmp_path: Path) -> None:
    session = Session(file="data.root", tree="t")
    assert 'const char *output = "cuts_out.root") {' in macro_text(session, "cuts")
    assert '"elsewhere.root") {' in macro_text(session, "cuts", "elsewhere.root")


@pytest.mark.parametrize("stem", ["variant", "int"])
def test_the_macro_text_refuses_a_reserved_stem_as_the_file_would(stem: str) -> None:
    with pytest.raises(UnsupportedFeatureError, match="rename the file"):
        macro_text(Session(file="data.root", tree="t"), stem)


# -- a peak step that recorded where its fit started ---------------------------------------


@pytest.fixture(scope="module")
def seeded(
    data: Path, tmp_path_factory: pytest.TempPathFactory,
) -> tuple[str, str, str, Session]:
    """A session whose peak steps are seeded sums, written and run once.

    The steps are the viewer's own, from the viewer's own fits: one over a range and one over
    the whole axis, so both endings of a booked ``TF1`` are in the macro. The answers are the
    engine's, and the macro is run on the same engine, so what its printf says is the step's
    own numbers at six significant figures rather than a second opinion.
    """
    viewer = TTreeViewer(open_root(str(data))["t"])
    viewer.fit("m", "gaus(0)+expo(3)", fit_range=(3.0, 9.0), bins=400, low=0.0, high=20.0)
    viewer.fit("m", "gaus(0)+pol1(3)", bins=400, low=0.0, high=20.0)
    session = Session(file=str(data), tree="t", steps=list(viewer.session.steps))
    assert all(isinstance(step, PeakStep) and step.initial for step in session.steps)
    held = tmp_path_factory.mktemp("seeded")
    with _kept_quiet(held):
        return (*_replay(held, session, "seeded"), session)


def test_a_seeded_peak_step_books_a_named_function_at_the_viewers_start(
    seeded: tuple[str, str, str, Session], data: Path,
) -> None:
    text, _written, _printed, session = seeded
    first, second = session.steps
    assert '    TF1 *pk0 = new TF1("pk0", "gaus(0)+expo(3)", 3.0, 9.0);' in text
    assert '    pk0->SetParameter(3, ' in text  # one call each: SetParameters takes eleven
    assert '    h0_m->Fit(pk0, "L R Q", "", 3.0, 9.0);' in text
    assert 'GetFunction("gaus(0)+expo(3)")' not in text  # read back from the booked TF1
    # A step that recorded no range is booked and fitted over the histogram's own axis.
    assert '    TF1 *pk1 = new TF1("pk1", "gaus(0)+pol1(3)", 0.0, 20.0);' in text
    assert '    h1_m->Fit(pk1, "L R Q", "", 0.0, 20.0);' in text
    assert first.fit_range == (3.0, 9.0) and second.fit_range is None


def test_the_seeded_macro_reports_the_numbers_the_viewer_found(
    seeded: tuple[str, str, str, Session], data: Path,
) -> None:
    _text, _written, printed, session = seeded
    for step in session.steps:
        assert isinstance(step, PeakStep)
        found = re.findall(rf"peak {re.escape(step.model)} p(\d+) = (\S+) \+- (\S+)", printed)
        assert len(found) == len(step.parameters)  # one line per parameter, in order
        for position, (said, value, error) in enumerate(found):
            assert int(said) == position
            assert float(value) == pytest.approx(step.parameters[position], rel=1e-5)
            assert float(error) == pytest.approx(float(step.errors[position]), rel=1e-5)


def test_a_plot_step_made_in_a_named_chart_carries_the_line_root_would_draw_it_with() -> None:
    """The comment is what tells a reader who wants the lego back how to ask for it: the
    booking beside it is the histogram the numbers are read from, and the two are not the same
    picture."""
    session = Session(
        file="events.root", tree="t",
        steps=[PlotStep(expression="pt:m", cut="m > 3", bins=30, low=0.0, high=16.0,
                        chart="LEGO2")],
    )  # fmt: skip
    text = macro_text(session, "charts")
    assert '    // drawn as: tree->Draw("pt:m", s0.Data(), "LEGO2");' in text


def test_a_plot_step_drawn_the_default_way_carries_no_chart_comment() -> None:
    session = Session(steps=[PlotStep(expression="m", cut="", bins=10, low=0.0, high=1.0)])
    assert "drawn as" not in macro_text(session, "plain")


def test_a_chart_step_replays_its_booking_and_prints_nothing_of_its_own(
    tmp_path: Path, data: Path,
) -> None:
    session = Session(
        file=str(data), tree="t",
        steps=[PlotStep(expression="m", cut="", bins=20, low=0.0, high=20.0, chart="LEGO2")],
    )  # fmt: skip
    with _kept_quiet(tmp_path):
        text, written, printed = _replay(tmp_path, session, "charting")
    assert "drawn as" in text and printed.strip() == ""
    with open_root(written) as held:
        assert held["h0_m"].axes[0].nbins == 20


# -- a fit made to regions, which ROOT's one range cannot say ---------------------------------


def _estimate(printed: str) -> Any:
    """The gap's own line in what the macro printed: its two ends and its four numbers."""
    return re.search(
        r"between (\S+) and (\S+): observed (\d+) background (\S+) \+- (\S+) "
        r"signal (\S+) \+- (\S+)",
        printed,
    )


@pytest.fixture(scope="module")
def banded(
    data: Path, tmp_path_factory: pytest.TempPathFactory,
) -> tuple[str, str, str, Any]:
    """The macro of a fit made to two side bands, written and run once, and what it printed.

    The session is the workbench's own - the same object the window exports - so what is run
    here is the macro a reader would get, over the side-band study the pad shows: an
    exponential fitted to two regions and to nothing between them, and the estimate that gap
    stands for.
    """
    from xrdroot.gui.bench.workbench import Workbench

    workbench = Workbench()
    workbench.open(data)
    workbench.activate(f"{Path(data).name}:t/m")
    workbench.show("m", bins=400, low=0.0, high=20.0)
    workbench.add_region(2.0, 4.0)
    workbench.add_region(6.0, 9.0)
    kept = workbench.fit("Exponential")
    assert kept.kind == "fit"
    held = tmp_path_factory.mktemp("banded")
    with _kept_quiet(held):
        return (*_replay(held, workbench.viewer.session, "banded"), workbench)


def test_a_fit_over_regions_rejects_the_bins_between_them(
    banded: tuple[str, str, str, Any],
) -> None:
    """ROOT's ``TF1::RejectPoint`` is how a function says a bin is not the fit's business.

    The booked function covers the range the fit is made over - the entries' own span inside the
    axis the pad drew, since the bins a rounded axis pads past the data are not the fit's - and
    it says which bins those are, so that the gaps between them take no part.
    """
    text, _written, _printed, bench = banded
    span = bench.viewer.session.steps[-1].fit_range
    assert span is not None and 0.0 < span[0] < span[1] < 20.0
    low, high = repr(float(span[0])), repr(float(span[1]))
    assert f'TF1 *pk0 = new TF1("pk0", reject0, {low}, {high}, 2);' in text
    assert f'h0_m->Fit(pk0, "S Q B", "", {low}, {high});' in text
    assert "double reject0(double *x, double *p) {" in text
    assert "if (!((x[0] >= 2.0 && x[0] < 4.0) || (x[0] >= 6.0 && x[0] < 9.0)))" in text
    assert "TF1::RejectPoint(); return 0.0;" in text
    assert "return exp(p[0]+p[1]*x[0]);" in text


def test_a_fit_over_regions_sets_the_seed_and_the_bounds_the_viewer_used(data: Path) -> None:
    """A fit's answer depends on its start and on its bounds, so a replay carries both."""
    step = PeakStep(
        expression="m", cut="", bins=400, low=0.0, high=20.0,
        model="gaus(0)+pol1(3)", option="Q B", fit_range=None,
        parameters=(10.0, 5.0, 0.3, 1.0, -0.1), errors=(0.1, 0.01, 0.01, 0.01, 0.001),
        chi2=1.0, ndf=1, initial=(10.0, 5.0, 0.3, 1.0, -0.1),
        regions=((2.0, 4.0), (6.0, 9.0)),
        limits=((0.0, 1000.0), (0.0, 20.0), (0.05, 19.95), None, None),
        body="p[0]*exp(-0.5*((x[0]-p[1])/p[2])*((x[0]-p[1])/p[2])) + (p[3]+p[4]*x[0])",
    )  # fmt: skip
    text = macro_text(Session(file=str(data), tree="t", steps=[step]), "seeded")
    assert "    pk0->SetParameter(0, 10.0);" in text
    assert "    pk0->SetParLimits(1, 0.0, 20.0);" in text
    assert "SetParLimits(3, " not in text  # an unbounded parameter is left unbounded
    assert 'h0_m->Fit(pk0, "S Q B", "", 0.0, 20.0);' in text
    assert "    return p[0]*exp(-0.5*((x[0]-p[1])/p[2])*" in text


def test_the_macro_works_out_the_side_band_estimate_for_itself(
    banded: tuple[str, str, str, Any],
) -> None:
    """Observed, background and signal, and the two errors, as the result card prints them.

    The background's error is the integral's gradient times the covariance the fit found, and
    the signal's is that and the observed count's in quadrature - the note's ``+- 59`` and
    ``+- 200``.
    """
    _text, _written, printed, _bench = banded
    found = _estimate(printed)
    assert found is not None, printed
    assert (float(found[1]), float(found[2])) == (4.0, 6.0)
    observed, background, error = (float(found[3]), float(found[4]), float(found[5]))
    signal, spread = float(found[6]), float(found[7])
    assert error > 0.0
    assert signal == pytest.approx(observed - background, rel=1e-3)
    assert spread == pytest.approx(math.sqrt(error**2 + observed), rel=1e-3)


def test_the_macro_and_the_result_card_say_the_same_numbers(
    banded: tuple[str, str, str, Any],
) -> None:
    """The card under the tiles and the macro are one answer, to the digits each shows.

    A replay that answered differently would not be a replay, so what ROOT prints is held against
    the sentence the window prints for the same gap: the card is the note's own rounding of the
    five numbers the macro worked out for itself, so a background the macro put somewhere else
    and a covariance it read differently both show up here.
    """
    _text, _written, printed, bench = banded
    came = _estimate(printed)
    assert came is not None, printed
    card = dict(bench.study.rows if bench.study else ())["Between 4 and 6"]
    assert card == _format.estimate(
        int(float(came[3])), float(came[4]), float(came[5]), float(came[6]), float(came[7])
    )


def test_the_macro_spends_one_helper_on_the_error_of_an_integral(
    banded: tuple[str, str, str, Any],
) -> None:
    """One helper however many gaps: ROOT's own ``TF1::IntegralError`` is not to be trusted."""
    text, _written, printed, _bench = banded
    assert text.count("double integral_error(TF1 *f, double low, double high") == 1
    assert "integral_error(shape0, 4.0, 6.0, cov0)" in text
    assert "TF1 *shape0 = new TF1(\"shape0\", \"expo\", 0.0, 20.0);" in text
    assert "background" in printed


def test_a_regions_step_without_the_cpp_it_was_fitted_from_is_refused(data: Path) -> None:
    """A step is data and a macro cannot invent the curve it did not record."""
    step = PeakStep(
        expression="m", cut="", bins=400, low=0.0, high=20.0, model="expo", option="Q B",
        fit_range=None, parameters=(1.0, 2.0), errors=(0.1, 0.2), chi2=1.0, ndf=1,
        initial=(1.0, 2.0), regions=((2.0, 4.0), (6.0, 9.0)),
    )
    session = Session(file=str(data), tree="t", steps=[step])
    with pytest.raises(UnsupportedFeatureError, match="the C\\+\\+ that function is"):
        macro_text(session, "nobody")


def test_two_regions_that_touch_have_no_gap_to_estimate(data: Path) -> None:
    """Bands that meet leave nothing between them, so the macro prints no estimate for it."""
    step = PeakStep(
        expression="m", cut="", bins=400, low=0.0, high=20.0, model="expo", option="Q B",
        fit_range=None, parameters=(1.0, 2.0), errors=(0.1, 0.2), chi2=1.0, ndf=1,
        initial=(1.0, 2.0), regions=((2.0, 4.0), (4.0, 6.0)), body="exp(p[0]+p[1]*x[0])",
    )
    text = macro_text(Session(file=str(data), tree="t", steps=[step]), "touching")
    assert "reject0" in text and "// Between " not in text


# -- the spline tile, replayed ----------------------------------------------------------------

#: The bands a spline is fitted to when a gap's estimate is what is being replayed.
BANDS = ((2.0, 4.0), (6.0, 9.0))


@pytest.fixture(scope="module")
def splined(
    data: Path, tmp_path_factory: pytest.TempPathFactory,
) -> tuple[str, str, str, Any]:  # fmt: skip
    """A spline fitted to two regions, its macro written and run, and the workbench that made it."""
    from xrdroot.gui.bench.workbench import Workbench

    workbench = Workbench()
    workbench.open(data)
    key = next(one.key for one in workbench.explorer.roots())
    workbench.activate(f"{key}:t")
    workbench.show("m", bins=60, low=0.0, high=20.0)
    workbench.add_region(*BANDS[0])
    workbench.add_region(*BANDS[1])
    kept = workbench.fit("Spline")
    assert kept.kind == "fit"
    held = tmp_path_factory.mktemp("splined")
    with _kept_quiet(held):
        return (*_replay(held, workbench.viewer.session, "splined"), workbench)


def test_a_spline_step_declares_root_s_own_spline_through_the_fitted_knots(
    splined: tuple[str, str, str, Any],
) -> None:
    """``TSpline3 spline("spline", x, y, n)`` and ``Draw("same")``, from the knots the fit found.

    The knots are written out at full precision because ROOT builds the coefficients from them:
    a macro that rounded them would draw a curve that is only nearly the one the reader kept.
    """
    text, _written, _printed, bench = splined
    step = bench.viewer.session.steps[-1]
    count = len(step.knots)
    assert '#include "TSpline.h"' in text
    assert f"    double kx0[{count}] = {{{float(step.knots[0])!r}," in text
    assert f'    TSpline3 spline0("spline0", kx0, ky0, {count});' in text
    assert '    spline0.Draw("same");' in text
    assert "h0_m->Draw(\"HIST\");" in text
    assert "spline0.Eval(at)" in text
    assert "double spline_piece(TSpline &s, double low, double high) {" in text


def test_the_macro_reads_the_curve_the_workbench_drew_at_ten_points(
    splined: tuple[str, str, str, Any],
) -> None:
    """The values the macro prints are the workbench's own curve, to the last digit.

    ``Eval`` is ROOT's spline reading ROOT's coefficients, and the workbench's curve is the same
    table read here, so the two agreeing is what makes the replay a replay. Run in xrdroot's
    translator rather than in ROOT, this is a check every commit can afford.
    """
    _text, _written, printed, bench = splined
    step = bench.viewer.session.steps[-1]
    curve = Spline(CUBIC, np.asarray(step.knots), np.asarray(step.heights))
    read = [(float(at), float(value)) for at, value in
            re.findall(r"spline m at (\S+) = (\S+)", printed)]  # fmt: skip
    assert len(read) == 10
    for at, value in read:
        assert value == pytest.approx(float(curve.Eval(at)), rel=1e-12)


def test_the_macro_works_out_a_spline_s_side_band_estimate_for_itself(
    splined: tuple[str, str, str, Any],
) -> None:
    """The gap's background is the spline's integral there, its error the covariance's doing."""
    _text, _written, printed, bench = splined
    came = _estimate(printed)
    assert came is not None, printed
    assert (float(came[1]), float(came[2])) == (BANDS[0][1], BANDS[1][0])
    card = dict(bench.study.rows if bench.study else ())["Between 4 and 6"]
    assert card == _format.estimate(
        int(float(came[3])), float(came[4]), float(came[5]), float(came[6]), float(came[7])
    )
    assert float(came[5]) > 0.0  # an error the covariance put there, not a nought


def test_the_workbench_model_is_root_s_tspline5_and_the_macro_declares_that(
    data: Path,
) -> None:
    """A quintic is ROOT's other spline, and the step names the class the macro must declare."""
    from xrdroot.gui.bench.workbench import Workbench

    workbench = Workbench()
    workbench.open(data)
    key = next(one.key for one in workbench.explorer.roots())
    workbench.activate(f"{key}:t")
    workbench.show("m", bins=40, low=0.0, high=20.0)
    workbench.set_spline_kind("quintic")
    assert workbench.fit("Spline").kind == "fit"
    text = macro_text(workbench.viewer.session, "quintic")
    assert "TSpline5 spline0(\"spline0\", kx0, ky0," in text


def test_a_spline_of_an_order_root_does_not_have_is_refused(data: Path) -> None:
    """A step is data, and a macro cannot declare a class ROOT has never heard of."""
    step = SplineStep(
        expression="m", cut="", bins=40, low=0.0, high=20.0,
        knots=(2.0, 5.0, 18.0), heights=(10.0, 90.0, 3.0), errors=(1.0, 3.0, 1.0),
        chi2=1.0, ndf=37, fit_range=None, shape="biquadratic",
    )  # fmt: skip
    session = Session(file=str(data), tree="t", steps=[step])
    with pytest.raises(UnsupportedFeatureError, match="a spline is cubic or quintic"):
        macro_text(session, "orders")


def test_a_spline_over_regions_without_its_covariance_is_refused(data: Path) -> None:
    """A background without its error is half an estimate, so the step must carry the matrix."""
    step = SplineStep(
        expression="m", cut="", bins=40, low=0.0, high=20.0,
        knots=(2.0, 3.5, 6.5, 8.0), heights=(10.0, 6.0, 4.0, 3.0),
        errors=(1.0, 1.0, 1.0, 1.0), chi2=1.0, ndf=36, fit_range=None, regions=BANDS,
    )  # fmt: skip
    session = Session(file=str(data), tree="t", steps=[step])
    with pytest.raises(UnsupportedFeatureError, match="the covariance"):
        macro_text(session, "uncertain")


def test_a_spline_with_one_region_prints_no_estimate_and_no_covariance(data: Path) -> None:
    """One region bounds no gap, so there is nothing between two of them to estimate."""
    step = SplineStep(
        expression="m", cut="", bins=40, low=0.0, high=20.0,
        knots=(2.0, 5.0, 18.0), heights=(10.0, 90.0, 3.0), errors=(1.0, 3.0, 1.0),
        chi2=1.0, ndf=37, fit_range=None, regions=((2.0, 6.0),),
    )  # fmt: skip
    text = macro_text(Session(file=str(data), tree="t", steps=[step]), "oneband")
    assert "spline_integral(" in text and "// Between " not in text
    assert "cov0" not in text and "double width0" not in text


def test_two_spline_bands_that_touch_have_no_gap_to_estimate(data: Path) -> None:
    """Bands that meet leave nothing between them, so the spline macro prints no estimate."""
    step = SplineStep(
        expression="m", cut="", bins=40, low=0.0, high=20.0,
        knots=(2.0, 4.0, 6.0, 8.0), heights=(10.0, 6.0, 4.0, 3.0),
        errors=(1.0, 1.0, 1.0, 1.0), chi2=1.0, ndf=36, fit_range=None,
        regions=((2.0, 4.0), (4.0, 6.0)),
        covariance=((1.0, 0.0, 0.0, 0.0), (0.0, 1.0, 0.0, 0.0), (0.0, 0.0, 1.0, 0.0),
                    (0.0, 0.0, 0.0, 1.0)),
    )  # fmt: skip
    text = macro_text(Session(file=str(data), tree="t", steps=[step]), "meeting")
    assert "double cov0[4][4]" in text and "// Between " not in text



# -- a write may not land on the file the session replays ----------------------------------


def _naming(path: Path) -> Session:
    """The least a session can be and still name the file its macro replays: no steps at all."""
    return Session(file=str(path), tree="t")


def test_a_macro_may_not_be_written_over_the_file_its_session_replays(data: Path) -> None:
    before = data.read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        write_macro(_naming(data), data)
    assert data.read_bytes() == before


def test_a_macro_may_not_be_written_through_a_link_to_the_file_it_replays(
    data: Path, tmp_path: Path
) -> None:
    link = tmp_path / "link.root"
    link.symlink_to(data)
    before = data.read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        write_macro(_naming(data), link)
    assert data.read_bytes() == before


def test_a_macro_may_not_be_written_through_a_relative_spelling_of_its_source(
    data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    before = data.read_bytes()
    monkeypatch.chdir(data.parent)
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        write_macro(_naming(data), Path("study.root"))
    assert data.read_bytes() == before


def test_a_macros_output_may_not_be_the_file_it_replays(data: Path, tmp_path: Path) -> None:
    """A macro that writes its output over its own input would empty the sample it replays, so
    the export refuses to name one - and writes no macro at all."""
    before = data.read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="the macro's output file"):
        write_macro(_naming(data), tmp_path / "cuts.C", str(data))
    assert not (tmp_path / "cuts.C").exists()
    assert data.read_bytes() == before


def test_a_macros_output_naming_a_link_to_its_input_is_refused(
    data: Path, tmp_path: Path
) -> None:
    """The output is compared as the file it is, so the sample cannot be emptied through a
    link that spells its name differently."""
    link = tmp_path / "link.root"
    link.symlink_to(data)
    before = data.read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="the macro's output file"):
        write_macro(_naming(data), tmp_path / "cuts.C", str(link))
    assert not (tmp_path / "cuts.C").exists()
    assert data.read_bytes() == before


def test_a_macro_may_not_be_written_through_the_file_url_of_its_source(data: Path) -> None:
    """A view opened on a ``file://`` URL and a macro asked for as the path it wraps are the
    same file, and the export says so before the sample is opened for writing."""
    before = data.read_bytes()
    with pytest.raises(UnsupportedFeatureError, match="choose another name"):
        write_macro(_naming(data), data.as_uri())
    assert data.read_bytes() == before


def test_a_spline_s_step_is_one_line_in_the_step_list() -> None:
    """The Steps tab says what was kept in the words the tile is chosen by."""
    step = SplineStep(
        expression="m", cut="", bins=40, low=0.0, high=20.0,
        knots=(2.0, 5.0, 18.0), heights=(1.0, 2.0, 3.0), errors=(0.1, 0.1, 0.1),
        chi2=1.0, ndf=37, fit_range=None, shape="quintic",
    )  # fmt: skip
    assert _format.step_line(step) == "fit a quintic spline of 3 knots to m"
