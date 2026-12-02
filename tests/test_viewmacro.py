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
from xrdroot.pycint.execute import run
from xrdroot.pycxx import cache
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
