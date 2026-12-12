"""Asymmetries, efficiencies, selected components and shifted likelihoods, as ROOT 6.40 drew them.

Each number was printed by a C++ macro of the same calls - the events either listed here or
generated after the same seed - to seventeen figures, or to ten for a curve's points.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from xrdroot.roofit.binning import RooBinning
from xrdroot.roofit.categories import RooCategory
from xrdroot.roofit.cmdargs import RooCmdArg
from xrdroot.roofit.collections import RooArgSet
from xrdroot.roofit.data.dataset import RooDataSet
from xrdroot.roofit.functions import RooFormulaVar, RooPolyVar, RooProduct
from xrdroot.roofit.pdfs.addpdf import RooAddPdf
from xrdroot.roofit.pdfs.basic import RooGaussian
from xrdroot.roofit.pdfs.decays import RooBMixDecay
from xrdroot.roofit.pdfs.realsum import RooRealSumPdf
from xrdroot.roofit.pdfs.resolution import RooTruthModel
from xrdroot.roofit.plot.curve import RooCurve
from xrdroot.roofit.plot.efficiency import asymmetry_interval
from xrdroot.roofit.rng import generator
from xrdroot.roofit.variables import RooConstVar, RooRealVar

NAN = float("nan")
#: ``RooHistError::getBinomialIntervalAsym(n, m)``.
INTERVALS = {
    (0, 0): (-1, 1),
    (3, 1): (-0.23680485100791981, 0.91546178739264605),
    (1, 3): (-0.91546178739264605, 0.23680485100791981),
    (0, 4): (-1, -0.5010705663649454),
    (60, 70): (-0.17102553596247166, 0.018460538278935235),
    (150, 120): (0.050629882894242507, 0.17159233932797971),
    (2, 2): (-0.62939778774509025, 0.62939778774509025),
    (7, 0): (0.69751448611827072, 1),
}
#: ``(y, its bar down, its bar up)`` of the four bins' points: of the events counted ...
COUNTED = [
    (0.33333333333333331, 0.8290694125698479, 0.55475072197452846),
    (-0.5, 0.41546178739264605, 0.73680485100791981),
    (0, 1, 1),
    (1, 1.3653789842741717, 0),
]
#: ... of the same for half the events, with ``Rescale(2)`` ...
RESCALED = [
    (0.66666666666666663, 1.6581388251396958, 1.1095014439490569),
    (-1, 0.83092357478529211, 1.4736097020158396),
    (0, 2, 2),
    (0, 2, 2),
]
#: ... of a range and a cut together ...
CHOSEN = [
    (0, 0.83449692948071497, 0.83449692948071497),
    (-1, 0, 0.87339357739641099),
    (0, 1, 1),
    (0, 1, 1),
]
#: ... and of the weighted events.
WEIGHTED = [
    (0, 0.63737743919909806, 0.63737743919909806),
    (0.14285714285714285, 0.58106548310374473, 0.58106548310374473),
    (NAN, NAN, NAN),
    (1, 0, 0),
]
EFFICIENCY = [
    (0.66666666666666663, 0.29727924669820516, 0.21761279037291414),
    (0.25, 0.16188936750892638, 0.25264868103795013),
    (NAN, NAN, NAN),
    (1, 0.38292492254802613, 0),
]
WEIGHTED_EFFICIENCY = [
    (0.5, 0.31868871959954903, 0.31868871959954903),
    (0.5714285714285714, 0.29053274155187236, 0.29053274155187236),
    (NAN, NAN, NAN),
    (1, 0, 0),
]


def command(name: str, *args: Any) -> RooCmdArg:
    return RooCmdArg(name, *args)


class Events:
    """Eight events in ``x``, a sign and an acceptance, counted or weighted."""

    def __init__(self) -> None:
        self.x, weight = RooRealVar("x", "x", 0, 4), RooRealVar("w", "w", 0, 10)
        self.sign = RooCategory("s", "", {"minus": -1, "plus": 1})
        self.kept = RooCategory("k", "", {"in": 1, "out": 0})
        seen = [self.x, self.sign, self.kept]
        self.counted = RooDataSet("d", "", RooArgSet(seen))
        self.weighted = RooDataSet("e", "", RooArgSet([*seen, weight]),
                                   command("WeightVar", weight))  # fmt: skip
        for at, sign, share in zip(
            (0.5, 0.6, 0.7, 1.5, 1.6, 1.7, 1.8, 3.5),
            (1, 1, -1, -1, -1, 1, -1, 1),
            (0.5, 1.5, 2, 1, 1, 3, 0.25, 2),
            strict=True,
        ):
            self.x.setVal(at)
            self.sign.setIndex(sign)
            self.kept.setIndex(int(sign > 0))
            self.counted.add(RooArgSet(seen))
            self.weighted.add(RooArgSet(seen), share)

    def plotted(self, data: Any, *options: RooCmdArg) -> tuple[Any, list[tuple[float, ...]]]:
        """The frame and its last points, with their bars."""
        frame = self.x.frame(command("Bins", 4))
        data.plotOn(frame, *options)
        hist = frame.getObject(frame.numItems() - 1)
        return frame, [
            (hist.GetPointY(i), hist.GetErrorYlow(i), hist.GetErrorYhigh(i))
            for i in range(hist.GetN())
        ]


def same(found: Any, expected: Any) -> None:
    np.testing.assert_allclose(found, expected, rtol=1e-11, atol=1e-13)


@pytest.mark.parametrize(("counts", "interval"), sorted(INTERVALS.items()))
def test_the_interval_of_an_asymmetry_is_roots(
    counts: tuple[int, int], interval: tuple[float, float]
) -> None:
    same(asymmetry_interval(*counts), interval)


def test_an_asymmetry_of_the_data_is_a_point_a_bin_with_binomial_bars() -> None:
    events = Events()
    frame, points = events.plotted(events.counted, command("Asymmetry", events.sign))
    same(points, COUNTED)
    hist = frame.getObject(0)
    assert hist.GetName() == "h_d_Asym[s]" and hist.entries == -1.0
    assert frame.GetYaxis().GetTitle() == "Asymmetry in s"
    assert frame.GetMaximum() == 1.1
    assert hist.GetX().tolist() == [0.5, 1.5, 2.5, 3.5] and hist.GetY()[3] == 1.0


def test_an_asymmetry_is_rescaled_and_of_the_events_chosen() -> None:
    events = Events()
    frame, points = events.plotted(
        events.counted, command("Asymmetry", events.sign), command("Rescale", 2.0),
        command("XErrorSize", 0.0), command("Cut", "x<2"))  # fmt: skip
    same(points, RESCALED)
    assert frame.getObject(0).GetName() == "h_d_Asym[s]_Cut[x<2]"
    assert frame.getObject(0).GetErrorXlow(0) == 0.0
    events.x.setRange("r", 0, 1.65)
    frame, points = events.plotted(
        events.counted, command("Asymmetry", events.sign), command("CutRange", "r"),
        command("Cut", "x>0.55"))  # fmt: skip
    same(points, CHOSEN)
    assert frame.getObject(0).GetName() == "h_d_Asym[s]_CutRange[r]_Cut[x>0.55]"


def test_weighted_events_give_a_ratio_the_error_of_their_squared_weights() -> None:
    """An empty bin has a ratio that is not a number, which the frame's limits pass over."""
    events = Events()
    frame, points = events.plotted(events.weighted, command("Asymmetry", events.sign))
    same(points, WEIGHTED)
    assert frame.GetMaximum() == pytest.approx(1.081868871959955, rel=1e-14)
    _, points = events.plotted(events.weighted, command("Efficiency", events.kept))
    same(points, WEIGHTED_EFFICIENCY)


