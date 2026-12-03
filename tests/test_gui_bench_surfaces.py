"""Fitting two axes: the seeds, the refusals, the contours and the macro that replays them.

Everything here is checked against a picture whose answer is known before the fit is made - a
two-variable Gaussian generated at (5.0, 3.0) with widths of half a unit and three quarters, so
that a test which passes says the fitter found what was put there and a test which fails says
which of the four things a two-variable fit needs (a seed, a bound, a refusal, a box) went wrong.
The refusals are checked word for word, because a refusal is the whole of what a reader is told.
"""

from __future__ import annotations

import json
import math
from typing import Any

import numpy as np
import pytest

from xrdroot import create
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui.bench import _fits, _format, _surfaces, functions
from xrdroot.gui.bench._picture import cells_of
from xrdroot.gui.bench.plotdata import Cells
from xrdroot.gui.bench.workbench import CLICK_BINS, NO_SECOND_AXIS, NO_SURFACE_3D, Workbench
from xrdroot.hist import Histogram
from xrdroot.viewmacro import macro_text
from xrdroot.viewsession import Session, SurfaceStep

#: Where the generated peak is, how wide on each axis, and how many entries it is made of.
MEAN_X, MEAN_Y, SIGMA_X, SIGMA_Y, ENTRIES = 5.0, 3.0, 0.5, 0.75, 20_000

#: The box the picture is drawn over and the binning it is drawn with: fine enough that a peak
#: half a unit wide is several cells across, and coarse enough that a test's fits answer at once.
BOX = ((2.5, 7.5), (1.0, 5.0))
BINS = 20

#: The seed the generated file is written from, so that every run of these tests fits the same
#: cells: a chi-square that moved would say the file moved.
SEED = 2026


