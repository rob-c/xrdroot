"""``TSPlot``: a species' events told from another's by the densities each has."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pyroot import splots

#: ROOT 6.40.04's answers for ``toys``.
ESTIMATES = [46.101487, 153.915333, 46.654883, 153.344976, 40.393296, 159.606154]
SUMS = [46.145403, 153.935571, 46.867313, 153.279605, 40.458672, 159.619559]
WEIGHTS = [-0.14007097323327392, 1.1403263231526437, 0.68548741642349309,
           0.31574185206843641, -0.2118318545202148, 1.2119219942164354]  # fmt: skip
MEANS = (1.1660005216491875, -0.0082112378919910103)

#: How near ROOT the fits come: Minuit stops within this of the minimum on any machine.
FIT = 1e-6


def density(x: float, mean: float, width: float) -> float:
    return math.exp(-0.5 * ((x - mean) / width) ** 2) / width


def toys() -> Any:
    """Two hundred events, one in four of them of the first species, on no random stream: ``c``
    is the control variable, and the species differ in the means of ``x`` and ``y``."""
    tree = ROOT.TTree("toys", "toys")
    names = ("c", "x", "y", "x0", "y0", "x1", "y1")
    cells = {name: np.zeros(1) for name in names}
    for name, cell in cells.items():
        tree.Branch(name, cell, f"{name}/D")
    for i in range(200):
        first = i % 4 == 0
        x = (1.0 if first else -1.0) + math.sin(1.7 * i)
        y = (0.5 if first else -0.5) + math.cos(2.3 * i)
        row = (math.sin(0.4 * i) + first, x, y, density(x, 1, 1), density(y, 0.5, 0.8),
               density(x, -1, 1), density(y, -0.5, 0.8))  # fmt: skip
        for cell, value in zip(cells.values(), row, strict=True):
            cell[0] = value
        tree.Fill()
    return tree


def plotted(option: str = "Q") -> Any:
    made = ROOT.TSPlot(1, 2, 200, 2, toys())
    made.SetTreeSelection("c:x:y:x0:y0:x1:y1")
    made.SetInitialNumbersOfSpecies([60, 140])
    made.MakeSPlot(option)
    return made


@pytest.fixture(autouse=True)
def tidy() -> Any:
    """No histogram of one test left for the next to make again."""
    yield
    ROOT.gDirectory.Clear()


def test_the_numbers_of_events_are_said_for_each_fit(capfd: Any) -> None:
    """ROOT's numbers: with both variables, without ``x`` and without ``y``."""
    plotted("v")
    said = capfd.readouterr().out.splitlines()
    species = [f"estimated #of events in species {species}" for species in (0, 1)]
    assert [line.split(" = ")[0] for line in said] == [*species, ""] * 3
    assert [float(line.split(" = ")[1]) for line in said if line] == pytest.approx(ESTIMATES)


def test_at_length_the_fits_print_as_minuit_does_and_the_weights_sums_follow(capfd: Any) -> None:
    plotted("VV")
    said = capfd.readouterr().out
    assert said.count(" **MIGRAD") == 3 and " **    6 **MIGRAD" in said
    sums = [float(line.split("=")[1]) for line in said.splitlines() if line.startswith("checking")]
    assert sums == pytest.approx(SUMS, rel=1e-4)


def test_the_weights_are_a_matrix_or_the_first_fits_as_an_array() -> None:
    made = plotted()
    matrix, array = ROOT.TMatrixD(), np.zeros(400)
    made.GetSWeights(matrix)
    made.GetSWeights(array)
    assert (matrix.GetNrows(), matrix.GetNcols()) == (200, 6)
    assert [matrix[3, at] for at in range(6)] == pytest.approx(WEIGHTS, rel=FIT)
    assert array.tolist() == np.asarray(matrix)[:, :2].ravel().tolist()


def test_every_variable_has_its_histograms_by_roots_names() -> None:
    made = plotted()
    for held, names in (
        (made.GetXvarHists(), ["x0"]),
        (made.GetYvarHists(), ["y0", "y1"]),
        (made.GetYpdfHists(), ["pdf_species0_y0", "pdf_species0_y1", "pdf_species1_y0",
                               "pdf_species1_y1"]),
        (made.GetSWeightsHists(), ["x0_species0", "x0_species1", "y0_species0", "y0_species1",
                                   "y1_species0", "y1_species1"]),
    ):  # fmt: skip
        assert [h.GetName() for h in held] == names
    assert (made.GetXvarHist(0).GetNbinsX(), made.GetSWeightsHist(0, 1).GetNbinsX()) == (100, 50)
    assert made.GetYvarHist(1).GetName() == "y1"
    assert made.GetYpdfHist(1, 0).GetName() == "pdf_species0_y1"
    assert made.GetSWeightsHist(-1, 1, 0).GetName() == "y0_species1"


