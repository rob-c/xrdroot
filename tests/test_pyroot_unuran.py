"""``TUnuran``, its distributions, and ``DistSampler``, as ROOT's macros use them.

Where a number is compared exactly it is ROOT 6.40.04's, built with UNU.RAN; elsewhere the
numbers made are compared with the distribution they are to be of.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from pyrootsupport import fresh
from xrdroot import pyroot as ROOT
from xrdroot.cppstd.cells import Cell
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint.execute import run_source
from xrdroot.pyroot.core.distsampler import DistSampler, DistSamplerOptions


@pytest.fixture(autouse=True)
def _fresh(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(DistSamplerOptions, "_sampler", "Unuran")
    monkeypatch.setattr(DistSamplerOptions, "_algorithms", ["auto", "vnrou"])
    monkeypatch.setattr(DistSamplerOptions, "_level", 0)
    monkeypatch.setattr(DistSamplerOptions, "_extra", {})
    ROOT.gRandom.SetSeed(4357)
    yield from fresh(tmp_path)


def gauss(x: Any) -> float:
    return math.exp(-0.5 * ((float(x) - 1.0) / 2.0) ** 2)


def slope(x: float) -> float:
    return -(x - 1.0) / 4.0 * gauss(x)


def cdf(x: float) -> float:
    return 0.5 * math.erfc((1.0 - x) / 2.0 / math.sqrt(2.0))


def moments(values: Any) -> tuple[float, float]:
    return float(np.mean(values)), float(np.std(values))


def made(distribution: Any, method: str | None = None) -> Any:
    unuran = ROOT.TUnuran(ROOT.gRandom)
    assert unuran.Init(distribution, *([] if method is None else [method]))
    return unuran


# -- distributions -------------------------------------------------------------------------------


def test_a_continuous_distribution_says_what_it_was_given() -> None:
    dist = ROOT.TUnuranContDist(ROOT.TF1("g", "exp(-x*x/2)", -1, 1))
    low, high = Cell(7.0), Cell(7.0)
    assert not dist.GetDomain(low, high) and (low.value, high.value) == (7.0, 7.0)
    assert not (dist.HasCdf() or dist.HasMode() or dist.HasPdfArea() or dist.IsLogPdf())
    assert (dist.Mode(), dist.PdfArea(), dist.Cdf(1.0)) == (0.0, 0.0, 0.0)
    dist.SetDomain(-2.0, 3.0)
    dist.SetMode(0.5)
    dist.SetPdfArea(2.5)
    dist.SetCdf(cdf)
    assert dist.GetDomain(low, high) and (low.value, high.value) == (-2.0, 3.0)
    assert (dist.Mode(), dist.PdfArea(), dist.Cdf(1.0)) == (0.5, 2.5, 0.5)
    assert dist.Pdf(1.0) == pytest.approx(math.exp(-0.5), rel=1e-15)
    dist.SetDomain(1.0, 1.0)
    assert not dist.GetDomain(low, high)
    assert ROOT.TUnuranContDist().Pdf(3.0) == 0.0


def test_a_slope_is_the_one_given_or_a_numerical_one() -> None:
    assert ROOT.TUnuranContDist(gauss).DPdf(2.0) == pytest.approx(slope(2.0), rel=1e-9)
    assert ROOT.TUnuranContDist(gauss, lambda x: 8.0).DPdf(2.0) == 8.0
    full = ROOT.TUnuranContDist(gauss, slope, cdf, False)
    assert full.HasCdf() and not full.IsLogPdf()
    assert ROOT.TUnuranContDist(gauss, None, True).IsLogPdf()


def test_a_distribution_of_several_variables_says_what_it_was_given() -> None:
    dist = ROOT.TUnuranMultiContDist(ROOT.TF2("f", "exp(-x*x-2*y)", 0, 1, 0, 1))
    assert dist.NDim() == 2 and not dist.IsLogPdf()
    assert dist.GetLowerDomain() is None and dist.GetMode() is None
    dist.SetDomain(0, 0)  # two null pointers
    assert dist.GetUpperDomain() is None
    dist.SetDomain([0.0, 1.0], [2.0, 3.0])
    dist.SetMode([0.5, 1.5])
    assert (dist.GetLowerDomain(), dist.GetUpperDomain()) == ([0.0, 1.0], [2.0, 3.0])
    assert dist.GetMode() == [0.5, 1.5]


def test_a_distribution_of_several_variables_has_a_numerical_slope_along_each() -> None:
    dist, grad = ROOT.TUnuranMultiContDist(ROOT.TF2("f", "exp(-x*x-2*y)", 0, 1, 0, 1)), np.zeros(2)
    dist.Gradient([0.5, 0.25], grad)
    value = math.exp(-0.75)
    assert dist.Pdf([0.5, 0.25]) == pytest.approx(value, rel=1e-15)
    assert grad.tolist() == pytest.approx([-value, -2.0 * value], rel=1e-9)


def test_a_distribution_counts_its_functions_variables_where_it_is_not_told_them() -> None:
    assert ROOT.TUnuranMultiContDist(lambda x: 0.0, 3, True).IsLogPdf()
    assert ROOT.TUnuranMultiContDist(ROOT.TF2("f", "x*y"), True).IsLogPdf()
    counted = ROOT.Math.Functor(lambda x: x[0], 4)
    assert ROOT.TUnuranMultiContDist(counted).NDim() == 4


def test_a_discrete_distribution_says_what_it_was_given() -> None:
    dist = ROOT.TUnuranDiscrDist(lambda k: 0.5 ** (k + 1) if k >= 0 else 0.0)
    low, high = Cell(7), Cell(7)
    assert not dist.GetDomain(low, high)
    assert (dist.Mode(), dist.ProbSum(), dist.Cdf(2)) == (0, 0.0, 0.875)
    assert not (dist.HasMode() or dist.HasProbSum() or dist.HasCdf())
    dist.SetDomain(1, 9)
    dist.SetMode(1)
    dist.SetProbSum(0.5)
    dist.SetCdf(lambda k: 0.25 * k)
    assert dist.GetDomain(low, high) and (low.value, high.value) == (1, 9)
    assert (dist.Mode(), dist.ProbSum(), dist.Cdf(2)) == (1, 0.5, 0.5)
    vector = ROOT.TUnuranDiscrDist([0.2, 0.3, 0.5], 3)
    assert vector.ProbVec() == [0.2, 0.3, 0.5]
    assert [vector.Pmf(k) for k in (-1, 1, 3)] == [0.0, 0.3, 0.0]
    array = np.array([0.1, 0.9, 5.0])
    assert ROOT.TUnuranDiscrDist(array, array[2:]).ProbVec() == [0.1, 0.9]


def test_an_empirical_distribution_is_of_values_or_of_bins() -> None:
    values = ROOT.TUnuranEmpDist([1.0, 2.0, 4.0], 3)
    assert values.Data() == [1.0, 2.0, 4.0] and not values.IsBinned() and values.NDim() == 1
    pairs = ROOT.TUnuranEmpDist(2, [1.0, 2.0], [3.0, 4.0])
    assert pairs.NDim() == 2 and pairs.Data() == [1.0, 3.0, 2.0, 4.0]
    vector = ROOT.std.vector["double"]([1.0, 2.0, 3.0, 4.0])
    assert ROOT.TUnuranEmpDist(vector.begin(), vector.end(), 2).NDim() == 2
    histogram = ROOT.TH1D("h", "h", 2, -1.0, 3.0)
    histogram.Fill(0.5, 3.0)
    binned = ROOT.TUnuranEmpDist(histogram)
    assert binned.IsBinned() and (binned.LowerBin(), binned.UpperBin()) == (-1.0, 3.0)
    assert binned.Data() == [3.0, 0.0]
    buffered = ROOT.TH1D("b", "b", 2, 0.0, 0.0)
    for x in (1.0, 5.0):
        buffered.Fill(x)
    assert ROOT.TUnuranEmpDist(buffered).Data() == [1.0, 5.0]
    assert ROOT.TUnuranEmpDist(buffered, False).IsBinned()
    assert ROOT.TUnuranEmpDist().Data() == []


# -- TUnuran -------------------------------------------------------------------------------------


@pytest.mark.parametrize(("method", "name"), [
    (None, "TDR"), ("tdr; c=0; variant_ps=on", "TDR"),
    ("arou; max_sqhratio=0.9; max_segments=20", "AROU"),
    ("nrou", "NROU"), ("method=hinv", "HINV"), ("ninv", "NINV"),
])  # fmt: skip
def test_the_methods_of_one_variable_make_the_distributions_numbers(
    method: str | None, name: str
) -> None:
    unuran = made(ROOT.TUnuranContDist(gauss, slope, cdf, False), method)
    values = [unuran.Sample() for _ in range(3000)]
    assert moments(values) == pytest.approx((1.0, 2.0), abs=0.15)
    assert unuran.GetGenId().startswith(f"{name}.")
    assert unuran.MethodName() == (method or "auto")
    assert (unuran.IsDistCont(), unuran.IsDistDiscrete()) == (True, False)
    assert (unuran.GetDistType(), unuran.GetDimension()) == (0x10, 1)


def test_a_logarithm_of_a_density_makes_the_densitys_numbers() -> None:
    log = ROOT.TUnuranContDist(lambda x: -0.5 * x * x, lambda x: -x, True)
    unuran = made(log, "tdr")
    assert moments([unuran.Sample() for _ in range(3000)]) == pytest.approx((0, 1), abs=0.08)
    several = ROOT.TUnuranMultiContDist(lambda x: -0.5 * (x[0] ** 2 + x[1] ** 2), 2, True)
    unuran, point = made(several), np.zeros(2)
    assert unuran.SampleMulti(point) and point.any()


def test_a_polygon_and_its_squeeze_are_as_unurans_are() -> None:
    """ROOT prints these areas of arou's for a normal density of this kind."""
    unuran = made(ROOT.TUnuranContDist(gauss), "arou")
    said = unuran.GetInfo()
    assert "area(hat) = 2.51328" in said and "squeeze/hat = 0.992136" in said
    assert "# segments = 45" in said


