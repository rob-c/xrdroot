"""TSPlot: the sWeights that tell a mixture's events apart by the species' shapes."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.roostats.splot import TSPlot


@pytest.fixture()
def mixture():
    """A signal and a background density over one observable, and a dataset drawn from them."""
    x = ROOT.RooRealVar("x", "x", 0, 10)
    peak = ROOT.RooGaussian("sig", "sig", x, ROOT.RooRealVar("mu", "mu", 2.0),
                            ROOT.RooRealVar("sigma", "sigma", 0.5))  # fmt: skip
    flat = ROOT.RooGaussian("bkg", "bkg", x, ROOT.RooRealVar("mb", "mb", 6.0),
                            ROOT.RooRealVar("sb", "sb", 1.0))  # fmt: skip
    drawn = np.concatenate([np.random.default_rng(1).normal(2.0, 0.5, 200),
                            np.random.default_rng(2).normal(6.0, 1.0, 300)])  # fmt: skip
    return TSPlot("sp", "sPlot", ROOT.RooDataSet.from_numpy({"x": drawn}, [x]),
                  [peak, flat], ["sig", "bkg"])


def test_the_weights_give_back_the_yields_the_dataset_was_drawn_with(mixture):
    """200 signal events and 300 background ones come back as about those numbers."""
    assert mixture.GetNEvents() == 500
    assert mixture.GetNSpecies() == 2
    assert mixture.GetYieldFromSWeight("sig") == pytest.approx(200, abs=5)
    assert mixture.GetYieldFromSWeight("bkg") == pytest.approx(300, abs=5)
    assert mixture.GetYieldFromSWeight(0) == pytest.approx(200, abs=5)


def test_a_signal_event_weighs_one_and_a_background_event_weighs_nothing(mixture):
    """A weight says how much of the event belongs to that species."""
    weights = mixture.GetSWeights()
    assert len(weights) == 500 and len(weights[0]) == 2
    #: An event in the signal peak is nearly all signal, one in the background nearly none;
    #: where the two densities overlap the weight is in between, which is the point of it.
    assert np.mean([row[0] for row in weights[:200]]) > 0.9
    assert np.mean([row[0] for row in weights[200:]]) < 0.1
    assert sum(row[0] for row in weights) == pytest.approx(200, abs=5)


def test_a_weight_is_answered_by_species_name_or_by_its_place(mixture):
    assert mixture.GetSWeight(0, "sig") == mixture.GetSWeight(0, 0)
    assert mixture.GetSWeight(0, "sig") != mixture.GetSWeight(0, "bkg")
    assert mixture.GetSpecies() == ["sig", "bkg"]
    assert (mixture.GetName(), mixture.GetTitle()) == ("sp", "sPlot")
    assert "500 events" in repr(mixture)


def test_the_yield_error_and_the_weight_error_are_the_weights_own(mixture):
    assert mixture.GetYieldError("sig") > 0
    assert mixture.GetSWeightError(0, "sig") == 0.0
    assert mixture.IsValid() is True


def test_the_summary_prints_one_line_per_species(mixture, capsys):
    mixture.Print()
    printed = capsys.readouterr().out
    assert "sig yield" in printed and "bkg yield" in printed


def test_a_plot_without_a_dataset_or_a_density_says_what_it_needs():
    with pytest.raises(UnsupportedFeatureError, match="needs a dataset and one density"):
        TSPlot("sp", "sp")
    with pytest.raises(UnsupportedFeatureError, match="needs a dataset and one density"):
        TSPlot("sp", "sp", object(), [], [])


def test_two_species_of_the_same_shape_cannot_be_told_apart():
    """The overlap matrix is singular, and a weight would be a division by nothing."""
    x = ROOT.RooRealVar("x", "x", 0, 10)
    one = ROOT.RooGaussian("a", "a", x, ROOT.RooRealVar("m1", "m1", 2.0),
                           ROOT.RooRealVar("s1", "s1", 0.5))  # fmt: skip
    two = ROOT.RooGaussian("b", "b", x, ROOT.RooRealVar("m2", "m2", 2.0),
                           ROOT.RooRealVar("s2", "s2", 0.5))  # fmt: skip
    data = ROOT.RooDataSet.from_numpy({"x": np.array([1.0, 2.0, 3.0])}, [x])
    with pytest.raises(UnsupportedFeatureError, match="the same shape"):
        TSPlot("sp", "sp", data, [one, two], ["a", "b"])


def test_the_class_is_in_the_roostats_namespace():
    assert ROOT.RooStats.TSPlot is TSPlot
