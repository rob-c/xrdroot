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

# -- Vavilov, LandauI, and noncentral_chisquared_pdf -------------------------------------------


def test_vavilov_pdf_cdf_and_tmath_wrappers(capfd: pytest.CaptureFixture[str]) -> None:
    # ROOT 6.40.04's numbers, printed on arm64: CERNLIB's approximation, not the exact density.
    roots = {(0.02, 0.3): (0.1641579933328875, 0.40809539987022703),
             (0.12, 0.3): (0.18784041002631122, 0.47669945129077623),
             (0.29, 0.3): (0.21968756613545856, 0.59381170139768036)}  # fmt: skip
    for shape, (density, below) in roots.items():
        assert ROOT.TMath.Vavilov(0.6, *shape) == pytest.approx(density, rel=1e-12)
        assert ROOT.TMath.VavilovI(0.6, *shape) == pytest.approx(below, rel=1e-12)
    xs = np.array([-1.0, 0.5, 2.0])
    assert ROOT.TMath.Vavilov(xs, 0.2, 0.5).tolist() == vavilov_pdf(xs, 0.2, 0.5).tolist()
    assert ROOT.TMath.VavilovI(xs, 0.2, 0.5).tolist() == vavilov_cdf(xs, 0.2, 0.5).tolist()
    assert capfd.readouterr().err == ""


def test_a_kappa_vavilov_was_not_fitted_for_is_complained_of_as_root_complains(
    capfd: pytest.CaptureFixture[str],
) -> None:
    assert ROOT.TMath.Vavilov(0.0, 0.005, 0.5) == 0.0
    assert ROOT.TMath.VavilovI(0.0, 12.5, 0.5) == 0.0
    said = "Error in <Vavilov distribution>: illegal value of kappa\n"
    assert capfd.readouterr().err == said * 2


def test_landau_i_and_noncentral_chisquared_pdf() -> None:
    assert 0.0 < ROOT.TMath.LandauI(0.0) < 1.0
    arr = ROOT.TMath.LandauI(np.array([-1.0, 0.0, 5.0]))
    assert arr.shape == (3,) and arr[0] < arr[1] < arr[2]
    assert (_bessel_i_series(0.0, 0.0), _bessel_i_series(1.0, 0.0)) == (1.0, 0.0)
    assert noncentral_chisquared_pdf(-1.0, 3.0, 1.0) == 0.0
    assert noncentral_chisquared_pdf(2.0, 4.0, 0.0) == pytest.approx(0.5 * math.exp(-1.0))
    assert ROOT.Math.noncentral_chisquared_pdf(2.0, 3.0, 1.0) == pytest.approx(0.172252, rel=1e-4)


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
    assert rf.AddFunction(lambda x: 1.0 - x[0]) == 1  # ROOT's answer is how many there are
    assert rf.AddFunction(lambda x: 10.0 * (x[1] - x[0] * x[0])) == 2
    rf.SetPrintLevel(0)
    assert rf.Solve([-1.0, -1.0]) is True and rf.Solve([1.0, 1.0]) is True
    assert (rf.Status(), rf.Name(), rf.Iterations() > 0) == (0, "hybrids", True)
    assert list(rf.X()) == pytest.approx([1.0, 1.0], abs=1e-5)


def test_multiroot_edge_cases_and_gsl_random() -> None:
    sing = ROOT.Math.MultiRootFinder()
    assert [sing.AddFunction(lambda _x: 1.0) for _ in range(2)] == [1, 2]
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