@pytest.mark.parametrize("method", [None, "hitro; thinning=2; burnin=10"])
def test_the_methods_of_several_variables_make_points(method: str | None) -> None:
    dist = ROOT.TUnuranMultiContDist(lambda x: gauss(x[0]) * math.exp(-0.5 * x[1] ** 2), 2)
    dist.SetDomain([-9.0, 0.0], [9.0, 9.0])
    unuran, points = made(dist, method), np.zeros((4000, 2))
    for row in points:
        assert unuran.SampleMulti(row)
    assert moments(points[:, 0]) == pytest.approx((1.0, 2.0), abs=0.3)
    assert points[:, 1].min() >= 0.0
    assert unuran.IsDistMultiCont() and unuran.GetDimension() == 2
    assert "bounding rectangle" in unuran.GetInfo()


@pytest.mark.parametrize("method", [None, "dari", "dau", "dgt"])
def test_the_methods_of_integers_make_a_functions(method: str | None) -> None:
    dist = ROOT.TUnuranDiscrDist(lambda k: math.exp(-5 - math.lgamma(k + 1)) * 5.0**k)
    dist.SetDomain(0, 60)
    unuran = made(dist, method)
    values = [unuran.SampleDiscr() for _ in range(3000)]
    assert moments(values) == pytest.approx((5.0, math.sqrt(5.0)), abs=0.2)
    assert unuran.IsDistDiscrete()
    assert unuran.GetGenId().startswith((method or "dari").upper())


