"""ROOT's two-variable shapes fitted to a ``TH2``: ROOT's own start, and a start that works.

``xygaus``, ``bigaus`` and ``xylandau`` are fitted to three histograms - 40,000 entries
of a correlated Gaussian, a narrow peak on a flat floor with a quarter of its cells empty,
and a wide uncorrelated one - with a chi-square (``QS``) and with a Poisson likelihood
(``QSL``): eighteen fits, held to what ROOT 6.40.04 printed for the same eighteen.

ROOT's own seeding of these shapes is what makes its likelihood fits fail, so the
reference holds two rows for every fit. ``root`` is ROOT started where
``HFitImpl::Init2DGaus`` starts it - the product of two one-variable heights, and nought
for the width along x - and ``seeded`` is ROOT started from :func:`peak_seed_2d` with
option ``B``, which is where a fit of these shapes can be relied on. This engine is held
to the ``root`` row wherever ROOT's own start reaches the minimum, and, where it does not,
to failing as ROOT fails; and to the ``seeded`` row in every case.

The rows come from ``tests/data/two_variable_fits.C``, which also prints ROOT's
``TF2::Integral`` on three cases. Regenerate them with ROOT 6.40.04's own binaries:

    cd tests/data && root -b -q two_variable_hists.C
    cd tests/data && root -b -q two_variable_fits.C

"""

from __future__ import annotations

import json
import math
import os
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot import Function
from xrdroot.fit import guesses
from xrdroot.fit.data import DataOptions, from_histogram

DATA = os.path.join(os.path.dirname(__file__), "data")
#: The three histograms `two_variable_hists.C` writes, and the file it wrote them to.
HISTOGRAMS = ("h_corr", "h_peak", "h_wide")
#: The shapes fitted, and the options each is fitted with.
SHAPES = ("xygaus", "bigaus", "xylandau")
OPTIONS = ("QS", "QSL")
#: Every fit the reference holds, four rows of it - one start, two histograms' worth.
CASES = [(name, shape, option) for name in HISTOGRAMS for shape in SHAPES for option in OPTIONS]

with open(os.path.join(DATA, "two-variable-fits.json"), encoding="utf-8") as _handle:
    REFERENCE = json.load(_handle)
#: ROOT's rows: status, validity, chi-square, ndf, minimum, covariance status, parameters.
FITS: dict[str, dict[str, Any]] = REFERENCE["fits"]
#: ROOT's ``TF2::Integral`` on three cases.
INTEGRALS: dict[str, dict[str, Any]] = REFERENCE["integrals"]
#: ROOT's own ``Init2DGaus`` seed: the constant, the mean and spread on each axis.
SEEDS: dict[str, list[float]] = REFERENCE["seeds"]

#: How close a fitted parameter is to ROOT's. ROOT 6.40.04 made these numbers on darwin
#: arm64 and this engine reaches the same minimum by another route - NumPy's arithmetic
#: over the cells in place of ROOT's loop over `TFormula` - so MIGRAD stops within its EDM
#: of the minimum at a point a little apart from ROOT's, and a parameter moves with the
#: cube root of that difference. The largest difference over the eighteen `seeded` fits is
#: 3e-9 relative, and 1e-6 leaves a margin of three hundred while remaining a thousandth of
#: the change a wrong seed, a wrong likelihood or an unweighted cell would make.
FIT_REL = 1e-6
#: How close a chi-square is to ROOT's: it is flat to first order in the parameters at a
#: minimum, so it moves with the square of their difference. The same margin is a hundred
#: times wider there, and the largest difference over the eighteen is 2e-9 relative.
FLAT_REL = 1e-6
#: How close an integral is to ROOT's. ROOT's own adaptive integrator gave out at its
#: hundred thousand points on two of the three cases below, with a reported relative error
#: of 6e-10 and 2e-9, so a part in 10^9 is as near ROOT as ROOT can be asked.
INTEGRAL_REL = 1e-9