def test_the_weighted_histograms_have_the_weights_sum_and_mean() -> None:
    """The control variable's mean for each species: ROOT's."""
    made = plotted()
    first, second = made.GetSWeightsHist(0, 0), made.GetSWeightsHist(0, 1)
    assert (first.GetMean(), second.GetMean()) == pytest.approx(MEANS, rel=1e-5)
    assert first.GetBinError(20) > 0 and first.GetEntries() == 200


def test_another_binning_makes_the_histograms_anew_and_the_same_keeps_them() -> None:
    made = plotted()
    made.FillSWeightsHists(20)
    kept = made.GetSWeightsHist(0, 0)
    made.FillSWeightsHists(20)
    assert made.GetSWeightsHist(0, 0) is kept and kept.GetNbinsX() == 20
    made.FillSWeightsHists(10)
    assert made.GetSWeightsHist(0, 0).GetNbinsX() == 10
    assert ROOT.gDirectory.Get("x0_species0") is made.GetSWeightsHist(0, 0)


def test_one_histogram_is_made_again_over_a_range_of_its_own() -> None:
    made = plotted()
    for fill in (made.FillXvarHists, made.FillYvarHists, made.FillYpdfHists):
        fill()
    made.FillSWeightsHists()
    for kind, at, species in ((1, 0, -1), (2, 1, -1), (3, 1, 0), (4, 0, 1), (5, 1, 0)):
        made.RefillHist(kind, at, 7, -0.5, 0.5, species)
    found = [ROOT.gDirectory.Get(name) for name in
             ("x0", "y1", "pdf_species0_y1", "x0_species1", "y1_species0")]  # fmt: skip
    assert [h.GetNbinsX() for h in found] == [7] * 5
    assert [h.GetXaxis().GetXmin() for h in found] == [-0.5] * 5
    assert found[4] is made.GetSWeightsHist(-1, 0, 1)
    weights = np.zeros(400)
    made.GetSWeights(weights)  # a discriminating variable's, by the fit with all of them
    inside = found[4].Integral(0, 8)
    assert inside == pytest.approx(weights[::2].sum())


def test_a_histogram_not_made_yet_is_made_by_refilling_it(capfd: Any) -> None:
    made = plotted()
    made.RefillHist(1, 0, 7, 0, 1)
    assert ROOT.gDirectory.Get("x0").GetNbinsX() == 7
    made.RefillHist(6, 0, 7, 0, 1)
    assert capfd.readouterr().err == (
        "Error in <TSPlot::RefillHist>: type must lie between 1 and 5\n")  # fmt: skip


def test_a_selection_keeps_rows_of_the_entries_there_were_to_be() -> None:
    made = ROOT.TSPlot()
    made.SetNX(1)
    made.SetNY(2)
    made.SetNSpecies(2)
    made.SetNEvents(100)
    made.SetTree(toys())
    made.SetTreeSelection("", "c>0", 20)  # the tree's first seven leaves
    read = np.array([math.sin(0.4 * i) + (i % 4 == 0) for i in range(20, 120)])
    assert (made.GetNevents(), made.GetNspecies()) == ((read > 0).sum(), 2)
    assert [str(one) for one in (made.GetTreeName(), made.GetTreeSelection(),
                                 made.GetTreeExpression())] == ["toys", "c>0", ""]  # fmt: skip
    assert made.GetXvarHist(0).GetXaxis().GetXmax() == read.max()


def test_what_is_not_there_yet_is_said(capfd: Any) -> None:
    ROOT.TSPlot(0, 1, 3, 1, None).MakeSPlot()
    empty = ROOT.TSPlot()
    empty.FillSWeightsHists()
    assert empty.GetTreeName() is None
    assert capfd.readouterr().err == (
        "Error in <TSPlot::MakeSPlot>: Initial numbers of events in species have not been set\n"
        "Error in <TSPlot::GetSWeightsHists>: SWeights were not computed\n")  # fmt: skip


def test_no_events_leave_the_numbers_themselves_as_the_likelihood() -> None:
    assert splots._minus_two_log([1.0, 2.0], np.zeros((0, 2))) == 6.0


def test_a_browser_is_given_the_histograms_and_the_weights() -> None:
    made = plotted()
    made.FillXvarHists()
    shown: list[str] = []

    class Browser:
        def Add(self, _obj: Any, name: str) -> None:
            shown.append(name)

    made.Browse(Browser())
    assert made.IsFolder() and shown == ["x0", "sWeights"]