def test_a_vector_of_probabilities_makes_its_integers() -> None:
    unuran = made(ROOT.TUnuranDiscrDist([0.0, 1.0, 3.0], 3))
    assert unuran.GetGenId().startswith("DGT")
    assert np.mean([unuran.SampleDiscr() for _ in range(2000)]) == pytest.approx(1.75, abs=0.05)


def test_the_mode_of_a_function_of_integers_is_looked_for() -> None:
    for peak in (0, 3, 100):
        dist = ROOT.TUnuranDiscrDist(lambda k, peak=peak: math.exp(-0.5 * (k - peak) ** 2))
        dist.SetDomain(0, 101)
        unuran = made(dist, "dari")
        assert np.mean([unuran.SampleDiscr() for _ in range(500)]) == pytest.approx(peak, abs=1)


def test_samples_and_histograms_make_more_of_themselves() -> None:
    sample = [float(x) for x in np.random.default_rng(1).normal(1.0, 2.0, 500)]
    for method in (None, "empk; smoothing=0.5; varcor=off", "empl"):
        unuran = made(ROOT.TUnuranEmpDist(sample, 500), method)
        values = [unuran.Sample() for _ in range(3000)]
        assert moments(values) == pytest.approx((1.0, 2.0), abs=0.3)
        assert unuran.IsDistEmpirical()
    histogram = ROOT.TH1D("h", "h", 2, 0.0, 2.0)
    histogram.SetBinContent(2, 5.0)
    unuran = made(ROOT.TUnuranEmpDist(histogram), "empk")
    assert unuran.MethodName() == "hist"
    assert 1.0 <= min(unuran.Sample() for _ in range(50))
    rows, point = [1.0, 2.0, 0.0, 5.0, 2.0, 1.0, 4.0, 4.5], np.zeros(2)
    unuran = made(ROOT.TUnuranEmpDist(rows, 8, 2))
    assert unuran.MethodName() == "vempk" and unuran.SampleMulti(point)
    assert "window width" in unuran.GetInfo()