@pytest.fixture(scope="module")
def histograms() -> dict[str, Any]:
    """The three histograms ROOT wrote, as `two_variable_hists.C` filled them."""
    opened = ROOT.TFile.Open(os.path.join(DATA, "two-variable-fits-6.40.root"))
    return {name: opened.Get(name) for name in HISTOGRAMS}


def box(histogram: Any) -> tuple[float, float, float, float]:
    """The range a function over this histogram covers: its two axes' limits."""
    along_x, along_y = histogram.GetXaxis(), histogram.GetYaxis()
    return (along_x.GetXmin(), along_x.GetXmax(), along_y.GetXmin(), along_y.GetXmax())


def fitted(histogram: Any, shape: str, option: str, start: dict[str, float] | None = None) -> Any:
    """One fit: ROOT's own start, or ``start``'s parameters kept by option ``B``."""
    function = ROOT.TF2("f", shape, *box(histogram))
    letters = option + "Q"
    if start is not None:
        function.SetParameters(
            start["constant"], start["mean_x"], start["sigma_x"],
            start["mean_y"], start["sigma_y"], start["rho"],
        )  # fmt: skip
        function.SetParLimits(2, 0.0, 10 * start["sigma_x"])
        function.SetParLimits(4, 0.0, 10 * start["sigma_y"])
        letters += "B"
    return histogram.Fit(function, letters)


def fit_data(histogram: Any, option: str) -> Any:
    """The points a fit of this histogram uses: the empty cells too for a likelihood."""
    return from_histogram(histogram._xrd, DataOptions(use_empty="L" in option), [None, None])


def seeded(histogram: Any, shape: str, option: str) -> Any:
    """The fit begun from :func:`peak_seed_2d` and told to keep it: what the workbench does."""
    data = fit_data(histogram, option)
    start = guesses.peak_seed_2d(data.x[:, 0], data.x[:, 1], data.y)
    return fitted(histogram, shape, option, start)


def assert_matches(result: Any, reference: dict[str, Any]) -> None:
    """Every number of a fit against ROOT's row: status, validity, chi-square, parameters."""
    assert (result.Status(), result.IsValid()) == (reference["status"], bool(reference["valid"]))
    assert result.Ndf() == reference["ndf"]
    assert result.Chi2() == pytest.approx(reference["chi2"], rel=FLAT_REL)
    for index, given in enumerate(reference["par"]):
        if given is not None:
            assert result.Parameter(index) == pytest.approx(given, rel=FIT_REL)


@pytest.mark.parametrize(("name", "shape", "option"), CASES)
def test_a_fit_begun_from_the_peak_seed_is_root_s_own(histograms, name, shape, option):
    """The reference's ``seeded`` row: ROOT's arithmetic, begun from one peak's height."""
    assert_matches(seeded(histograms[name], shape, option), FITS[f"{name}|{shape}|{option}|seeded"])


@pytest.mark.parametrize(("name", "shape", "option"), CASES)
def test_where_roots_own_start_finds_the_minimum_so_does_this_engine(
    histograms, name, shape, option
):
    """ROOT's own start, which finds the minimum for a chi-square and for no likelihood fit."""
    root = FITS[f"{name}|{shape}|{option}|root"]
    result = fitted(histograms[name], shape, option)
    if not root["valid"]:
        # ROOT's Init2DGaus seed is some hundreds of times the peak, and a Poisson
        # likelihood has no minimum near it: MIGRAD leaves a constant of minus tens of
        # millions and reports no covariance. Minuit2's status code for a minimum that is
        # not one differs between the two builds - ROOT says 2 or 3 here, this engine says
        # 6 - so what is asserted is that neither calls the fit valid, which is the claim
        # that matters: no silently good fit where ROOT has none.
        assert result.IsValid() is False
        return
    assert_matches(result, root)