@pytest.fixture(autouse=True)
def _time_is_free(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every fit here is given all the time it needs: what it found is what is being tested.

    A two-variable fit is refused as ``does not fit`` when it takes longer than a tile's budget of
    this thread's CPU time, which is the right rule for a window and the wrong one for a test: the
    same fit runs several times slower on a machine with a hundred other builds on it. The budget
    itself is checked by ``test_a_two_variable_fit_that_takes_too_long_is_not_shown``, which makes
    the clock slow on purpose rather than waiting for a slow machine.
    """
    monkeypatch.setattr(_fits, "CLOCK", lambda: 0.0)


def _written(folder: Any, name: str, columns: dict[str, np.ndarray[Any, Any]]) -> str:
    """A file with one tree in it, written where a test may open it."""
    path = folder / name
    with create(str(path)) as held:
        held["t"] = columns
    return str(path)


#: How far from the picture's own axes a tilted peak's are, as a correlation: ``bigaus``'s sixth
#: parameter, and the one number an uncorrelated Gaussian cannot describe.
RHO = 0.4


@pytest.fixture(scope="module")
def peak(tmp_path_factory: pytest.TempPathFactory) -> str:
    """A two-variable Gaussian whose axes are the picture's, and a tilted one beside it.

    Two columns of one file: ``y`` is the peak a ``xygaus`` describes exactly - so a yield that
    came out short would be the fitter's fault and not the model's - and ``yt`` is the same peak
    tilted, which is what ``bigaus`` exists to say how far.
    """
    rng = np.random.default_rng(SEED)
    x = rng.normal(MEAN_X, SIGMA_X, ENTRIES)
    y = rng.normal(MEAN_Y, SIGMA_Y, ENTRIES)
    tilt = MEAN_Y + RHO * SIGMA_Y / SIGMA_X * (x - MEAN_X)
    tilted = tilt + rng.normal(0.0, SIGMA_Y * math.sqrt(1 - RHO**2), ENTRIES)
    return _written(tmp_path_factory.mktemp("peak"), "peak.root",
                    {"x": x, "y": y, "yt": tilted})  # fmt: skip


@pytest.fixture(scope="module")
def spread(tmp_path_factory: pytest.TempPathFactory) -> str:
    """A picture with no bump in it at all: a wedge, which no two-variable peak describes."""
    rng = np.random.default_rng(SEED + 1)
    x = rng.uniform(0.0, 10.0, 4_000)
    return _written(tmp_path_factory.mktemp("wedge"), "wedge.root",
                    {"x": x, "y": rng.exponential(1.0, 4_000)})  # fmt: skip


def _bench(path: str, pair: str = "y:x", bins: int | None = BINS) -> Workbench:
    """A workbench with ``pair`` drawn flat over :data:`BOX`, its own binning unless given one."""
    workbench = Workbench()
    workbench.open(path)
    workbench.activate(f"{path.rsplit('/', 1)[-1]}:t")
    workbench.plot_axes(pair)
    if bins is not None:
        workbench.show(pair, bins=bins)
    return workbench


def _cells(workbench: Workbench) -> tuple[Cells, Any]:
    """The cells the picture is painted with, and the box a fit is made over."""
    drawn = workbench._draw(workbench.expression, bins=workbench._booked(BINS))
    return cells_of(drawn), workbench._surface_box(cells_of(drawn))


def _fitted(workbench: Workbench, model: str | None = None) -> _surfaces.Tile:
    """One fit of the picture's cells, the way ``explore()`` makes it: the peak on the plane."""
    cells, box = _cells(workbench)
    text = _surfaces.formula("xygaus") if model is None else model
    return _surfaces.attempt(workbench.expression, cells, box, (), text)


# -- the table, the names and the formulas ---------------------------------------------------


def test_a_peak_stands_on_a_plane_because_that_is_what_a_line_is_in_two_variables() -> None:
    """The note's own formula, character for character: ``xygaus(0)+[5]+[6]*x+[7]*y``."""
    gaussian = _surfaces.shape_of("xygaus")
    assert gaussian is not None
    assert _surfaces.formula(gaussian) == "xygaus(0)+[5]+[6]*x+[7]*y"
    assert _surfaces.formula("bigaus") == "bigaus(0)+[6]+[7]*x+[8]*y"
    assert _surfaces.formula("xylandau") == "xylandau(0)+[5]+[6]*x+[7]*y"


def test_a_peak_asked_to_stand_on_nothing_is_fitted_alone() -> None:
    assert _surfaces.formula("xygaus", "nothing") == "xygaus"
    assert _surfaces.formula(_surfaces.shape_of("xygaus"), "") == "xygaus"


def test_a_function_of_the_whole_picture_stands_on_nothing() -> None:
    """A plane has nothing to stand on, and a formula a reader typed is left as it was typed."""
    assert _surfaces.formula("Plane", "a line") == _surfaces.PLANE
    assert _surfaces.formula("[0]*x+[1]*y") == "[0]*x+[1]*y"


def test_every_peak_is_offered_alone_and_on_the_plane() -> None:
    """The note's own first tiles - ``xygaus`` and a peak on a plane - are two of them."""
    assert [model for _, model in _surfaces.offered()] == [
        "xygaus", "xygaus(0)+[5]+[6]*x+[7]*y",
        "bigaus", "bigaus(0)+[6]+[7]*x+[8]*y",
        "xylandau", "xylandau(0)+[5]+[6]*x+[7]*y",
        _surfaces.PLANE, _surfaces.PARABOLOID, "xyexpo",
    ]  # fmt: skip
    assert [model for _, model in _surfaces.offered("nothing")] == [
        "xygaus", "bigaus", "xylandau", _surfaces.PLANE, _surfaces.PARABOLOID, "xyexpo",
    ]  # fmt: skip
    assert len(_surfaces.OFFERED) == len(_surfaces.offered()) == 9


def test_a_shape_is_read_by_either_of_its_two_names() -> None:
    assert _surfaces.shape_of("bigaus") is _surfaces.TILES[1]
    assert _surfaces.shape_of("Tilted Gaussian") is _surfaces.TILES[1]
    assert _surfaces.shape_of(_surfaces.TILES[1]) is _surfaces.TILES[1]
    assert _surfaces.shape_of("nonesuch") is None


def test_a_formula_is_read_for_the_shape_it_is_made_of() -> None:
    """A sum is no name of a shape and is a Gaussian all the same: that is what seeds it."""
    assert _surfaces.shape_in("xygaus(0)+[5]+[6]*x+[7]*y") is _surfaces.TILES[0]
    assert _surfaces.shape_in("xygaus") is _surfaces.TILES[0]
    assert _surfaces.shape_in("[0]*exp(-x/[1])") is None


def test_a_menu_s_words_stand_for_the_formula_a_tile_carries() -> None:
    """A plain name is fitted as the stand menu leaves it - on the plane - and ROOT's own name
    of a shape is a formula already, which a tile carries when the peak stands on nothing."""
    assert _surfaces.model_of("2-D Gaussian") == "xygaus(0)+[5]+[6]*x+[7]*y"
    assert _surfaces.model_of("xygaus") == "xygaus"
    assert _surfaces.model_of("Plane") == _surfaces.PLANE
    assert _surfaces.model_of("  [0]+[1]*x+[2]*y ") == "[0]+[1]*x+[2]*y"


def test_a_stand_this_menu_does_not_offer_is_refused_in_a_sentence() -> None:
    with pytest.raises(ValueError, match="choose one of the four the menu offers"):
        _surfaces.stands_on_a_plane("a saddle")


def test_a_file_just_opened_has_nothing_for_the_explorer_to_fit(peak: str) -> None:
    """A tree current and no column drawn is no picture: the explorer says nothing rather than
    raising into the face that asked."""
    workbench = Workbench()
    workbench.open(peak)
    assert workbench.viewer is not None and workbench.axes == ()
    assert workbench.explore() == ()


def test_a_picture_of_three_axes_says_why_it_offers_no_tile() -> None:
    """A function of two variables is fitted to two axes, and a cloud in space has three."""
    workbench = _bench(_three_axes(), "z:y:x", bins=None)
    tried = workbench.explore()
    assert len(tried) == 1 and not tried[0].ok and tried[0].reason == NO_SURFACE_3D
    assert "three expressions" in tried[0].reason and tried[0].reason.endswith("pair to fit")


def _three_axes() -> str:
    """A file of three columns, for the picture that has no two axes to fit."""
    import pathlib
    import tempfile

    folder = pathlib.Path(tempfile.mkdtemp())
    rng = np.random.default_rng(11)
    return _written(folder, "cloud.root", {
        "x": rng.normal(0.0, 1.0, 500), "y": rng.normal(0.0, 1.0, 500),
        "z": rng.normal(0.0, 1.0, 500),
    })  # fmt: skip


# -- the cells a fit is made to ----------------------------------------------------------------


def test_a_cell_is_in_the_fit_by_its_centre_as_root_reads_a_range() -> None:
    """A rectangle is half-open at its top, exactly as the cut it writes is."""
    across, up = np.array([0.5, 1.5, 2.5]), np.array([0.5, 1.5, 2.5])
    box = ((0.0, 2.0), (0.0, 3.0))
    found = _surfaces.fitted_cells(across, up, box)
    assert found.tolist() == [[True, True, True], [True, True, True], [False, False, False]]


def test_only_the_cells_inside_a_marked_shape_are_fitted(peak: str) -> None:
    """The two-axis counterpart of fitting inside one-axis regions."""
    workbench = _bench(peak)
    marked = workbench.add_shape("rectangle", (4.5, 5.5), (2.5, 3.5))
    assert marked is not None
    cells, box = _cells(workbench)
    across = _surfaces._centres(cells.x_edges)
    up = _surfaces._centres(cells.y_edges)
    found = _surfaces.fitted_cells(across, up, box, workbench.shapes)
    assert found.any() and not found.all()
    assert int(found.sum()) == sum(
        1 for x in across for y in up if 4.5 <= x < 5.5 and 2.5 <= y < 3.5
    )


def test_the_box_a_fit_is_made_over_is_the_picture_s_own_and_not_the_occupied_run(
    peak: str,
) -> None:
    """Every cell shown is fitted, as the note says - a padded axis is the picture's own."""
    workbench = _bench(peak)
    cells, box = _cells(workbench)
    assert box == ((float(cells.x_edges[0]), float(cells.x_edges[-1])),
                   (float(cells.y_edges[0]), float(cells.y_edges[-1])))  # fmt: skip
    painted = np.zeros((BINS, BINS), dtype=bool)
    painted[:, :2] = True  # two columns of padding, as an automatic axis leaves them
    padded = Cells(x_edges=cells.x_edges, y_edges=cells.y_edges, values=painted * 3.0)
    assert _surfaces.fitted_cells(_surfaces._centres(padded.x_edges),
                                  _surfaces._centres(padded.y_edges), box).all()  # fmt: skip


# -- the fit -----------------------------------------------------------------------------------


def test_a_two_variable_peak_is_found_where_it_was_generated(peak: str) -> None:
    """The whole fit, against numbers known before it was made."""
    found = _fitted(_bench(peak))
    assert found.ok and found.name == "2-D Gaussian on a plane"
    assert found.value("Mean x (p1)") == pytest.approx(MEAN_X, abs=0.05)
    assert found.value("Mean y (p3)") == pytest.approx(MEAN_Y, abs=0.08)
    assert found.value("Sigma x (p2)") == pytest.approx(SIGMA_X, rel=0.15)
    assert found.value("Sigma y (p4)") == pytest.approx(SIGMA_Y, rel=0.15)
    assert found.entries == pytest.approx(ENTRIES, rel=0.05)
    assert found.ndf > 0 and found.chi2 / found.ndf < 2.0
    assert 0.0 < found.prob <= 1.0


def test_every_parameter_of_a_sum_is_named_twice_its_own_name_and_root_s(peak: str) -> None:
    """The card says which of ROOT's numbered parameters is the Gaussian's mean."""
    found = _fitted(_bench(peak))
    assert [one.name for one in found.parameters] == [
        "Constant (p0)", "Mean x (p1)", "Sigma x (p2)", "Mean y (p3)", "Sigma y (p4)",
        "p5", "p6", "p7",
    ]  # fmt: skip


def test_a_peak_fitted_alone_is_named_as_the_note_names_it(peak: str) -> None:
    found = _fitted(_bench(peak), "xygaus")
    assert [one.name for one in found.parameters][:3] == ["Constant", "Mean x", "Sigma x"]


def test_the_seed_a_two_variable_fit_was_given_is_part_of_its_answer(peak: str) -> None:
    """A fit's answer depends on its start, so the start and the bounds are recorded with it."""
    found = _fitted(_bench(peak))
    assert found.started is not None and len(found.started) == 8
    assert found.started[1] == pytest.approx(MEAN_X, abs=0.1)
    assert found.started[3] == pytest.approx(MEAN_Y, abs=0.1)
    assert found.limits is not None and found.limits[1] == (found.box[0], found.box[1])
    assert found.limits[5:] == (None, None, None)
    assert found.box[0] <= MEAN_X <= found.box[1] and found.box[2] <= MEAN_Y <= found.box[3]


def test_the_seed_is_read_from_the_cells_and_not_from_the_engines_own_start(peak: str) -> None:
    """``Init2DGaus`` multiplies the height along x by the height along y and finds nothing.

    The workbench's own seed is the tallest cell and the excess's widths, which is the start a
    two-variable fit can be trusted from - so the fit answers with the peak that was put there,
    where ROOT's own start answers with a constant of nought and no covariance at all.
    """
    workbench = _bench(peak)
    cells, box = _cells(workbench)
    model = _surfaces.formula("xygaus")
    seeds, limits = _surfaces._started(_surfaces.shape_in(model), model,
                                      np.asarray(cells.values, dtype=float),
                                      _surfaces.fitted_cells(_surfaces._centres(cells.x_edges),
                                                             _surfaces._centres(cells.y_edges),
                                                             box),
                                      box, (0.25, 0.2), _grids(cells))  # fmt: skip
    assert seeds is not None and limits is not None
    constant, mean_x, sigma_x, mean_y, sigma_y, *plane = seeds
    assert len(plane) == 3
    assert mean_x == pytest.approx(MEAN_X, abs=0.1) and mean_y == pytest.approx(MEAN_Y, abs=0.1)
    assert sigma_x == pytest.approx(SIGMA_X, rel=0.2) and sigma_y == pytest.approx(SIGMA_Y, rel=0.2)
    assert constant > 0 and abs(plane[0]) < constant
    assert (limits[0][0], limits[2][0]) == (0.0, 0.125)


def _grids(cells: Cells) -> tuple[np.ndarray[Any, Any], np.ndarray[Any, Any]]:
    """The cell centres as a pair of grids, which is what a seed is read from."""
    return tuple(np.meshgrid(_surfaces._centres(cells.x_edges), _surfaces._centres(cells.y_edges),
                             indexing="ij"))  # type: ignore[return-value]


def test_the_plane_a_peak_stands_on_is_seeded_where_the_peak_is_not(peak: str) -> None:
    """A plane fitted to every cell is fitted mostly to the peak, and the peak starts on itself."""
    values = np.zeros((6, 6))
    values[:] = 2.0
    values[2:4, 2:4] = 90.0
    cells = Cells(x_edges=np.arange(7.0), y_edges=np.arange(7.0), values=values)
    grid_x, grid_y = _grids(cells)
    usable = np.ones(values.shape, dtype=bool)
    plane = _surfaces._plane(values, usable, (grid_x, grid_y), [90.0, 2.5, 0.5, 2.5, 0.5])
    assert plane[0] == pytest.approx(2.0, abs=1e-9)


def test_a_plane_too_small_to_be_fitted_by_the_outer_cells_falls_back_to_all_of_them() -> None:
    """A box the peak fills has no cell outside three sigma, and the plane is read off them all."""
    values = np.array([[5.0, 1.0], [3.0, 2.0]])
    grid_x, grid_y = np.meshgrid(np.array([0.0, 1.0]), np.array([0.0, 1.0]), indexing="ij")
    usable = np.array([[True, False], [True, True]])
    plane = _surfaces._plane(values, usable, (grid_x, grid_y), [9.0, 0.5, 100.0, 0.5, 100.0])
    fitted = [plane[0] + plane[1] * x + plane[2] * y for x, y in ((0, 0), (1, 0), (1, 1))]
    assert fitted == pytest.approx([5.0, 3.0, 2.0])

    fill = _surfaces._plane(values, usable, (grid_x, grid_y), [9.0, 0.5, 0.2, 0.5, 0.2])
    assert fill == pytest.approx(plane)


def test_a_tilted_peak_answers_with_the_correlation_it_found(peak: str) -> None:
    """``bigaus`` is a Gaussian whose axes need not be the picture's, and it says how far off."""
    found = _fitted(_bench(peak, "yt:x"), "bigaus(0)+[6]+[7]*x+[8]*y")
    assert found.ok and found.gaussian
    correlation = _surfaces.correlation(found)
    assert correlation == pytest.approx(RHO, abs=0.15)
    assert dict(_surfaces.card(found))["Rho (p5)"]
    assert "correlation" in _surfaces.summary(found)


def test_a_peak_with_no_correlation_like_the_others_reads_one_off_its_covariance(peak: str) -> None:
    """A Gaussian's two widths are correlated with one another a little, and that is a number."""
    found = _fitted(_bench(peak))
    assert found.gaussian is not False
    assert _surfaces.correlation(found) not in (None, math.nan)


def test_a_tile_answers_for_a_parameter_only_by_the_name_it_was_given(peak: str) -> None:
    """A card reads a parameter by its name and nobody else's: a name it has not got is ``nan``."""
    found = _fitted(_bench(peak))
    assert found.error("Sigma x (p2)") == pytest.approx(0.003, abs=0.002)
    assert found.error("Sigma x (p2)") < found.value("Sigma x (p2)")
    assert math.isnan(found.value("Mean z (p9)")) and math.isnan(found.error("Mean z (p9)"))
    assert found.curve is None


def test_the_cheapest_tile_is_the_one_with_the_fewest_parameters_to_find() -> None:
    """A plane costs three, a paraboloid six, a peak a plane under it eight and a tilt nine."""
    assert _surfaces.size("Plane", _surfaces.PLANE) == 3
    assert _surfaces.size("xygaus", "xygaus") == 5
    assert _surfaces.size("xygaus", "xygaus(0)+[5]+[6]*x+[7]*y") == 8
    assert _surfaces.size("nonesuch", "[0]") == 0


def test_a_fit_with_no_covariance_at_all_has_no_correlation_to_give() -> None:
    """A peak fitted to nothing has no widths to be correlated, and says so rather than nought."""
    bare = _surfaces.Tile(name="x", formula="xygaus", ok=True, peak=True, gaussian=True)
    assert math.isnan(_surfaces.correlation(bare))
    two = np.zeros((3, 3))
    short = _surfaces.Tile(name="x", formula="xygaus", ok=True, peak=True,
                           covariance=two)  # fmt: skip
    assert math.isnan(_surfaces.correlation(short))
    still = np.eye(5)
    flat = _surfaces.Tile(name="x", formula="xygaus", ok=True, peak=True,
                          covariance=still)  # fmt: skip
    assert _surfaces.correlation(flat) == 0.0


def test_the_figures_of_a_two_variable_fit_are_read_off_it_by_name(peak: str) -> None:
    found = _fitted(_bench(peak))
    found_summary = _surfaces.summary(found)
    assert set(found_summary) >= {"chi2", "ndf", "chi2/ndf", "prob", _format.ENTRIES, "correlation"}
    assert found_summary[_format.ENTRIES] == found.entries
    assert found_summary["chi2/ndf"] == pytest.approx(found.chi2 / found.ndf)


# -- what is drawn -----------------------------------------------------------------------------


def test_the_contours_of_a_gaussian_are_the_heights_one_two_and_three_sigma_hold(peak: str) -> None:
    """39%, 86% and 99% of a two-variable Gaussian's entries lie inside those three ellipses."""
    found = _fitted(_bench(peak))
    surface = found.surface
    assert surface is not None and surface.preview
    over = surface.z - float(np.min(surface.z))
    fractions = [float(over[over >= level].sum()) / float(over.sum()) for level in surface.levels]
    assert 0.35 < fractions[0] < 0.45, fractions
    assert 0.8 < fractions[1] < 0.9, fractions
    assert fractions[2] > 0.95, fractions


def test_a_function_that_is_no_gaussian_peak_is_cut_at_five_even_heights(peak: str) -> None:
    """A paraboloid's bowl and a two-variable exponential have no sigmas to speak of."""
    for model in ("[0]+[1]*x+[2]*y+[3]*x*x+[4]*x*y+[5]*y*y", "xyexpo"):
        found = _fitted(_bench(peak), model)
        assert found.ok, found.reason
        assert found.surface is not None and len(found.surface.levels) == _surfaces.EVEN_LEVELS


def test_a_landau_cannot_describe_a_gaussian_and_the_chi_square_says_so(peak: str) -> None:
    """ROOT's two-variable Landau converges on a Gaussian and describes it badly.

    It was refused here once, for ending on the bound a height was held inside. The bound is a
    statement about entries now and the Landau is free to answer, so the tile keeps with a
    ``chi2/ndf`` of four figures and a probability of nought - which is what a reader needs to see
    that the shape is the wrong one, and is a kept fit showing its figures and not a silence.
    """
    found = _fitted(_bench(peak), "xylandau(0)+[5]+[6]*x+[7]*y")
    assert found.ok and found.poor and found.prob < 1e-6


def test_a_surface_that_is_flat_everywhere_is_cut_at_its_own_height() -> None:
    flat = np.full((3, 3), 2.0)
    assert _surfaces._even(flat) == (2.0,)


def test_a_kept_fit_leaves_a_map_of_pulls_cell_by_cell(peak: str) -> None:
    """``(cell - surface) / error``, which is where a fit wrong in shape is seen first."""
    found = _fitted(_bench(peak))
    pulls = found.pulls
    assert pulls is not None
    assert pulls.values.shape == (BINS, BINS)
    assert abs(float(np.nanmean(pulls.values))) < 0.5
    assert float(np.nanstd(pulls.values)) == pytest.approx(1.0, rel=0.4)


def test_the_cells_a_fit_was_not_made_to_show_no_pull(peak: str) -> None:
    """A cell outside the box is left out rather than given a pull of nothing."""
    workbench = _bench(peak)
    cells, box = _cells(workbench)
    marked = workbench.add_shape("rectangle", (4.5, 5.5), (2.5, 3.5))
    assert marked is not None
    found = _surfaces.attempt(workbench.expression, cells, box, workbench.shapes, "xygaus")
    assert found.pulls is not None
    assert np.isnan(found.pulls.values).any()


def test_the_entries_under_a_peak_are_the_area_under_the_peak_and_not_under_its_plane(
    peak: str,
) -> None:
    """A yield is a count of what the peak is made of, and its error comes from the covariance."""
    found = _fitted(_bench(peak))
    assert found.entries == pytest.approx(ENTRIES, rel=0.05)
    assert 0.0 < found.entries_error < 0.05 * found.entries
    card = dict(_surfaces.card(found))
    assert card[_format.ENTRIES].startswith(_format.number(round(found.entries)))


def test_a_fit_that_leaves_the_peak_out_has_no_entries_to_report() -> None:
    """A function of the whole picture is no peak, and its card says so by leaving the row out."""
    plane = _surfaces.Tile(name="Plane", formula=_surfaces.PLANE, ok=True)
    assert _format.ENTRIES not in _surfaces.summary(plane)
    assert _format.ENTRIES not in dict(_surfaces.card(plane))
    assert math.isnan(_surfaces.correlation(plane))


def test_a_peak_whose_integral_could_not_be_read_reports_no_error() -> None:
    """A covariance of nothing is an error of nought rather than a refusal to answer."""
    assert _surfaces._propagated(np.array([1.0, 2.0]), np.zeros((0, 0))) == 0.0


# -- a fit that cannot be trusted shows no numbers ----------------------------------------------


class _Found:
    """The engine's answer, as the judge reads it: a status, parameters and errors."""

    def __init__(self, values: Any, errors: Any = None, valid: bool = True,
                 status: int = 0) -> None:  # fmt: skip
        self.parameters = np.asarray(values, dtype=float)
        self.errors = np.asarray(values if errors is None else errors, dtype=float)
        self.valid, self.status = valid, status


def _judged(found: _Found, limits: Any = None) -> str:
    """Why the judge will not show ``found``, or nothing at all when it will."""
    shape = _surfaces.shape_of("xygaus")
    return _surfaces._doubted(found, BOX, (0.25, 0.2), shape, limits)


def test_a_fit_that_did_not_settle_is_refused_in_the_engine_s_own_words() -> None:
    quiet = _Found([60.0, 5.0, 0.5, 3.0, 0.75], valid=False)
    assert _judged(quiet) == _fits.NO_SETTLE
    assert _judged(_Found([60.0, 5.0, 0.5, 3.0, 0.75], status=4)) == _fits.NO_SETTLE


def test_a_peak_that_came_out_with_no_height_or_no_width_is_refused() -> None:
    for values in ([0.0, 5.0, 0.5, 3.0, 0.75], [60.0, 5.0, 0.0, 3.0, 0.75],
                   [60.0, 5.0, 0.5, 3.0, 0.0]):  # fmt: skip
        assert _judged(_Found(values)) == _fits.NO_PEAK


def test_a_peak_narrower_than_a_cell_is_refused_because_no_picture_can_resolve_it() -> None:
    assert _judged(_Found([60.0, 5.0, 0.01, 3.0, 0.75])) == _fits.NARROW


def test_a_peak_wider_than_the_box_is_refused() -> None:
    assert _judged(_Found([60.0, 5.0, 30.0, 3.0, 0.75])) == _surfaces.WIDER
    assert "wider than the box" in _surfaces.WIDER


def test_a_peak_whose_centre_is_outside_the_box_is_refused() -> None:
    assert _judged(_Found([60.0, 15.0, 0.5, 3.0, 0.75])) == _surfaces.OUTSIDE
    assert _judged(_Found([60.0, 5.0, 0.5, -3.0, 0.75])) == _surfaces.OUTSIDE
    assert "outside the box" in _surfaces.OUTSIDE


def test_a_number_that_ended_on_a_bound_is_refused_and_a_width_has_its_own_words() -> None:
    limits = [(0.0, 1000.0), (2.5, 7.5), (0.25, 5.0), (1.0, 5.0), (0.2, 4.0)]
    assert _judged(_Found([1000.0, 5.0, 0.5, 3.0, 0.75]), limits) == _fits.ON_A_LIMIT
    assert _judged(_Found([60.0, 7.5, 0.5, 3.0, 0.75]), limits) == _fits.ON_A_LIMIT
    assert _judged(_Found([60.0, 5.0, 0.25, 3.0, 0.75]), limits) == _fits.NARROW
    assert _judged(_Found([60.0, 5.0, 0.5, 3.0, 0.75]), None) == ""


def test_an_error_that_is_not_a_number_or_is_wider_than_the_box_is_refused() -> None:
    wrong = _Found([60.0, 5.0, 0.5, 3.0, 0.75], errors=[1.0, math.nan, 0.1, 0.1, 0.1])
    assert _judged(wrong) == _fits.BAD_ERROR
    wide = _Found([60.0, 5.0, 0.5, 3.0, 0.75], errors=[1.0, 40.0, 0.1, 0.1, 0.1])
    assert _judged(wide) == _fits.BAD_ERROR


def test_a_smooth_function_is_judged_by_its_errors_alone() -> None:
    """A plane's parameters are slopes and heights: none of them is a length to hold against
    the box, so only a covariane that is not one refuses it."""
    shape = _surfaces.shape_of("Plane")
    assert _surfaces._doubted(_Found([2.0, 0.1, -0.1], [0.3, 0.05, 0.05]), BOX, (0.25, 0.2),
                              shape, None) == ""  # fmt: skip
    assert _surfaces._doubted(_Found([2.0, 0.1, -0.1], [0.3, math.nan, 0.05]), BOX,
                              (0.25, 0.2), shape, None) == _fits.BAD_ERROR  # fmt: skip


def test_not_a_formula_of_tf2_s_is_refused_in_the_engine_s_sentence() -> None:
    """A formula the engine cannot read is answered with its own words and not with a crash."""
    refused = _surfaces._counted("nonsense(")
    assert isinstance(refused, str) and refused


def test_a_box_holding_no_cell_at_all_is_refused() -> None:
    empty = np.zeros((2, 2), dtype=bool)
    assert _surfaces._hopeless("xygaus", empty) == _fits.NOTHING


def test_a_model_with_more_parameters_than_there_are_cells_is_refused() -> None:
    few = np.zeros((2, 3), dtype=bool)
    few[0, :] = True
    assert _surfaces._hopeless("xygaus(0)+[5]+[6]*x+[7]*y", few) == _fits.TOO_FEW


def test_a_two_variable_fit_that_takes_too_long_is_not_shown(
    peak: str, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """A tile that holds the window for a second and a half is worth less than the picture."""
    ticks = iter([0.0, _surfaces.BUDGET + 1.0])
    monkeypatch.setattr(_fits, "CLOCK", lambda: next(ticks, 0.0))
    found = _fitted(_bench(peak))
    assert not found.ok and found.reason == _fits.TOO_SLOW
    assert "a second and a half" not in found.reason


def test_a_picture_no_two_variable_peak_describes_is_refused_in_a_sentence(spread: str) -> None:
    """A wedge has no bump in it, and a Gaussian asked to describe one is refused.

    The Gaussians only: ``xylandau`` is a falling distribution and a wedge of a uniform x against
    an exponential y is one, so ROOT's two-variable Landau describes this picture and is right
    to. What must never be shown is a Gaussian peak found where there is no peak.
    """
    tiles = [one for one in _bench(spread).explore() if one.gaussian or one.formula.count("gaus")]
    assert tiles
    for one in tiles:
        assert not one.ok
        assert one.reason in (
            _fits.ON_A_LIMIT, _fits.NO_SETTLE, _fits.NARROW, _surfaces.WIDER,
            _fits.NO_PEAK, _fits.BAD_ERROR,
        )  # fmt: skip
        assert one.parameters == () and one.surface is None
        assert one.chi2 == 0.0 and one.ndf == 0


def test_a_refused_tile_carries_no_numbers_anywhere(spread: str) -> None:
    refused = next(one for one in _bench(spread).explore() if not one.ok)
    assert refused.function is None and refused.pulls is None and refused.covariance is None


# -- the workbench's own tiles ------------------------------------------------------------------


def test_explore_offers_every_two_variable_function_cheapest_first(peak: str) -> None:
    """A plane arrives before a tilted Gaussian, whatever the machine is doing."""
    tried = _bench(peak).explore()
    assert len(tried) == len(_surfaces.OFFERED)
    assert [one.name for one in tried] == [
        "Plane", "2-D exponential",
        "2-D Gaussian", "2-D Landau", "Tilted Gaussian", "Paraboloid",
        "2-D Gaussian on a plane", "2-D Landau on a plane", "Tilted Gaussian on a plane",
    ]  # fmt: skip


def test_a_tile_that_fits_carries_a_chi_square_an_ndf_a_probability_and_contours(
    peak: str,
) -> None:  # fmt: skip
    """Every tile of a picture with a bump in it answers with numbers and a surface to draw."""
    fitted = [one for one in _bench(peak).explore() if one.ok]
    assert [one.name for one in fitted][:2] == ["Plane", "2-D exponential"]
    assert "2-D Gaussian on a plane" in {one.name for one in fitted}
    for one in fitted:
        assert one.ndf > 0 and one.prob >= 0.0
        assert one.surface is not None and len(one.surface.levels) >= 3
        assert one.parameters and one.count > 0


def test_a_peak_is_seeded_and_a_polynomial_is_left_to_root(peak: str) -> None:
    """``B`` keeps the parameters the function was given, so a peak is given a seed and bounds.

    A plane, a paraboloid and an exponential are linear in their parameters and ROOT solves them
    exactly from wherever they start, so they are handed nothing: a bound on a slope would be a
    number nobody could justify.
    """
    tried = list(_bench(peak).explore())
    for name, count in (("2-D Gaussian", 5), ("2-D Gaussian on a plane", 8),
                        ("Tilted Gaussian", 6), ("Tilted Gaussian on a plane", 9)):  # fmt: skip
        peak_tile = next(one for one in tried if one.name == name)
        assert peak_tile.ok, peak_tile.reason
        assert peak_tile.started is not None and len(peak_tile.started) == count
        assert peak_tile.limits is not None and peak_tile.limits[0] is not None
    for name in ("Plane", "Paraboloid", "2-D exponential"):
        assert next(one for one in tried if one.name == name).started is None


def test_a_one_axis_picture_s_own_tiles_are_unchanged(peak: str) -> None:
    """A distribution still offers the ten one-variable tiles and not the six of a plane."""
    workbench = _bench(peak)
    workbench.show("x", bins=100, low=0.0, high=10.0)
    tried = workbench.explore()
    assert len(tried) == len(functions.FUNCTIONS) + 1
    assert all(isinstance(one, _fits.Attempt) for one in tried)


def test_a_formula_a_reader_typed_is_one_more_tile_of_its_two_variable_kind(peak: str) -> None:
    tried = _bench(peak).explore(also="[0]*exp(-[1]*x-[2]*y)")
    assert len(tried) == len(_surfaces.OFFERED) + 1
    typed = tried[-1]
    assert typed.formula == "[0]*exp(-[1]*x-[2]*y)" and typed.name == typed.formula
    assert typed.ok and len(typed.parameters) == 3


def test_a_stand_the_menu_does_not_offer_leaves_one_tile_saying_so(peak: str) -> None:
    tried = _bench(peak).explore("a saddle")
    assert len(tried) == 1 and not tried[0].ok
    assert "choose one of the four the menu offers" in tried[0].reason


def test_the_explorer_s_stand_menu_reaches_the_plane(peak: str) -> None:
    """*Nothing* fits each peak alone; anything else stands it on the plane."""
    alone = [one.formula for one in _bench(peak).explore("nothing")]
    assert alone == ["[0]+[1]*x+[2]*y", "xyexpo", "xygaus", "xylandau", "bigaus",
                     "[0]+[1]*x+[2]*y+[3]*x*x+[4]*x*y+[5]*y*y"]  # fmt: skip
    offered = [one.formula for one in _bench(peak).explore()]
    assert "xygaus(0)+[5]+[6]*x+[7]*y" in offered and "xygaus" in offered


# -- keeping one -------------------------------------------------------------------------------


def test_a_kept_two_variable_fit_shows_contours_pulls_and_a_card(peak: str) -> None:
    """What a kept fit leaves: the surface, the pull map, the figures and every parameter - on
    the picture of the cells it describes, which is the pad a two-axis fit has."""
    workbench = _bench(peak)
    kept = workbench.fit("2-D Gaussian")
    assert kept.kind == "fit" and kept.title == "2-D Gaussian of y:x"
    assert kept.plot is None  # the picture is the pad, and a second one would be the same cells
    plot = workbench.plot_data
    assert plot.cells is not None and plot.surface is not None and not plot.surface.preview
    assert len(plot.surface.levels) == 3
    assert plot.pulls is not None and plot.pulls.value.shape == (BINS, BINS)
    assert kept.surface_fit is not None and kept.surface_fit.pulls is not None


def test_a_kept_two_variable_fit_s_card_lists_every_parameter_with_its_error(peak: str) -> None:
    """A reader comparing two studies needs the error beside every number, and the entries."""
    workbench = _bench(peak)
    kept = workbench.fit("2-D Gaussian")
    rows = dict(kept.rows)
    assert _first(rows["Mean x (p1)"]) == pytest.approx(MEAN_X, abs=0.05)
    assert _first(rows["Sigma y (p4)"]) == pytest.approx(SIGMA_Y, rel=0.15)
    assert float(rows["chi2/ndf"]) > 0.0 and float(rows["prob"]) > 0.0
    assert _first(rows[_format.ENTRIES]) == pytest.approx(ENTRIES, rel=0.05)
    assert [name for name, _ in workbench.plot_data.stats[-2:]] == ["chi2/ndf", "prob"]
    assert dict(workbench.plot_data.stats)["chi2/ndf"] == rows["chi2/ndf"]
    assert "correlation" in dict(kept.summary)


def _first(cell: str) -> float:
    """The number a card's cell reads first: ``5.0 ± 0.02`` is five."""
    return float(cell.split(" ±")[0].replace(",", ""))


def test_a_kept_two_variable_fit_is_a_step_the_macro_replays(peak: str) -> None:
    """The note's own lines: a ``TF2`` with the seed's parameters, fitted with ``B``."""
    workbench = _bench(peak)
    workbench.fit("2-D Gaussian")
    box = workbench.viewer.session.steps[0].fit_box
    ends = " and ".join(f"{_format.trimmed(one[0])} to {_format.trimmed(one[1])}"
                        for one in (box[:2], box[2:]))  # fmt: skip
    assert workbench.steps() == [
        f"fit xygaus(0)+[5]+[6]*x+[7]*y to y:x over {ends}"
    ]
    macro = macro_text(workbench.viewer.session, "peak")
    numbers = ", ".join(_format.number(one) for one in box)
    assert f'TF2 *f0 = new TF2("f0", "xygaus(0)+[5]+[6]*x+[7]*y", {numbers});' in macro
    assert "f0->SetParameter(1, " in macro and "f0->SetParLimits(2, " in macro
    assert 'h0_y_x->Fit(f0, "B R Q");' in macro
    assert 't->Draw("y:x>>h0_y_x(20,' in macro
    assert 'printf("peak %s p%d = %.10g +- %.10g\\n"' in macro
    assert 'printf("peak %s chi2/ndf = %.6g / %d\\n"' in macro


def test_a_kept_two_variable_fit_undoes_redoes_and_reopens(peak: str, tmp_path: Any) -> None:
    workbench = _bench(peak)
    workbench.fit("2-D Gaussian")
    saved = tmp_path / "session.json"
    assert workbench.save_session(saved) is not None
    workbench.undo()
    assert workbench.steps() == []
    workbench.redo()
    assert len(workbench.steps()) == 1
    reopened = Workbench()
    reopened.open_session(saved)
    assert reopened.steps() == workbench.steps()
    assert reopened.macro("peak") == workbench.macro("peak")


def test_a_kept_two_variable_fit_follows_the_data_when_a_cut_is_typed(peak: str) -> None:
    """The fit is a fit to what is shown, so a cut refits it and the numbers move with it."""
    workbench = _bench(peak)
    before = dict(workbench.fit("2-D Gaussian").summary)
    workbench.viewer.cut = "x > 4.0"
    workbench._refit()
    after = dict(workbench.study.summary)
    assert after["ndf"] < before["ndf"]
    assert after[_format.ENTRIES] < before[_format.ENTRIES]


def test_a_two_variable_fit_that_cannot_be_trusted_is_refused_in_a_sentence(spread: str) -> None:
    """A wedge is not a Gaussian, and keeping one answers with a sentence and no numbers."""
    workbench = _bench(spread)
    kept = workbench.fit("xygaus")
    assert kept.kind == "none" and kept.message.startswith("2-D Gaussian does not fit y:x here · ")
    assert workbench.steps() == []


def test_keeping_a_two_variable_fit_draws_its_contours_on_the_picture_afterwards(peak: str) -> None:
    """A redraw - a cut switched off, a zoom - still shows the fit that was kept."""
    workbench = _bench(peak)
    workbench.fit("2-D Gaussian")
    assert workbench.plot_data.surface is not None
    assert workbench.plot_data.surface.preview is False
    workbench.set_log_y(True)
    assert workbench.plot_data.surface is not None


def test_a_two_variable_fit_a_narrow_box_cannot_hold_is_said_in_words(peak: str) -> None:
    """A box two cells wide cannot resolve a peak, and the tile says which advice applies."""
    workbench = _bench(peak)
    cells, _ = _cells(workbench)
    narrow = ((5.0, 5.4), (1.0, 5.0))
    found = _surfaces.attempt(workbench.expression, cells, narrow, (), "xygaus")
    assert not found.ok and found.reason in (_fits.TOO_FEW, _fits.NARROW, _fits.ON_A_LIMIT)


def test_a_two_variable_fit_of_a_box_holding_nothing_says_so(peak: str) -> None:
    workbench = _bench(peak)
    cells, _ = _cells(workbench)
    outside = ((100.0, 200.0), (1.0, 5.0))
    found = _surfaces.attempt(workbench.expression, cells, outside, (), "xygaus")
    assert not found.ok and found.reason == _fits.NOTHING


def test_a_kept_fit_that_describes_its_cells_poorly_says_so(peak: str) -> None:
    """A ``chi2/ndf`` above three travels with the figures, in the region colour, as on one axis."""
    workbench = _bench(peak)
    kept = workbench.fit("Plane")
    assert float(dict(kept.rows)["chi2/ndf"]) > 3.0
    assert (_format.POOR, "") in workbench.plot_data.notes


def test_a_step_whose_box_was_not_recorded_still_names_its_function() -> None:
    """A session written before a box was kept replays over the whole picture, and says so."""
    step = SurfaceStep(expression="pt:m", cut="", xbins=4, xlow=0.0, xhigh=1.0, ybins=4,
                       ylow=0.0, yhigh=1.0, model="xygaus", option="B", fit_box=None,
                       parameters=(1.0,), errors=(0.1,), chi2=1.0, ndf=1)  # fmt: skip
    assert _format.step_line(step) == "fit xygaus to pt:m"
    session = Session(steps=[step])
    assert 'new TF2("f0", "xygaus", 0.0, 1.0, 0.0, 1.0)' in macro_text(session, "m")
    assert 'h0_pt_m->Fit(f0, "B R Q");' in macro_text(session, "m")


def test_a_two_variable_step_written_by_a_future_version_is_refused() -> None:
    with pytest.raises(UnsupportedFeatureError, match="surface, sideband"):
        Session.from_json(json.dumps(
            {"file": "", "tree": "", "cuts": [], "steps": [{"kind": "smooth"}]}
        ))  # fmt: skip


def test_a_picture_with_no_bins_at_all_is_fitted_to_nothing(peak: str, monkeypatch: Any) -> None:
    """Two expressions and a box holding one column of cells: the fit says what is missing."""
    workbench = _bench(peak)
    cells = Cells(x_edges=np.array([0.0, 1.0]), y_edges=np.array([0.0, 1.0]),
                  values=np.zeros((1, 1)))  # fmt: skip
    found = _surfaces.attempt(workbench.expression, cells, ((0.0, 1.0), (0.0, 1.0)), (),
                              "xygaus")  # fmt: skip
    assert not found.ok and found.reason == _fits.TOO_FEW


def test_a_peak_fitted_to_cells_that_are_all_empty_is_refused_in_a_sentence(peak: str) -> None:
    """An empty picture has no seed to read: ``peak_seed_2d`` says so and the tile repeats it."""
    workbench = _bench(peak)
    cells = Cells(x_edges=np.linspace(0.0, 10.0, 21), y_edges=np.linspace(0.0, 10.0, 21),
                  values=np.zeros((20, 20)))  # fmt: skip
    found = _surfaces.attempt(workbench.expression, cells, ((0.0, 10.0), (0.0, 10.0)), (),
                              "xygaus")  # fmt: skip
    assert not found.ok and "cannot be seeded" in found.reason


def test_the_engine_s_own_refusal_of_a_formula_is_carried_to_the_tile(peak: str) -> None:
    """A formula the engine cannot parse is refused in the engine's sentence, not a crash."""
    workbench = _bench(peak)
    cells, box = _cells(workbench)
    found = _surfaces.attempt(workbench.expression, cells, box, (), "[0]*nosuch(x)")
    assert not found.ok and found.reason and found.formula == "[0]*nosuch(x)"


def test_a_covariance_that_is_not_one_is_a_refusal_and_not_a_crash(
    peak: str, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """The engine's own HESSE can fail on a minimum that is barely one, and that is no answer."""
    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise np.linalg.LinAlgError("Eigenvalues did not converge")

    monkeypatch.setattr(Histogram, "fit", refuse)
    found = _fitted(_bench(peak))
    assert not found.ok and found.reason == _fits.NO_SETTLE


def test_a_fit_of_a_histogram_the_engine_will_not_take_is_a_refusal_and_not_an_error(
    peak: str, monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """A cell holding less than nothing is the engine's own refusal, and a tile repeats it."""

    def refuse(*_args: Any, **_kwargs: Any) -> Any:
        raise ValueError("these cells hold nothing a chi-square can be made of")

    monkeypatch.setattr(Histogram, "fit", refuse)
    found = _fitted(_bench(peak))
    assert not found.ok and found.reason == "these cells hold nothing a chi-square can be made of"


# -- the click on a picture ---------------------------------------------------------------------


#: How many widths a Gaussian's full width at half maximum is: ``2 sqrt(2 ln 2)``, which is what
#: turns a width into the distance between the two points a peak's height is halved at.
FULL_WIDTH = 2.0 * math.sqrt(2.0 * math.log(2.0))


def _peak_cells(sigma_x: float = 0.3, sigma_y: float = 0.4, across: float = 5.0,
                up: float = 3.5, side: int = 201, span: float = 10.0) -> Cells:  # fmt: skip
    """A grid of cells holding one two-variable Gaussian exactly, and no noise at all.

    Nothing was drawn to make it, so its height, its widths and where it falls to half are the
    numbers that were put into it. That is what makes a test of a *window* rather than of a fit:
    a window read off a picture of twenty thousand entries is right to a bin or two, and a test
    that expected it to a thousandth of a unit would be testing the noise.

    The peak is a sixteenth of the picture wide because a window's own arithmetic is read off the
    flank's foot as well as its half: a click may climb a quarter of the axis, so a peak whose
    foot is outside that share is one whose half height the reader of a window only estimates.
    """
    edges = np.linspace(0.0, span, side + 1)
    centres = (edges[:-1] + edges[1:]) / 2
    grid_x, grid_y = np.meshgrid(centres, centres, indexing="ij")
    heights = 100.0 * np.exp(-0.5 * (((grid_x - across) / sigma_x) ** 2
                                     + ((grid_y - up) / sigma_y) ** 2))  # fmt: skip
    return Cells(x_edges=edges, y_edges=edges, values=heights)


def test_a_click_on_a_flat_picture_offers_the_note_s_two_peak_tiles() -> None:
    """The note's own words, and the formula each of them fits where the click landed."""
    assert _surfaces.HERE == (("A 2-D Gaussian peak here", "xygaus"),
                              ("A tilted one here", "bigaus"))  # fmt: skip
    assert [_surfaces.clicked(model) for _, model in _surfaces.HERE] == [
        "xygaus(0)+[5]+[6]*x+[7]*y", "bigaus(0)+[6]+[7]*x+[8]*y",
    ]  # fmt: skip
    assert _surfaces.clicked("[0]*exp(-x-[1]*y)") == "[0]*exp(-x-[1]*y)"


def test_a_clicked_peak_s_window_is_its_full_width_at_half_maximum_either_side() -> None:
    """The note's 2.6 widths, read off the profiles through the cell the click climbed to."""
    cells = _peak_cells()
    box = _surfaces.click_window(cells, 4.8, 3.2)
    assert box[0] == pytest.approx((5.0 - 2.6 * FULL_WIDTH * 0.3,
                                    5.0 + 2.6 * FULL_WIDTH * 0.3), rel=0.02)  # fmt: skip
    assert box[1] == pytest.approx((3.5 - 2.6 * FULL_WIDTH * 0.4,
                                    3.5 + 2.6 * FULL_WIDTH * 0.4), rel=0.02)  # fmt: skip


def test_a_click_walks_up_the_peak_it_landed_on_and_not_to_the_tallest_cell() -> None:
    """The click was a fifth of a unit off the top, and what is read is the top it belongs to."""
    cells = _peak_cells()
    across, up = _surfaces._centres(cells.x_edges), _surfaces._centres(cells.y_edges)
    landed = _surfaces._landed(across, up, 4.8, 3.2)
    assert across[landed[0]] == pytest.approx(4.8, abs=0.05)
    assert up[landed[1]] == pytest.approx(3.2, abs=0.05)
    top_x, top_y = _surfaces._summit(np.asarray(cells.values), landed)
    assert (top_x, top_y) != landed
    assert across[top_x] == pytest.approx(5.0, abs=0.05)
    assert up[top_y] == pytest.approx(3.5, abs=0.05)


def test_a_cell_climbs_only_to_a_taller_neighbour_of_the_four() -> None:
    """A plateau has nowhere to climb, an edge has fewer neighbours, and a diagonal is no step."""
    rising = np.array([[1.0, 2.0, 0.5], [0.5, 0.5, 0.5], [0.5, 0.5, 0.5]])
    assert _surfaces._taller(rising, (0, 0)) == (0, 1)
    assert _surfaces._taller(rising, (0, 2)) == (0, 1)
    assert _surfaces._taller(rising, (0, 1)) is None
    assert _surfaces._taller(np.full((3, 3), 4.0), (1, 1)) is None


def test_a_click_where_no_cell_stands_out_is_refused_in_a_sentence() -> None:
    """A flat picture is no peak, and the window is refused where the one-axis one is."""
    flat = Cells(x_edges=np.linspace(0.0, 1.0, 21), y_edges=np.linspace(0.0, 1.0, 21),
                 values=np.full((20, 20), 5.0))  # fmt: skip
    with pytest.raises(ValueError, match="no peak stands there"):
        _surfaces.click_window(flat, 0.5, 0.5)


def test_a_click_on_a_picture_with_no_peak_under_it_keeps_nothing_and_says_why(spread: str) -> None:
    workbench = _bench(spread)
    kept = workbench.fit_at(2.0, "bigaus", y=0.5)
    assert kept.kind == "none" and kept.message == _fits.NO_PEAK_HERE
    assert workbench.steps() == []


def test_a_clicked_two_variable_peak_is_fitted_in_the_window_and_recorded(peak: str) -> None:
    """The window's own box and binning are the step, so the replay is of the fit on the screen."""
    workbench = _bench(peak)
    kept = workbench.fit_at(MEAN_X + 0.1, "2-D Gaussian", y=MEAN_Y - 0.1)
    assert kept.kind == "fit" and kept.title == "2-D Gaussian of y:x"
    assert _first(dict(kept.rows)["Mean x (p1)"]) == pytest.approx(MEAN_X, abs=0.05)
    step = workbench.viewer.session.steps[-1]
    assert isinstance(step, SurfaceStep) and step.option == "B"
    assert step.xbins == step.ybins == CLICK_BINS
    assert step.xlow < MEAN_X < step.xhigh and step.ylow < MEAN_Y < step.yhigh
    assert step.fit_box == (step.xlow, step.xhigh, step.ylow, step.yhigh)


def test_a_clicked_fit_s_macro_books_the_window_s_cells_and_its_seed(peak: str) -> None:
    """The macro's ``TF2`` spans the window and is fitted with ``B``, as the workbench's is."""
    workbench = _bench(peak)
    workbench.fit_at(MEAN_X, "2-D Gaussian", y=MEAN_Y)
    step = workbench.viewer.session.steps[-1]
    macro = macro_text(workbench.viewer.session, "y")
    ends = ", ".join(repr(float(one)) for one in step.fit_box)  # every digit, as ROOT reads it
    assert f'TF2 *f0 = new TF2("f0", "xygaus(0)+[5]+[6]*x+[7]*y", {ends});' in macro
    assert f't->Draw("y:x>>h0_y_x({CLICK_BINS},' in macro
    assert "f0->SetParameter(1, " in macro and "f0->SetParLimits(2, " in macro
    assert 'h0_y_x->Fit(f0, "B R Q");' in macro


def test_a_clicked_fit_follows_the_data_inside_its_own_window(peak: str) -> None:
    """A cut refits the kept fit where it was clicked, and not over the whole picture."""
    workbench = _bench(peak)
    workbench.fit_at(MEAN_X, "xygaus", y=MEAN_Y)
    box = workbench.viewer.session.steps[-1].fit_box
    workbench.viewer.cut = "x > 4.0"
    workbench._refit()
    kept = workbench.study
    assert kept.kind == "fit" and kept.surface_fit is not None
    assert kept.surface_fit.box == box
    assert dict(kept.summary)[_format.ENTRIES] < ENTRIES


def test_a_click_that_brought_one_coordinate_says_what_is_missing(peak: str) -> None:
    """A click in a heat map knows both axes, and one number is half a window."""
    workbench = _bench(peak)
    refused = workbench.fit_at(MEAN_X, "xygaus")
    assert refused.kind == "none" and refused.message == NO_SECOND_AXIS
    assert NO_SECOND_AXIS.endswith("*Fit*") and workbench.steps() == []


# -- what a kept fit projects into the margins -------------------------------------------------


def test_a_kept_two_variable_fit_projects_itself_into_the_margins(peak: str) -> None:
    """The data's projections above and to the right, and the fit's own over them in red."""
    workbench = _bench(peak)
    workbench.fit("2-D Gaussian")
    plot = workbench.plot_data
    assert plot.cells is not None and plot.margins is not None
    above, beside = plot.margins
    assert len(above) == len(beside) == 1  # no region marked: the data's strip alone
    assert above[0].values == pytest.approx(plot.cells.values.sum(axis=1))
    assert beside[0].values == pytest.approx(plot.cells.values.sum(axis=0))
    x_fit, y_fit = plot.margin_fits
    assert x_fit.y.sum() == pytest.approx(y_fit.y.sum())  # one surface, projected both ways
    assert x_fit.x[int(np.argmax(x_fit.y))] == pytest.approx(MEAN_X, abs=0.3)
    assert y_fit.x[int(np.argmax(y_fit.y))] == pytest.approx(MEAN_Y, abs=0.4)
    assert x_fit.y.sum() > 0.5 * float(np.sum(plot.cells.values))


def test_a_marked_shape_projects_both_parts_and_the_fit_over_both(peak: str) -> None:
    """The strips are the regions' as they were, and the fit is drawn over all of them."""
    workbench = _bench(peak)
    assert workbench.add_shape("rectangle", (4.5, 5.5), (2.5, 3.5)) is not None
    workbench.fit("2-D Gaussian")
    plot = workbench.plot_data
    assert plot.margins is not None
    assert [one.style for one in plot.margins[0]] == ["data", "regions"]
    assert [one.style for one in plot.margins[1]] == ["data", "regions"]
    assert len(plot.margin_fits) == 2


def test_a_picture_with_no_kept_fit_has_no_projections_of_one(peak: str) -> None:
    workbench = _bench(peak)
    assert workbench.plot_data.margin_fits == ()
    assert workbench.plot_data.margins is None


def test_a_strip_of_a_heat_map_carries_no_poisson_error_below_nought() -> None:
    """A cell holding less than nothing has no square root, so its error comes from nought."""
    cells = Cells(x_edges=np.array([0.0, 1.0]), y_edges=np.array([0.0, 1.0]),
                  values=np.array([[-4.0]]))  # fmt: skip
    strip, beside = _surfaces.projected(cells, ("m", "pt"))
    assert strip[0].values.tolist() == [-4.0] and strip[0].errors.tolist() == [0.0]
    assert strip[0].label == "m shown" and beside[0].label == "pt shown"


def test_a_climb_stops_at_the_share_of_the_axis_a_click_may_walk() -> None:
    """A slope that rises all the way across is climbed a quarter of the axis, as on one axis."""
    rising = np.arange(201.0)[:, None] * np.ones((1, 3))
    assert _surfaces._summit(rising, (0, 1)) == (int(_fits.REACH * 201), 1)


def test_a_clicked_fit_undoes_redoes_saves_and_reopens(peak: str, tmp_path: Any) -> None:
    """A click is a recorded step like any other: the window and the seed travel with it."""
    workbench = _bench(peak)
    workbench.fit_at(MEAN_X, "bigaus", y=MEAN_Y)
    saved = tmp_path / "clicked.json"
    assert workbench.save_session(saved) is not None
    workbench.undo()
    assert workbench.steps() == []
    workbench.redo()
    assert len(workbench.steps()) == 1
    reopened = Workbench()
    reopened.open_session(saved)
    assert reopened.steps() == workbench.steps()
    assert reopened.macro("peak") == workbench.macro("peak")
    assert 'new TF2("f0", "bigaus(0)+[6]+[7]*x+[8]*y"' in reopened.macro("peak")