def test_unurans_strings_name_a_distribution_and_a_method() -> None:
    for text, method, mean in (
        ("normal(3.,0.75); domain=(3,inf)", "method=tdr", 3.0 + 0.75 * math.sqrt(2 / math.pi)),
        ("distr = gamma(2)", "arou", 2.0), ("exponential(2)", "auto", 2.0),
        ("beta(2,2)", "auto", 0.5), ("beta(1,2); mode=0", "arou", 1 / 3),
        ("uniform", "auto", 0.5), ("chisquare(4)", "auto", 4.0),
        ("student(30)", "auto", 0.0), ("cauchy; domain=(-1,1)", "auto", 0.0),
        ("geometric(0.5)", "dari", 1.0), ("poisson(4)", "dgt", 4.0),
    ):  # fmt: skip
        unuran = made(text, method)
        discrete = unuran.IsDistDiscrete()
        values = [unuran.SampleDiscr() if discrete else unuran.Sample() for _ in range(3000)]
        assert np.mean(values) == pytest.approx(mean, abs=0.15), text
        assert unuran.MethodName() == ""
    assert "standard distribution" in unuran.GetInfo()


def test_poisson_and_binomial_numbers_are_made_and_made_again() -> None:
    unuran = ROOT.TUnuran()
    assert not unuran.ReInitDiscrDist(1, [3.0])
    assert unuran.InitPoisson(3.0)
    assert np.mean([unuran.SampleDiscr() for _ in range(3000)]) == pytest.approx(3, abs=0.15)
    assert unuran.MethodName() == "dstd" and unuran.GetGenId().startswith("DSTD")
    assert unuran.ReInitDiscrDist(1, [30.0])
    assert np.mean([unuran.SampleDiscr() for _ in range(3000)]) == pytest.approx(30, abs=0.5)
    assert unuran.InitBinomial(10, 0.3, "dau")
    values = [unuran.SampleDiscr() for _ in range(3000)]
    assert max(values) <= 10 and np.mean(values) == pytest.approx(3.0, abs=0.15)