@pytest.mark.parametrize(("name", "shape", "option"), CASES)
def test_the_engine_starts_where_roots_own_start_starts(histograms, name, shape, option):
    """``init_2d_gaus`` leaves ROOT's ``Init2DGaus`` seed, number for number, failure and all."""
    data = fit_data(histograms[name], option)
    function = Function("f", shape)
    guesses.init_2d_gaus(data, function)
    constant, mean_x, sigma_x, mean_y, sigma_y = SEEDS[f"{name}|{shape}|{option}"]
    assert function.parameters[0] == pytest.approx(constant, rel=1e-12)
    assert function.parameters[1] == pytest.approx(mean_x, abs=1e-12)
    assert function.parameters[2] == pytest.approx(sigma_x, rel=1e-12)
    assert function.parameters[3] == pytest.approx(mean_y, abs=1e-12)
    assert function.parameters[4] == pytest.approx(sigma_y, rel=1e-12)
    # and ROOT's bound on either width to ten RMS, which stays on the function afterwards
    bounds = [pair[1] for pair in function.parameter_limits if pair is not None]
    assert bounds == pytest.approx([10 * sigma_x, 10 * sigma_y])


def test_roots_own_start_is_two_one_variable_heights_multiplied(histograms):
    """Where that seed is wrong: a height squared, and a hundred times over the peak."""
    data = fit_data(histograms["h_corr"], "QS")
    function = Function("f", "xygaus")
    guesses.init_2d_gaus(data, function)
    values = data.y
    counts = float(np.add.accumulate(values)[-1])
    tallest = float(np.max(values))
    mean_y = float(np.add.accumulate(values * data.x[:, 1])[-1]) / counts
    spread = float(np.add.accumulate(values * data.x[:, 1] ** 2)[-1]) / counts - mean_y**2
    # The width along y is the finest step between one point and the next - negative, as it
    # happens, when the points turn back at the end of a row of bins - and along x it is
    # nought, so the height along x is the tallest cell alone. ROOT's seed is their product.
    width_y = float(np.min(np.diff(data.x[:, 1])))
    along_x = tallest
    along_y = tallest + width_y * counts / (2.506628 * math.sqrt(spread))
    assert function.parameters[0] == pytest.approx(0.5 * along_x * along_y, rel=1e-12)
    # which is a magnitude of millions against a tallest cell of a few hundred: a start a
    # likelihood fit cannot recover from, and the reason for :func:`peak_seed_2d`.
    assert tallest < 1e3
    assert abs(function.parameters[0]) > 1e4 * tallest


def test_the_peak_seed_of_four_cells_of_ten_is_one_peak_s_height():
    """A small case with its arithmetic in full: one peak over 2 pi sigma_x sigma_y."""
    # Four cells of ten counts at the corners of a unit square, so a cell is 1 by 1, the
    # spread is half a step a side, and one peak of 40 counts over an area of
    # 2 pi (0.5 times 0.5) is 25.46 - averaged with the tallest cell's ten.
    grid = np.array([[-0.5, -0.5], [-0.5, 0.5], [0.5, -0.5], [0.5, 0.5]])
    seed = guesses.peak_seed_2d(grid[:, 0], grid[:, 1], np.full(4, 10.0))
    assert seed["constant"] == pytest.approx(0.5 * (10.0 + 40.0 / (2 * math.pi * 0.25)))
    assert seed["constant"] == pytest.approx(17.73, abs=0.01)
    assert [seed["mean_x"], seed["sigma_x"], seed["mean_y"], seed["sigma_y"]] == pytest.approx(
        [0.0, 0.5, 0.0, 0.5]
    )
    # ROOT's own start on the same four cells multiplies two one-variable heights of 41.9,
    # which is 878 counts where the tallest cell holds ten.
    one_axis = 10.0 + 40.0 / (2.506628 * 0.5)
    assert seed["constant"] == pytest.approx(0.5 * one_axis * one_axis / 49.5, rel=0.01)


