"""The workbench's export, end to end: press the buttons, export, run the macro, compare.

A viewer is driven through every gesture a session records — two cuts kept and one switched
off, a plot, a peak fit with a range, a side band, a subtraction and a saved pass — and then
:meth:`xrdroot.treeview.TTreeViewer.export_c` writes the macro that claims to replay it. The
macro is run in-process exactly as ``xrdroot run`` runs it, and its words and its file are
held against the viewer's own answers, each worked out a second time from the engine rather
than remembered from the macro's output.
"""

from __future__ import annotations

import contextlib
import io
import os
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from xrdroot import create, open_root
from xrdroot.pycint.execute import run
from xrdroot.pycxx import cache
from xrdroot.treeview import TTreeViewer
from xrdroot.viewsession import PeakStep, SidebandStep, SubtractStep

#: The plot's explicit binning: fine enough to resolve a peak of width 0.3.
BINS = (400, 0.0, 20.0)
#: Where the peak is, as the data was built: the window a side-band study reads off.
WINDOW = (4.5, 5.5)
#: The range the peak is fitted over: wide enough to hold the peak, too narrow to fit the
#: background's falling shoulder instead of it.
FIT = (4.4, 5.6)
#: The two cuts the studies are made under, and a third that is kept but switched off.
FIRST = "m > 3.0"
SECOND = "pt > 10.0"
SWITCHED_OFF = "q >= 1"
#: Both of the cuts that are so, as the viewer joins them.
SELECTION = f"({FIRST}) && ({SECOND})"


@pytest.fixture(scope="module")
def data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A gaussian peak on an exponential background, with a pt and a q to cut on."""
    rng = np.random.default_rng(23)
    background = 2.0 + rng.exponential(2.0, 2000)
    peak = rng.normal(5.0, 0.3, 800)
    mass = np.concatenate([background, peak])
    path = tmp_path_factory.mktemp("viewer-export") / "study.root"
    with create(str(path)) as held:
        held["t"] = {
            "m": mass,
            "pt": rng.exponential(20.0, len(mass)),
            "q": rng.integers(0, 5, len(mass)).astype(np.int32),
        }
    return path


def _worked(path: Path, held: Path) -> tuple[TTreeViewer, str, str, str]:
    """Every gesture of a session, its macro written and run.

    Returns the viewer that made it — whose session is the record being replayed — the
    path of the pass the viewer saved for itself, what the macro printed and the file the
    macro wrote.
    """
    viewer = TTreeViewer(open_root(str(path))["t"])
    viewer.add_cut("mass", FIRST).add_cut("pt", SECOND).add_cut("off", SWITCHED_OFF)
    viewer.enable("off", False)
    viewer.plot("m", bins=BINS[0], low=BINS[1], high=BINS[2])
    viewer.fit("m", "gaus", fit_range=FIT, bins=BINS[0], low=BINS[1], high=BINS[2])
    viewer.sideband("m", WINDOW, "expo", bins=BINS[0], low=BINS[1], high=BINS[2])
    viewer.subtract("pt", "m", WINDOW, model="expo", bins=BINS[0], low=BINS[1], high=BINS[2])
    passed = viewer.save_pass(held / "viewer-pass.root")
    macro = viewer.export_c(held / "cuts.C")
    printed = io.StringIO()
    here = os.getcwd()
    os.chdir(held)
    try:
        with contextlib.redirect_stdout(printed), _kept_quiet(held):
            run(macro, use_cache=False)
    finally:
        os.chdir(here)
    return viewer, passed, printed.getvalue(), str(held / "cuts_out.root")


@contextlib.contextmanager
def _kept_quiet(held: Path) -> Iterator[None]:
    """The translator's cache kept inside the test's own directory, not the user's."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv(cache.ENVIRONMENT, str(held / "cache"))
        yield


@pytest.fixture(scope="module")
def worked(
    tmp_path_factory: pytest.TempPathFactory, data: Path
) -> tuple[TTreeViewer, str, str, str]:
    """The session's macro, written and run once: the viewer, its pass, its words, its file."""
    return _worked(data, tmp_path_factory.mktemp("worked"))


def _step(viewer: TTreeViewer, kind: type) -> Any:
    """The one step of a kind a session holds — the record the macro replays."""
    found = [one for one in viewer.session.steps if isinstance(one, kind)]
    assert len(found) == 1, viewer.session.steps
    return found[0]


def _cut_lines(printed: str) -> list[tuple[str, int, int]]:
    """The cut flow the macro printed, one ``(name, passed, failed)`` per switched-on cut."""
    return [
        (name, int(passed), int(failed))
        for name, passed, failed in re.findall(
            r"^cut (\S+) +passed (\d+) failed (\d+)$", printed, re.MULTILINE
        )
    ]