@pytest.mark.parametrize(("distribution", "method", "said"), [
    (ROOT.TUnuranContDist(gauss), "hinv", "entry missing: CDF"),
    (ROOT.TUnuranContDist(), "tdr", "entry missing: PDF"),
    (ROOT.TUnuranContDist(gauss), "nothing", "invalid method 'nothing'"),
    (ROOT.TUnuranContDist(gauss), "tdr; c=one", "invalid data 'one'"),
    (ROOT.TUnuranContDist(gauss), "", "string is empty"),
    (ROOT.TUnuranDiscrDist(lambda k: 1.0), "dgt", "entry missing: PV"),
    (ROOT.TUnuranDiscrDist([1.0], 1), "dari", "entry missing: PMF"),
    (ROOT.TUnuranEmpDist(ROOT.TH2D("n", "", 1, 0, 1, 1, 0, 1)), "hist", "invalid distribution"),
    ("", "tdr", "string is empty"), ("other(1)", "tdr", "unknown distribution: 'other'"),
    ("gamma", "tdr", "invalid number of parameters"),
    ("normal(a)", "tdr", "not a list of numbers"),
])  # fmt: skip
def test_what_unuran_cannot_make_is_said_and_init_is_false(
    distribution: Any, method: str, said: str, capfd: pytest.CaptureFixture[str]
) -> None:
    unuran = ROOT.TUnuran()
    given = method or " ; "
    assert not unuran.Init(distribution, given)
    heard = capfd.readouterr()
    assert said in heard.err + heard.out
    assert unuran.GetInfo() == "" and not unuran.SampleMulti([0.0])


class Derived(type(ROOT.TUnuranContDist()).__mro__[1]):  # type: ignore[misc]
    """A distribution of a kind of its own."""


@pytest.mark.parametrize(("distribution", "method", "said"), [
    (ROOT.TUnuranContDist(gauss), "pinv", "use one of tdr, arou"),
    (ROOT.TUnuranContDist(gauss), "tdr; colour=3", "'colour' of the method 'tdr'"),
    (ROOT.TUnuranContDist(gauss), "nrou; r=3", "or use one of none"),
    (ROOT.TUnuranMultiContDist(lambda x: 1.0, 2), "gibbs", "vnrou and hitro"),
    (ROOT.TUnuranDiscrDist([1.0], 1), "dss", "dgt, dau and dari"),
    (ROOT.TUnuranEmpDist([1.0, 2.0], 2), "cstd", "empk and empl"),
    ("weibull(3)", "tdr", "from a string"), ("normal; area=3", "tdr", "domain=\\(low,high\\)"),
    (Derived(), "tdr", "none of them"),
])  # fmt: skip
def test_what_unuran_has_and_xrdroot_has_not_is_refused(
    distribution: Any, method: str, said: str
) -> None:
    with pytest.raises(UnsupportedFeatureError, match=said):
        ROOT.TUnuran().Init(distribution, method)


def test_a_generator_is_described_under_unurans_headings() -> None:
    sample = ROOT.TUnuranEmpDist([1.0, 2.0], 2)
    for dist, method, said in (
        (ROOT.TUnuranContDist(gauss), "tdr", "# intervals"),
        (ROOT.TUnuranContDist(gauss, None, cdf, False), "ninv", "Numerical INVersion"),
        (ROOT.TUnuranDiscrDist([1.0], 1), "dau", "discrete univariate"),
        (sample, "empl", "continuous empirical univariate"),
    ):
        unuran = made(dist, method)
        assert said in unuran.GetInfo(True) and unuran.GetGenId() in unuran.GetInfo()