def test_an_efficiency_of_the_data_has_no_value_where_there_are_no_events() -> None:
    events = Events()
    frame, points = events.plotted(events.counted, command("Efficiency", events.kept))
    same(points, EFFICIENCY)
    assert frame.getObject(0).GetName() == "h_d_Eff[k]"
    assert frame.GetMaximum() == pytest.approx(1.05)


def test_a_kind_of_error_cannot_be_asked_for_with_an_asymmetry(capsys: Any) -> None:
    events = Events()
    frame = events.x.frame(command("Bins", 4))
    capsys.readouterr()
    events.counted.plotOn(frame, command("Asymmetry", events.sign), command("DataError", 1))
    assert frame.numItems() == 0
    assert capsys.readouterr().out == (
        "[#0] ERROR:InputArguments -- RooAbsData::plotOn(d) ERROR: argument DataError not "
        "allowed in this context\n[#0] ERROR:InputArguments -- RooAbsData::plotOn(d) ERROR: "
        "illegal combination of arguments and/or missing arguments\n"
    )


def every(curve: Any, count: int) -> list[tuple[float, float]]:
    """Some ``count`` of a curve's points, evenly apart, as the macro printed them."""
    step = max(1, curve.GetN() // count)
    return [(curve.GetPointX(i), curve.GetPointY(i)) for i in range(0, curve.GetN(), step)]


def test_the_asymmetry_of_a_density_is_a_curve_with_roofits_wings() -> None:
    dt = RooRealVar("dt", "dt", -20, 20)
    mix = RooCategory("mixState", "", {"mixed": -1, "unmixed": 1})
    tag = RooCategory("tagFlav", "", {"B0": 1, "B0bar": -1})
    tau, dm = RooRealVar("tau", "", 1.5), RooRealVar("dm", "", 0.5)
    wrong, change = RooRealVar("w", "", 0.2), RooRealVar("dw", "", 0.0)
    decay = RooBMixDecay("b", "", dt, mix, tag, tau, dm, wrong, change,
                         RooTruthModel("tm", "", dt), RooBMixDecay.DoubleSided)  # fmt: skip
    generator().SetSeed(5)
    data = decay.generate(RooArgSet([dt, mix, tag]), 500)
    edges = RooBinning(-10, 10)
    edges.addBoundary(0)
    edges.addBoundary(5)
    edges.addUniform(2, -9, -3)
    frame = dt.frame(command("Range", -10.0, 10.0))
    data.plotOn(frame, command("Binning", edges), command("Asymmetry", mix))
    decay.plotOn(frame, command("Asymmetry", mix))
    np.testing.assert_allclose(
        frame.getObject(0).GetY(),
        [1, -0.2, -0.034482759, 0.40807175, 0.47186147, -0.4], rtol=1e-7)  # fmt: skip
    np.testing.assert_allclose(
        every(frame.getObject(1), 6),
        [(-10.2002, 0), (-7, -0.56187401), (-3.6, -0.13632126), (-0.2, 0.5970025),
         (3.2, -0.017519713), (6.6, -0.59248786), (10, 0.17019731)],
        rtol=1e-7, atol=1e-9)  # fmt: skip
    assert frame.GetMaximum() == pytest.approx(1.0858328, rel=1e-7)


class Amplitudes:
    """rf704's two amplitudes in ``t`` and ``cosa``, one of them negative before nought."""

    def __init__(self) -> None:
        self.t, self.cosa = RooRealVar("t", "time", -1, 15), RooRealVar("cosa", "cos", -1, 1)
        shared = [self.t, RooRealVar("tau", "", 1.5), RooRealVar("dg", "", 0.3)]
        even = RooFormulaVar("coshG", "exp(-@0/ @1)*cosh(@0*@2/2)", shared)
        odd = RooFormulaVar("sinhG", "exp(-@0/ @1)*sinh(@0*@2/2)", shared)
        self.first = RooProduct("ampl1", "", [self._poly("p1", 0.5, 0.2, 0.2), even])
        self.second = RooProduct("ampl2", "", [self._poly("p2", 1, -0.2, 3), odd])
        self.pdf = RooRealSumPdf(
            "pdf", "pdf", [self.first, self.second],
            [RooRealVar("f1", "", 1, 0, 2), RooRealVar("f2", "", 0.5, 0, 2)])  # fmt: skip

    def _poly(self, name: str, *values: float) -> RooPolyVar:
        terms = [RooConstVar(f"{name}_{i}", "", one) for i, one in enumerate(values)]
        return RooPolyVar(name, "", self.cosa, terms, 0)

    def curves(self, var: RooRealVar, events: Any) -> list[Any]:
        """The whole density and each of its amplitudes over the events, on a frame of ``var``."""
        frame = var.frame()
        events.plotOn(frame)
        self.pdf.plotOn(frame)
        for one in (self.first, self.second):
            self.pdf.plotOn(frame, command("Components", one))
        return [frame.getObject(i) for i in range(4)]


def test_events_are_sampled_in_the_order_of_the_variables_asked_for() -> None:
    """``generate({t, cosa})`` and ``generate({cosa, t})`` share their random numbers out
    otherwise, and the plots count what each made."""
    made = Amplitudes()
    for order, first, counts in (
        ([made.t, made.cosa], (0.8829552747356502, 0.6992648468803964),
         [650, 654, 568, 532, 500, 473, 481, 443]),
        ([made.cosa, made.t], (0.48300954442311195, 0.5299702620255857),
         [689, 610, 586, 568, 517, 464, 485, 439]),
    ):  # fmt: skip
        generator().SetSeed(4357)
        data = made.pdf.generate(RooArgSet(order), 10000)
        assert (data.column("t")[0], data.column("cosa")[0]) == pytest.approx(first, rel=1e-14)
        frame = made.t.frame()
        data.plotOn(frame)
        assert frame.getObject(0).GetY()[:8].tolist() == counts


def test_the_components_of_a_sum_of_functions_are_projected_apart() -> None:
    """Each amplitude's curve is its own integral over the other variable, over the whole's."""
    made = Amplitudes()
    generator().SetSeed(4357)
    data = made.pdf.generate(RooArgSet([made.t, made.cosa]), 10000)
    for var, expected in (
        (made.t, [96.55252608241642, 76.82521850369724, 68.32925521754606]),
        (made.cosa, [80.01416686397611, 69.84732408332444, 10.166842780651674]),
    ):
        _, *curves = made.curves(var, data)
        assert [one.GetPointY(30) for one in curves] == pytest.approx(expected, rel=1e-12)


class Peak:
    """A peak on a wide background, a thousand events of them, and their fit."""

    def __init__(self) -> None:
        self.x, self.mean = RooRealVar("x", "x", -10, 10), RooRealVar("m", "m", 0, -10, 10)
        self.width, self.share = RooRealVar("s2", "", 6, 1, 50), RooRealVar("fr", "", 0.33, 0, 1)
        peak = RooGaussian("sig", "", self.x, self.mean, RooRealVar("s", "s", 2, 1, 50))
        wide = RooGaussian("bkg", "", self.x, RooConstVar("-1", "", -1), self.width)
        self.pdf = RooAddPdf("model", "", [peak, wide], self.share)
        generator().SetSeed(3)
        self.data = self.pdf.generate(self.x, 1000)
        self.fit = self.pdf.fitTo(self.data, command("Save"), command("PrintLevel", -1))

    def band(self, *how: Any) -> Any:
        frame = self.x.frame(command("Bins", 10))
        self.data.plotOn(frame)
        self.pdf.plotOn(frame, command("VisualizeError", self.fit, *how),
                        command("Components", "bkg"))  # fmt: skip
        return frame.getObject(1)


def test_an_error_band_of_some_components_is_of_those_alone() -> None:
    peak = Peak()
    band = peak.band(1)
    assert band.GetName() == "model_Norm[x]_Comp[bkg]_errorband_Comp[bkg]"
    # The band follows a fit, so it is ROOT's as far as the two minima agree.
    np.testing.assert_allclose(
        every(band, 6),
        [(-12.002, 0), (-2.5, 121.16742), (2, 106.66607), (12, 17.737909), (3.5, 69.304615),
         (-1.75, 90.485751), (-9.5, 29.996016)], rtol=1e-5, atol=1e-9)  # fmt: skip
    some = peak.band(RooArgSet([peak.mean, peak.share]), 2)
    np.testing.assert_allclose(
        [one for _, one in every(some, 6)],
        [0, 127.47521, 113.99569, 17.845485, 60.990443, 84.494606, 25.783663],
        rtol=1e-5, atol=1e-9)  # fmt: skip


def test_a_likelihood_shifted_to_nought_is_drawn_from_its_lowest_point() -> None:
    """``ShiftToZero``: but for its wings' feet, the curve is moved down by its least height."""
    peak = Peak()
    nll = peak.pdf.createNLL(peak.data)
    frame = peak.width.frame(command("Bins", 5), command("Range", 5.0, 7.0))
    nll.plotOn(frame, command("ShiftToZero"))
    nll.plotOn(frame)
    shifted, plain = frame.getObject(0), frame.getObject(1)
    assert frame.GetYaxis().GetTitle() == "Projection of RooEvaluatorWrapper"
    assert shifted.GetName() == "RooEvaluatorWrapper_Norm[s2]"
    least = float(np.min(plain.GetY()[1:-1]))
    assert least == pytest.approx(2769.734, abs=1e-3)
    np.testing.assert_allclose(shifted.GetY()[1:-1], plain.GetY()[1:-1] - least, atol=1e-9)
    assert (shifted.GetY()[0], shifted.GetY()[-1]) == (0, 0)


def test_a_curves_line_is_read_and_set_by_a_graphs_accessors() -> None:
    curve = RooCurve("c", "", [0, 1], [2, 3])
    assert (curve.GetLineColor(), curve.GetLineWidth(), curve.GetLineStyle()) == (600, 3, 1)
    curve.SetLineColor(632)
    curve.SetMarkerSize(0.5)
    assert curve.GetLineColor() == 632 and curve.GetMarkerSize() == 0.5
    assert curve.GetX().tolist() == [0, 1] and curve.GetY().tolist() == [2, 3]