def _figure(printed: str, pattern: str) -> tuple[float, ...]:
    """The numbers a printf line said, found by the words around them."""
    found = re.search(pattern, printed, re.MULTILINE)
    assert found is not None, printed
    return tuple(float(one) for one in found.groups())


# -- the flow and the pass -----------------------------------------------------------------


def test_the_macro_replays_the_cut_flow_the_viewer_showed(
    worked: tuple[TTreeViewer, str, str, str],
) -> None:
    viewer, _passed, printed, _written = worked
    flow = viewer.cascade()
    assert [name for name, _ in flow.cuts] == ["mass", "pt"]  # the switched-off cut is out
    reached = [flow.total, *flow.survivors[:-1]]
    assert _cut_lines(printed) == [
        (name, passed, alive - passed)
        for (name, _), passed, alive in zip(flow.cuts, flow.survivors, reached, strict=True)
    ]


def test_the_passes_entries_are_the_ones_the_viewer_saved(
    worked: tuple[TTreeViewer, str, str, str],
) -> None:
    viewer, passed, _printed, written = worked
    with open_root(passed) as mine, open_root(written) as theirs:
        assert theirs["t"].num_entries == mine["t"].num_entries
    # And it is the selection's count, not a coincidence: the last cut's survivors.
    assert viewer.cascade().survivors[-1] == open_root(passed)["t"].num_entries


def test_the_plot_histogram_holds_the_bins_the_viewer_booked(
    worked: tuple[TTreeViewer, str, str, str],
) -> None:
    viewer, _passed, _printed, written = worked
    booked = viewer.plot("m", bins=BINS[0], low=BINS[1], high=BINS[2], record=False)
    with open_root(written) as held:
        # Step 0 of the session is the plot, so `h0_m` is the histogram it stands for.
        replayed = held["h0_m"]
        assert np.asarray(replayed.values()) == pytest.approx(np.asarray(booked.values()))
        assert replayed.axes[0].nbins == BINS[0]


# -- the studies ---------------------------------------------------------------------------


def test_the_printed_peak_parameters_are_the_ones_the_step_recorded(
    worked: tuple[TTreeViewer, str, str, str],
) -> None:
    viewer, _passed, printed, _written = worked
    recorded = _step(viewer, PeakStep)
    assert recorded.cut == SELECTION
    # The macro prints six significant figures and the step holds the double, so this is a
    # tolerance on the printing rather than on the fit: one minimiser, one answer.
    for position, (value, error) in enumerate(
        zip(recorded.parameters, recorded.errors, strict=True)
    ):
        said, said_error = _figure(printed, rf"^peak gaus p{position} = (\S+) \+- (\S+)$")
        assert said == pytest.approx(value, rel=1e-5)
        assert said_error == pytest.approx(error, rel=1e-5)
    chi2, ndf = _figure(printed, r"^peak gaus chi2/ndf = (\S+) / (\d+)$")
    assert chi2 == pytest.approx(recorded.chi2, rel=1e-5)
    assert int(ndf) == recorded.ndf


def test_the_printed_side_band_counts_are_the_steps(
    worked: tuple[TTreeViewer, str, str, str],
) -> None:
    viewer, _passed, printed, _written = worked
    recorded = _step(viewer, SidebandStep)
    observed, expected, signal = _figure(
        printed, r"^sideband m observed (\S+) expected (\S+) signal (\S+)$"
    )
    # The observed count is a count, so it is exact; the expectation is a fit read off at six
    # significant figures, so it is held to the step's own double.
    assert observed == recorded.observed
    assert expected == pytest.approx(recorded.expected, rel=1e-5)
    assert signal == pytest.approx(recorded.observed - recorded.expected, rel=1e-5)


def test_the_printed_subtraction_scale_is_the_steps(
    worked: tuple[TTreeViewer, str, str, str],
) -> None:
    viewer, _passed, printed, _written = worked
    recorded = _step(viewer, SubtractStep)
    assert recorded.target == "pt"
    (scale,) = _figure(printed, r"^subtract pt scale (\S+)$")
    assert scale == pytest.approx(recorded.scale, rel=1e-5)


def test_the_export_returns_the_path_it_wrote(
    tmp_path: Path, data: Path,
) -> None:
    viewer = TTreeViewer(open_root(str(data))["t"])
    viewer.add_cut("mass", FIRST)
    written = viewer.export_c(tmp_path / "named.C", "elsewhere.root")
    assert written == str(tmp_path / "named.C")
    text = Path(written).read_text(encoding="utf-8")
    assert "void named(" in text
    assert 'const char *output = "elsewhere.root") {' in text