def test_the_uniform_numbers_are_those_of_the_generator_given() -> None:
    other = ROOT.TRandom3(11)
    unuran = ROOT.TUnuran(other, 1)
    assert unuran.GetRandom() is other
    dist = ROOT.TUnuranContDist(gauss)
    assert unuran.Init(dist, "tdr")
    first = unuran.Sample()
    unuran.SetSeed(11)
    assert unuran.Sample() == first
    unuran.SetRandom(ROOT.gRandom)
    assert unuran.GetRandom() is ROOT.gRandom
    assert unuran.SetLogLevel(2) and not unuran.SetLogStream()
    with pytest.raises(UnsupportedFeatureError, match="no Init has succeeded"):
        ROOT.TUnuran().Sample()


# -- DistSampler ---------------------------------------------------------------------------------


def few() -> Any:
    """Options for a small foam, which is made in a moment."""
    options = ROOT.Math.DistSamplerOptions(1)
    options.SetAlgoOption("nCells", 60)
    options.SetAlgoOption("nSampl", 60)
    return options


def sampler(kind: str, function: Any, *ranges: tuple[float, float], how: Any = "") -> Any:
    found = ROOT.Math.Factory.CreateDistSampler(kind)
    found.SetFunction(function, len(ranges))
    for axis, (low, high) in enumerate(ranges):
        found.SetRange(low, high, axis)
    found.SetSeed(4357)
    assert found.Init(how)
    return found


@pytest.mark.parametrize("kind", ["Unuran", "Foam"])
def test_a_sampler_makes_the_points_of_a_function_in_its_range(kind: str) -> None:
    found = sampler(kind, ROOT.TF1("g", "exp(-0.5*(x-1)^2)", -9, 9), (0.0, 2.0),
                    how=few() if kind == "Foam" else "")  # fmt: skip
    values = [found.Sample1D() for _ in range(2000)]
    assert 0.0 <= min(values) and max(values) <= 2.0
    assert np.mean(values) == pytest.approx(1.0, abs=0.05)
    assert found.HasParentPdf() and found.ParentPdf() is not None and found.NDim() == 1
    assert found.GetRandom() is ROOT.gRandom
    other = ROOT.TRandom3(5)
    found.SetRandom(other)
    assert found.GetRandom() is other
    point = np.zeros(1)
    assert found.Sample(point) and point[0] != 0.0 and found.Sample().shape == (1,)


@pytest.mark.parametrize("kind", ["Unuran", "Foam"])
def test_a_sampler_makes_points_of_two_variables_into_an_array(kind: str) -> None:
    function = ROOT.TF2("f", "exp(-0.5*x*x)*y", -2, 2, 0, 1)
    found = ROOT.Math.Factory.CreateDistSampler(kind)
    found.SetFunction(function)
    found.SetRange([-2.0, 0.0], [2.0, 1.0])
    assert found.Init(few() if kind == "Foam" else "")
    columns, rows = np.zeros(2000), np.zeros(2000)
    assert found.Generate(1000, columns) and found.Generate(1000, rows, True)
    for x, y in ((columns[:1000], columns[1000:]), (rows[::2], rows[1::2])):
        assert np.mean(x) == pytest.approx(0.0, abs=0.1)
        assert np.mean(y) == pytest.approx(2 / 3, abs=0.05)


def test_unurans_sampler_takes_the_mode_the_slope_the_area_and_the_cumulative() -> None:
    found = ROOT.Math.Factory.CreateDistSampler()
    found.SetFunction(gauss)
    found.SetMode(1.0)
    found.SetArea(5.0)
    found.SetDPdf(slope)
    found.SetCdf(cdf)
    found.SetPrintLevel(0)
    for method in ("tdr", "hinv"):
        assert found.Init(method)
        values = [found.Sample1D() for _ in range(2000)]
        assert moments(values) == pytest.approx((1.0, 2.0), abs=0.2)
    several = ROOT.Math.Factory.CreateDistSampler("Unuran")
    several.SetFunction(lambda x: -0.5 * (x[0] ** 2 + x[1] ** 2), 2)
    several.SetUseLogPdf()
    several.SetMode([0.0, 0.0])
    assert several.Init("hitro") and several.Sample().shape == (2,)


