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
        TSPlot("sp", "sp").MakeSPlot()
    with pytest.raises(UnsupportedFeatureError, match="needs a dataset and one density"):
        TSPlot("sp", "sp", object(), [], []).MakeSPlot()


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


def test_the_control_plots_hold_one_histogram_per_species(mixture):
    """Weights, an x variable and each density at every event, each per species."""
    for made in (mixture.GetSWeightsHists(), mixture.GetXvarHists(),
                 mixture.GetYvarHists(), mixture.GetYpdfHists()):  # fmt: skip
        assert len(made) == 2
        assert made[0].GetEntries() > 0
    assert mixture.GetSWeightsHists()[0].GetEntries() == mixture.GetNevents()
    assert mixture.GetSWeightsHist("sig").GetName() == "sWeight_sig"
    assert mixture.GetXvarHist(0) is mixture.GetXvarHists()[0]
    assert mixture.GetYvarHist("bkg") is mixture.GetYvarHists()[1]
    assert mixture.GetYpdfHist(0) is mixture.GetYpdfHists()[0]


def test_the_bin_count_is_set_and_a_refill_remakes_every_plot(mixture):
    mixture.SetNX(20)
    mixture.SetNY(10)
    assert (mixture.GetNX(), mixture.GetNY()) == (20, 10)
    mixture.RefillHist()
    assert mixture.GetXvarHist(0).GetNbinsX() == 20


def test_the_species_and_event_counts_can_be_declared_before_the_data(mixture):
    assert mixture.GetNspecies() == 2
    mixture.SetInitialNumbersOfSpecies([200, 300])
    assert mixture.GetInitialNumbersOfSpecies() == [200.0, 300.0]
    mixture.SetNEvents(500)
    assert mixture.GetNevents() == 500
    mixture.SetNSpecies(3)
    assert mixture.GetNspecies() == 3


def test_a_plot_with_initial_numbers_is_made_without_densities():
    """A macro that declares the yields first gets a plot with no weights until it is made."""
    plot = TSPlot("sp", "sPlot", species=None, initialNumbers=[10, 20])
    assert plot.GetInitialNumbersOfSpecies() == [10.0, 20.0]
    assert plot.IsValid() is False


def test_the_tree_a_macro_would_read_is_recorded_with_its_selection(mixture):
    mixture.SetTree("tree")
    mixture.SetTreeSelection("x > 0")
    assert (mixture.GetTreeName(), mixture.GetTreeSelection()) == ("tree", "x > 0")
    assert mixture.GetTreeExpression() == "x > 0"
    mixture.SetTreeExpression("x")
    assert mixture.GetTreeExpression() == "x"


def test_the_plot_is_a_root_object_and_answers_as_one(mixture):
    """Its base is TObject, so Class, IsA, Clone and the rest come with it."""
    assert mixture.Class().GetName() == "TSPlot"
    assert mixture.IsA().GetName() == "TSPlot"
    assert mixture.InheritsFrom("TObject") is True
    assert mixture.Clone("copy") is not None
    _ = mixture.Compare(mixture)


def test_a_plot_made_again_recomputes_the_same_weights(mixture):
    before = mixture.GetSWeights()
    assert mixture.MakeSPlot() is True
    assert mixture.GetSWeights() == before


def test_the_bins_a_control_plot_is_made_with_answer_as_a_histogram_does():
    from xrdroot.roostats.splot import Bins

    bins = Bins("h", "h", 4, 0.0, 4.0)
    assert bins.Fill(0.5) == 1
    bins.Fill(0.5, 2.0)
    bins.Fill(9.0)
    assert bins.GetBinContent(1) == 3.0
    assert bins.GetBinError(1) == pytest.approx(5 ** 0.5)
    assert bins.GetEntries() == 4.0
    assert (bins.GetNbinsX(), bins.GetName(), bins.GetTitle()) == (4, "h", "h")
    assert "4 bins" in repr(bins)