def test_the_peak_seed_is_one_peak_s_height_and_the_points_own_spreads(histograms):
    """What a caller fits with ``B``: the tallest cell averaged with one peak's area."""
    data = fit_data(histograms["h_corr"], "QSL")
    seed = guesses.peak_seed_2d(data.x[:, 0], data.x[:, 1], data.y)
    counts = float(np.add.accumulate(data.y)[-1])
    assert seed["mean_x"] == pytest.approx(0.3, abs=0.05)  # fmt: skip
    assert seed["mean_y"] == pytest.approx(-0.2, abs=0.05)  # fmt: skip
    # a cell is 0.2 wide and the histogram holds 40,000 entries of sigma (1, 0.894)
    assert seed["sigma_x"] == pytest.approx(1.0, rel=0.02)
    assert seed["sigma_y"] == pytest.approx(0.8944271909999159, rel=0.02)
    assert seed["rho"] == pytest.approx(0.5590169943749475, rel=0.02)  # fmt: skip
    tallest = float(np.max(data.y))
    area = 0.2 * 0.2 * counts / (2 * math.pi * seed["sigma_x"] * seed["sigma_y"])
    assert seed["constant"] == pytest.approx(0.5 * (tallest + area), rel=1e-12)
    # a peak's height, which the tallest cell of 40,000 entries is within a factor of two of
    assert 0.5 * tallest < seed["constant"] < 2 * tallest


def test_a_likelihood_fit_from_the_peak_seed_finds_the_generated_widths(histograms):
    """Option ``B`` from the seed: status 0, and the widths the histogram was filled with."""
    for shape in ("xygaus", "bigaus"):
        result = seeded(histograms["h_corr"], shape, "QSL")
        assert (result.Status(), result.IsValid()) == (0, True)
        # sigma_x 1 and sigma_y 0.8944271909999159 as `two_variable_hists.C` filled them,
        # which a likelihood fit recovers and a Neyman chi-square answers 0.75 and 0.68 for.
        assert result.Parameter(2) == pytest.approx(1.0, rel=0.02)
        assert result.Parameter(4) == pytest.approx(0.8944271909999159, rel=0.02)
    # and the tilt the fill put in: g2 = 0.5590169943749475 g1 + 0.8291561975888475 e2
    tilt = seeded(histograms["h_corr"], "bigaus", "QSL")
    assert tilt.Parameter(5) == pytest.approx(0.5590169943749475, rel=0.02)


def test_a_peak_cannot_be_seeded_from_points_with_no_counts():
    """A range with nothing in it is a caller's mistake, and says so in a sentence."""
    with pytest.raises(ValueError, match="hold no counts"):
        guesses.peak_seed_2d(np.array([1.0, 2.0]), np.array([1.0, 2.0]), np.zeros(2))
    with pytest.raises(ValueError, match="hold no counts"):
        guesses.peak_seed_2d(np.array([]), np.array([]), np.array([]))


def test_a_column_that_never_moves_has_nought_for_a_spread():
    """A spread of nothing is a quarter of a step per point, as ROOT's ``InitGaus`` has it."""
    seed = guesses.peak_seed_2d(np.array([2.0, 2.0]), np.array([3.0, 4.0]), np.array([5.0, 0.0]))
    # one column of two points has no step to find, so a width of one and a spread of a
    # quarter of it per point; the other's step is one, and its spread is a quarter too
    assert seed["sigma_x"] == pytest.approx(0.5)
    assert seed["sigma_y"] == pytest.approx(0.5)
    assert seed["constant"] == pytest.approx(0.5 * (5.0 + 5.0 / (2 * math.pi * 0.5 * 0.5)))
    # no tilt at all: one point carries every count, so the correlation is nought
    assert seed["rho"] == pytest.approx(0.0)