def test_unurans_sampler_makes_integers_by_a_method_for_them() -> None:
    poisson = ROOT.TF1("p", "TMath::Exp(-4)*pow(4,x)/TMath::Gamma(x+1)", 0, 40)
    found = sampler("Unuran", poisson, (0.0, 40.0), how="dau")
    values = [found.Sample1D() for _ in range(2000)]
    assert all(value == int(value) for value in values)
    assert np.mean(values) == pytest.approx(4.0, abs=0.2)


def test_a_sampler_counts_bins() -> None:
    found = sampler("Unuran", ROOT.TF1("g", "x", 0, 2), (0.0, 2.0))
    value, error = Cell(0.0), Cell(0.0)
    assert found.SampleBin(100.0, value, error) and found.SampleBin(100.0, value)
    assert 50.0 < value.value < 150.0 and error.value == 10.0
    data = ROOT.Fit.BinData()
    assert found.Generate(1000, [4], data, True, True)
    assert data.Size() == 4 and data.Error(3) == pytest.approx(math.sqrt(1000 * 0.5 * 1.75))
    other = ROOT.Fit.BinData()
    assert found.Generate(1000, 2, 0.0, 1.0, other, True, False)
    assert other.Size() == 2 and other.Error(0) == pytest.approx(math.sqrt(other.Value(0)))


def test_a_sampler_counts_bins_of_two_variables() -> None:
    found = sampler("Unuran", lambda x: x[0] + x[1], (0.0, 1.0), (0.0, 1.0))
    data = ROOT.Fit.BinData()
    assert found.Generate(10000, [2, 3], data)
    assert data.Size() == 6


def test_points_are_gathered_unbinned() -> None:
    found = sampler("Unuran", lambda x: math.exp(-0.5 * (x[0] ** 2 + x[1] ** 2)),
                    (-9.0, 9.0), (-9.0, 9.0))  # fmt: skip
    data = ROOT.Fit.UnBinData()
    assert found.Generate(20, data)
    assert (data.Size(), data.NPoints(), data.NDim()) == (20, 20, 2)
    assert data.Coords(3).shape == (2,)
    single = ROOT.Fit.UnBinData(5)
    single.Add(3.0)
    single._sized(4)  # it has a point of one coordinate already
    assert single.NDim() == 1 and single.Coords(0).tolist() == [3.0]


def test_a_sampler_that_is_not_set_up_says_so(capfd: pytest.CaptureFixture[str]) -> None:
    for kind in ("Unuran", "Foam"):
        found = ROOT.Math.Factory.CreateDistSampler(kind)
        assert not found.Init()
        assert found.Sample() is None and not found.Sample([0.0])
        assert not found.Generate(3, [0.0] * 3)
    heard = "".join(capfd.readouterr())
    assert "SetFunction first" in heard and "not been initialized" in heard


def test_a_sampler_that_cannot_be_set_up_says_why(capfd: pytest.CaptureFixture[str]) -> None:
    foam = ROOT.Math.Factory.CreateDistSampler("Foam")
    foam.SetFunction(gauss)
    assert not foam.Init()
    unuran = ROOT.Math.Factory.CreateDistSampler("Unuran")
    unuran.SetFunction(gauss)
    assert not unuran.Init("hinv")
    good = sampler("Unuran", gauss, (-9.0, 9.0))
    assert not good.Generate(9, [3], ROOT.Fit.BinData(), False)
    assert ROOT.Math.Factory.CreateDistSampler("None") is None
    heard = "".join(capfd.readouterr())
    for said in ("SetRange first", "entry missing: CDF", "fixed events", "typeName = None"):
        assert said in heard


def test_a_bare_sampler_is_only_what_the_others_share() -> None:
    bare = DistSampler()
    assert bare.GetRandom() is None and bare.Sample() is None
    assert not bare.SampleBin(1.0, Cell(0.0))
    with pytest.raises(UnsupportedFeatureError, match="CreateDistSampler"):
        bare.Init()


