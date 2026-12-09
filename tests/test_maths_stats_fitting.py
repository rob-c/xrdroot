"""Unit tests for Maths, Fitting & Statistics additions (100% line and branch coverage)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from xrdroot.cppstd.cells import Cell
from xrdroot.function.vavilov import (
    _bessel_i_series,
    noncentral_chisquared_pdf,
    vavilov_cdf,
    vavilov_pdf,
)
from xrdroot.pyroot import ROOT
from xrdroot.pyroot.core.fft import TVirtualFFT
from xrdroot.pyroot.core.goftest import GoFTest, _ad_inf, _standardise

# -- Vavilov, LandauI, and noncentral_chisquared_pdf -------------------------------------------


def test_vavilov_pdf_cdf_and_tmath_wrappers() -> None:
    assert (vavilov_pdf(0.0, -0.1, 0.5), vavilov_pdf(0.0, 0.3, 1.5)) == (0.0, 0.0)
    assert 0.1 < float(vavilov_pdf(0.0, 0.3, 0.5)) < 0.6
    assert 0.0 < float(vavilov_cdf(0.0, 0.3, 0.5)) < 1.0
    # Gaussian asymptotic regime (kappa > 10) for both PDF and CDF.
    assert float(vavilov_pdf(-3.0, 12.0, 0.5)) > 0.0
    assert 0.0 < float(vavilov_cdf(-3.0, 12.0, 0.5)) < 1.0
    xs = np.array([-1.0, 0.5, 2.0])
    assert vavilov_pdf(xs, 0.2, 0.5).shape == (3,)
    assert vavilov_cdf(xs, 0.2, 0.5).shape == (3,)
    assert ROOT.TMath.Vavilov(0.0, 0.3, 0.5) == pytest.approx(vavilov_pdf(0.0, 0.3, 0.5))
    assert ROOT.TMath.VavilovI(0.0, 0.3, 0.5) == pytest.approx(vavilov_cdf(0.0, 0.3, 0.5))


def test_landau_i_and_noncentral_chisquared_pdf() -> None:
    assert 0.0 < ROOT.TMath.LandauI(0.0) < 1.0
    arr = ROOT.TMath.LandauI(np.array([-1.0, 0.0, 5.0]))
    assert arr.shape == (3,) and arr[0] < arr[1] < arr[2]
    assert (_bessel_i_series(0.0, 0.0), _bessel_i_series(1.0, 0.0)) == (1.0, 0.0)
    assert noncentral_chisquared_pdf(-1.0, 3.0, 1.0) == 0.0
    assert noncentral_chisquared_pdf(2.0, 4.0, 0.0) == pytest.approx(0.5 * math.exp(-1.0))
    assert ROOT.Math.noncentral_chisquared_pdf(2.0, 3.0, 1.0) == pytest.approx(0.172252, rel=1e-4)


# -- GoFTest (1-sample and 2-sample Anderson-Darling & Kolmogorov-Smirnov) ---------------------


def test_goftest_helpers_and_gaussian_lognormal() -> None:
    assert (_ad_inf(0.0), _ad_inf(1.0) > 0.0, _ad_inf(3.0) > 0.0) == (0.0, True, True)
    assert (list(_standardise(np.array([5.0]))), list(_standardise(np.array([2.0, 2.0])))) == (
        [0.0],
        [0.0, 0.0],
    )
    rng = np.random.default_rng(7)
    g_data = rng.normal(0.0, 1.0, 80)
    g_test = GoFTest(80, g_data, GoFTest.kGaussian)
    assert g_test.AndersonDarlingTest("t") > 0.0 and 0.0 <= g_test(GoFTest.kAD) <= 1.0
    assert g_test.KolmogorovSmirnovTest("t") > 0.0 and 0.0 <= g_test(GoFTest.kKS) <= 1.0


def test_goftest_lognormal_and_exponential() -> None:
    rng = np.random.default_rng(11)
    ln_test = GoFTest(40, np.exp(rng.normal(0.0, 1.0, 40)))
    ln_test.SetDistribution(GoFTest.kLogNormal)
    assert 0.0 <= ln_test.AndersonDarlingTest() <= 1.0
    exp_test = GoFTest(4, [0.5, 1.0, 1.5, 2.0], GoFTest.kExponential)
    exp_zero = GoFTest(2, [0.0, 0.0], GoFTest.kExponential)
    assert exp_test.KolmogorovSmirnovTest("t") > 0.0 and exp_zero.AndersonDarlingTest("t") > 0.0


def test_goftest_user_pdf_cdf_and_two_sample_and_errors() -> None:
    data = np.array([0.1, 0.1, 0.4, 0.7, 0.9])
    cdf_test = GoFTest(5, data, lambda x: x)
    assert 0.0 <= cdf_test.AndersonDarlingTest() <= 1.0
    pdf_test = GoFTest(5, data, lambda _x: 1.0, GoFTest.kPDF, 0.0, 1.0)
    assert 0.0 <= pdf_test.AndersonDarlingTest() <= 1.0
    zero_pdf = GoFTest(5, data, lambda _x: 0.0, GoFTest.kPDF, 0.0, 1.0)
    assert zero_pdf.AndersonDarlingTest("t") > 0.0

    s1, s2 = np.array([1.0, 2.0, 3.0, 4.0]), np.array([1.2, 2.2, 3.1, 4.2])
    two = GoFTest(4, s1, 4, s2)
    ad2, ks2 = two.AndersonDarling2SamplesTest("t"), two.KolmogorovSmirnov2SamplesTest("t")
    assert ad2 >= 0.0 and ks2 >= 0.0
    assert 0.0 <= two(GoFTest.kAD2s) <= 1.0 and 0.0 <= two(GoFTest.kKS2s) <= 1.0
    tied = GoFTest(2, [1.0, 1.0], 2, [1.0, 1.0])
    assert tied.AndersonDarling2SamplesTest("t") == 0.0


def test_goftest_error_paths() -> None:
    with pytest.raises(TypeError):
        GoFTest(1)
    unset = GoFTest(2, [1.0, 2.0])
    with pytest.raises(ValueError):
        unset.AndersonDarlingTest()
    assert (unset.AndersonDarling2SamplesTest(), unset.KolmogorovSmirnov2SamplesTest()) == (
        -1.0,
        -1.0,
    )
    two = GoFTest(2, [1.0, 2.0], 2, [1.5, 2.5])
    assert (two.AndersonDarlingTest(), two.KolmogorovSmirnovTest(), two(99)) == (-1.0, -1.0, -1.0)


# -- TVirtualFFT and TH1::FFT / TransformHisto -------------------------------------------------


def test_tvirtualfft_modes_points_and_histograms() -> None:
    TVirtualFFT.SetTransform(None)
    assert TVirtualFFT.GetCurrentTransform() is None
    empty = TVirtualFFT(())
    empty.Transform()
    assert empty.GetN() == ()

    fft = TVirtualFFT.FFT(1, Cell(4), "R2C", [1.0, 2.0, 3.0, 4.0])
    assert (fft.GetN(), fft.GetType()) == ((4,), "R2C")
    fft.Transform()
    re_c, im_c = Cell(0.0), Cell(0.0)
    assert fft.GetPointComplex(0, re_c, im_c) == pytest.approx((10.0, 0.0))
    assert fft.GetPointComplex((0,), re_c, im_c, from_input=True) == pytest.approx((1.0, 0.0))
    assert fft.GetPointReal(0, from_input=True) == pytest.approx(1.0)
    assert fft.GetPointReal((0,)) == pytest.approx(10.0)

    out_buf, re_buf, im_buf = [0.0] * 4, [0.0] * 4, [0.0] * 4
    fft.GetPoints(out_buf)
    fft.GetPointsComplex(re_buf, im_buf)
    assert (out_buf[0], re_buf[0]) == pytest.approx((10.0, 10.0))


def test_tvirtualfft_other_modes_and_th1_fft() -> None:
    for opt, expected in (
        ("C2R", "C2R"),
        ("C2CFORWARD", "C2CFORWARD"),
        ("C2CBACKWARD", "C2CBACKWARD"),
        ("DHT", "R2R"),
    ):
        tr = TVirtualFFT.FFT(1, [4], opt)
        tr.SetPointsComplex([4.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0])
        tr.SetPoint(0, 4.0, 0.0)
        tr.SetPoint((1,), 0.0, 0.0)
        tr.Transform()
        assert tr.GetType() == expected
    sc = TVirtualFFT.SineCosine(1, 4)
    assert sc.GetType() == "R2R"

    h = ROOT.TH1D("hfft", "hfft", 4, 0.0, 4.0)
    for i in range(4):
        h.SetBinContent(i + 1, float(i + 1))
    TVirtualFFT.SetTransform(None)
    hm = h.FFT(None, "MAG")
    hp = h.FFT(None, "PH")
    hi = h.FFT(None, "IM")
    hr = ROOT.TH1.TransformHisto(TVirtualFFT.GetCurrentTransform(), hm, "RE")
    assert (hm.GetBinContent(1), hp.GetNbinsX(), hi.GetNbinsX(), hr is hm) == (10.0, 4, 4, True)


# -- WrappedFunction, MultiRootFinder, GSLRandomEngine, GenVector, Rotations, TKDE, TFormula ---


def test_wrapped_function_and_multiroot_solver() -> None:
    wf = ROOT.Math.WrappedFunction["double"](lambda x: x * x)
    assert wf(3.0) == pytest.approx(9.0)

    rf = ROOT.Math.MultiRootFinder("hybrids")
    rf.AddFunction(lambda x: 1.0 - x[0]).AddFunction(lambda x: 10.0 * (x[1] - x[0] * x[0]))
    rf.SetPrintLevel(0)
    assert rf.Solve([-1.0, -1.0]) is True and rf.Solve([1.0, 1.0]) is True
    assert (rf.Status(), rf.Name(), rf.Iterations() > 0) == (0, "hybrids", True)
    assert list(rf.X()) == pytest.approx([1.0, 1.0], abs=1e-5)


def test_multiroot_edge_cases_and_gsl_random() -> None:
    sing = ROOT.Math.MultiRootFinder()
    sing.AddFunction(lambda _x: 1.0).AddFunction(lambda _x: 1.0)
    stall = ROOT.Math.MultiRootFinder()
    stall.AddFunction(lambda x: x[0] * x[0] + 1.0)
    small_step = ROOT.Math.MultiRootFinder()
    small_step.AddFunction(lambda x: 1e6 * (x[0] - 1.0))
    bt_ok = ROOT.Math.MultiRootFinder()
    bt_ok.AddFunction(lambda x: math.atan(5.0 * x[0]))
    assert (
        sing.Solve([0.0, 0.0]),
        stall.Solve([1e-4], max_iter=1),
        small_step.Solve([1.0 + 1e-8], max_iter=5, abs_tol=1e-6, rel_tol=1e-3),
        bt_ok.Solve([1.5], max_iter=30),
    ) == (False, False, True, True)

    rng0 = ROOT.Math.GSLRandomEngine()
    rng0.Initialize()
    rng = ROOT.Math.GSLRandomEngine(123)
    rng.SetSeed(123)
    out = [0.0, 0.0]
    rng.GaussianND(2, [1.0, 2.0], [1.0, 0.2, 0.2, 1.0], out)
    assert 0.0 <= rng.Uniform() <= 1.0 and isinstance(rng.Gaussian(2.0), float) and len(out) == 2


def test_genvector_points_and_rotations() -> None:
    assert (
        ROOT.Math.PositionVector3D["Polar3D"],
        ROOT.Math.PositionVector3D["CylindricalEta3D"],
        ROOT.Math.PositionVector3D["Cylindrical3D"],
        ROOT.Math.PositionVector3D["Cartesian3D"],
    ) == (
        ROOT.Math.Polar3DPoint,
        ROOT.Math.RhoEtaPhiPoint,
        ROOT.Math.RhoZPhiPoint,
        ROOT.Math.XYZPoint,
    )
    with pytest.raises(TypeError):
        _ = ROOT.Math.PositionVector3D["NoSuchSystem"]

    eul = ROOT.Math.EulerAngles(0.3, 0.4, 0.5)
    r3 = ROOT.Math.Rotation3D(eul)
    q = ROOT.Math.Quaternion(r3)
    aa = ROOT.Math.AxisAngle(r3)
    zyx = ROOT.Math.RotationZYX(r3)
    r3_copy = ROOT.Math.Rotation3D()
    r3_copy._assign(q)
    q._assign(r3)
    assert q._matrix() == pytest.approx(r3_copy._matrix())
    assert aa._matrix() == pytest.approx(r3._matrix())
    assert zyx._matrix() == pytest.approx(r3._matrix())


def test_tkde_drawn_bands_tformula_linear_part_and_pad_highlight() -> None:
    kde = ROOT.TKDE(6, [1.0, 2.0, 2.5, 3.0, 3.5, 5.0], 0.0, 6.0)
    kde.Draw()
    lo, hi = kde.GetDrawnLowerFunction(), kde.GetDrawnUpperFunction()
    assert lo is not None and hi is not None and hi.Eval(2.5) >= lo.Eval(2.5)

    form = ROOT.TFormula("flin", "x[0]++x[1]++x[2]")
    assert form.GetLinearPart(0).GetTitle() == "x[0]" and form.GetLinearPart(9) is None

    c = ROOT.TCanvas("chl", "chl")
    c.SetHighLightColor(19)
    assert c.GetHighLightColor() == 19