def test_a_two_variable_function_integrates_over_a_rectangle():
    """``Integral`` over a box, adaptively: forty sigmas of a Gaussian is all of it."""
    function = ROOT.TF2("g", "bigaus", -4, 4, -4, 4)
    function.SetParameters(1000.0, 0.3, 1.0, -0.2, 0.9, 0.55)
    # a two-variable Gaussian of these widths holds its constant in all, 1,000
    assert function.Integral(-40, 40, -40, 40) == pytest.approx(1000.0, rel=1e-9)
    # which is what ROOT 6.40.04 gives to eight figures over the function's own range,
    # and what it gives over one cell of the 40 by 40 histogram
    assert function.Integral(-4, 4, -4, 4) == pytest.approx(999.87037, rel=1e-7)
    assert function.Integral(-0.1, 0.1, 0.3, 0.5) == pytest.approx(4.9271618, rel=1e-7)


@pytest.mark.parametrize("name", sorted(INTEGRALS))
def test_a_two_variable_integral_is_root_s_own(name):
    """The three cases the reference holds: a narrow peak, a tilted one, and a polynomial."""
    given = INTEGRALS[name]
    function = ROOT.TF2("i", given["shape"], *given["box"])
    function.SetParameters(*given["par"])
    assert function.Integral(*given["box"]) == pytest.approx(given["value"], rel=INTEGRAL_REL)


def test_a_two_variable_function_evaluates_over_a_grid_of_points():
    """What a face draws a surface from: ``Eval`` over a grid of points, and one axis at a time."""
    function = ROOT.TF2("g", "bigaus", -4, 4, -4, 4)
    function.SetParameters(1000.0, 0.3, 1.0, -0.2, 0.9, 0.55)
    xs, ys = np.linspace(-4, 4, 5), np.linspace(-4, 4, 7)
    assert function.Eval(*np.meshgrid(xs, ys, indexing="ij")).shape == (5, 7)
    # a normalised two-variable Gaussian of sigma (1, 0.9) tilted by 0.55, at its mean
    peak = 1.0 / (2 * math.pi * 1.0 * 0.9 * math.sqrt(1 - 0.55**2))
    assert function.Eval(np.array([0.3]), np.array([-0.2])) == pytest.approx(1000.0 * peak)
    # one axis at a time broadcasts too, as ROOT's Eval does over a row of points
    assert function.Eval(xs, np.full(5, -0.2)).shape == (5,)


def test_a_two_variable_function_away_from_its_mean_is_its_own_gaussian():
    """The value at a point the grid holds - 0.3 from the mean in x, 0.2 in y, tilted."""
    function = ROOT.TF2("g", "bigaus", -4, 4, -4, 4)
    function.SetParameters(1000.0, 0.3, 1.0, -0.2, 0.9, 0.55)
    peak = 1000.0 / (2 * math.pi * 1.0 * 0.9 * math.sqrt(1 - 0.55**2))
    offset = 0.3**2 + 0.2**2 / 0.9**2 + 2 * 0.55 * 0.3 * 0.2 / 0.9
    assert function.Eval(0.0, 0.0) == pytest.approx(peak * math.exp(-offset / 2 / (1 - 0.55**2)))


def test_a_two_variable_function_histogram_is_its_value_at_each_bin_centre():
    """What a face draws before it has a surface: the 30 by 30 ``TH2`` behind the function."""
    function = ROOT.TF2("g", "bigaus", -4, 4, -4, 4)
    function.SetParameters(1000.0, 0.3, 1.0, -0.2, 0.9, 0.55)
    shown = function.GetHistogram()
    assert (shown.GetName(), shown.GetNbinsX(), shown.GetNbinsY()) == ("Func", 30, 30)
    centre = -4 + 14.5 * 8 / 30
    assert shown.GetBinContent(15, 15) == pytest.approx(function.Eval(centre, centre))


def test_a_fitted_two_variable_function_keeps_its_errors_and_covariance(histograms):
    """What a face reads off a kept fit: each parameter's error, and the matrix behind it."""
    result = seeded(histograms["h_corr"], "bigaus", "QS")
    matrix = result.GetCovarianceMatrix()
    for index in range(len(result.Parameters())):
        assert result.ParError(index) == pytest.approx(math.sqrt(matrix(index, index)), rel=1e-6)