def test_options_begin_with_the_defaults_and_are_printed(
    capsys: pytest.CaptureFixture[str],
) -> None:
    options = ROOT.Math.DistSamplerOptions(2)
    assert (options.Sampler(), options.Algorithm(), options.PrintLevel()) == ("Unuran", "vnrou", 0)
    assert options.ExtraOptions() is None and ROOT.Math.DistSamplerOptions().Algorithm() == ""
    options.Print()
    assert capsys.readouterr().out == (
        "         DistSampler Type :          Unuran\n"
        "    DistSampler Algorithm :           vnrou\n"
        "              Print Level :               0\n"
    )
    kind = ROOT.Math.DistSamplerOptions
    kind.SetDefaultSampler("Foam")
    kind.SetDefaultAlgorithm1D("tdr")
    kind.SetDefaultAlgorithmND("hitro")
    kind.SetDefaultPrintLevel(1)
    assert (kind.DefaultSampler(), kind.DefaultPrintLevel()) == ("Foam", 1)
    assert (kind.DefaultAlgorithm1D(), kind.DefaultAlgorithmND()) == ("tdr", "hitro")
    assert kind.FindDefault("Foam") is None
    kind.Default("Foam").SetValue("nCells", 500)
    assert kind.FindDefault("Foam") is kind.Default("Foam")


def test_options_have_settings_of_their_own(capsys: pytest.CaptureFixture[str]) -> None:
    kind = ROOT.Math.DistSamplerOptions
    kind.SetDefaultSampler("Foam")
    kind.Default("Foam").SetValue("nCells", 500)
    options = kind(1)
    options.SetPrintLevel(3)
    options.SetAlgorithm("arou")
    options.SetAlgoOption("nBin", 4)
    options.Print()
    assert capsys.readouterr().out == (
        "         DistSampler Type :            Foam\n"
        "    DistSampler Algorithm :            arou\n"
        "              Print Level :               3\n"
        "Foam specific options :\n"
        "                   nCells :             500\n"
        "                     nBin :               4\n"
    )
    assert kind.FindDefault("Foam").values == {"nCells": 500}
    options.SetSampler("Unuran")
    options.SetExtraOptions(kind.FindDefault("Foam"))
    assert options.Sampler() == "Unuran" and options.ExtraOptions().values == {"nCells": 500}


def test_options_set_a_sampler_up() -> None:
    options = ROOT.Math.DistSamplerOptions(1)
    options.SetAlgorithm("tdr")
    assert sampler("Unuran", gauss, (-9.0, 9.0), how=options).Sample1D()
    options.SetAlgoOption("c", 0)
    assert sampler("Unuran", gauss, (-9.0, 9.0), how=options).Sample1D()
    assert sampler("Foam", gauss, (-9.0, 9.0), how=few()).Sample1D()


def test_a_macro_reads_its_distributions_domain_and_its_bins(
    capsys: pytest.CaptureFixture[str],
) -> None:
    run_source("""
        #include "TUnuran.h"
        #include "TUnuranContDist.h"
        #include "Math/DistSampler.h"
        #include "Math/Factory.h"
        using namespace ROOT::Math;
        void m() {
           TF1 f("f", "x", 0, 2);
           TUnuranContDist d(&f);
           d.SetDomain(0, 2);
           double a = -1, b = -1;
           printf("%d ", d.GetDomain(a, b));
           printf("%g %g\\n", a, b);
           DistSampler *s = Factory::CreateDistSampler("Unuran");
           s->SetFunction(f, 1);
           s->SetRange(0, 2);
           printf("%d ", s->Init());
           double v = 0, e = 0;
           s->SampleBin(25, v, &e);
           printf("%g %d\\n", e, v > 0);
        }""", "m.C")  # fmt: skip
    assert capsys.readouterr().out == "1 0 2\n1 5 1\n"
