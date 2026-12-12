"""The unfolding classes - ``TUnfold`` and its family, ``TSVDUnfold`` - against ROOT's own.

``tests/data/unfold_reference.C`` drives every class through its interface and prints each
histogram, graph, scheme and document they answer with; ``unfold_edges.C`` takes the rarer
paths, and prints what is complained of. The ``.txt`` of each is what ROOT 6.40.04, configured
with ``unfold=ON``, printed on arm64; the macros are run here and held to that line by line.
"""

from __future__ import annotations

import contextlib
import io
import pathlib
import re

import numpy as np
import pytest

from xrdroot import pyroot as ROOT
from xrdroot.cint import run
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.core import messages

DATA = pathlib.Path(__file__).parent / "data"

#: A number in a line of the output.
NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*(?:[eE][-+]?\d+)?|nan|inf)")

#: How far a number may be from ROOT's, as a part of the largest on its line. The results are
#: solutions of linear systems, which the inversion here and ROOT's sparse one round apart by
#: the systems' condition - up to some 1e6 - times the last place of a double.
CLOSE = 1e-9


def numbers(line: str) -> list[float]:
    """The numbers a line of the output holds."""
    return [float(found) for found in NUMBER.findall(line)]


@pytest.fixture(autouse=True)
def _as_the_session_was(monkeypatch):
    """The macros keep histograms out of directories and handle errors themselves."""
    monkeypatch.setattr(messages, "_ERROR_HANDLER", None)
    yield
    ROOT.TH1.AddDirectory(True)


@pytest.mark.parametrize(
    ("macro", "reference"),
    [("unfold_reference.C", "unfold-6.40.txt"), ("unfold_edges.C", "unfold-edges-6.40.txt")],
)
def test_the_unfolding_classes_answer_what_roots_do(macro, reference, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # the macros write files
    held = io.StringIO()
    with contextlib.redirect_stdout(held):
        run(DATA / macro)
    printed = held.getvalue().splitlines()
    expected = (DATA / reference).read_text(encoding="utf-8").splitlines()
    assert [NUMBER.sub("#", line) for line in printed] == [
        NUMBER.sub("#", line) for line in expected
    ]
    for ours, theirs in zip(printed, expected, strict=True):
        wanted = numbers(theirs)
        size = max(map(abs, wanted), default=0.0)
        assert numbers(ours) == pytest.approx(wanted, rel=0, abs=CLOSE * size), theirs


# - what ends a macro, and what is only made to be filled


def two_bins(name="response"):
    """A response of two truth bins into four, each its own two and a little over."""
    hist = ROOT.TH2D(name, name, 2, 0, 2, 4, 0, 4)
    for truth in (1, 2):
        for seen in range(1, 5):
            hist.SetBinContent(truth, seen, 7.0 if (seen + 1) // 2 == truth else 1.0)
    return hist


def unfolding():
    """A density unfolding of two bins that has been done."""
    made = ROOT.TUnfoldDensity(two_bins(), ROOT.TUnfold.kHistMapOutputHoriz)
    data = ROOT.TH1D("data", "data", 4, 0, 4)
    for at in range(1, 5):
        data.SetBinContent(at, 20.0 + at)
        data.SetBinError(at, 4.0)
    made.SetInput(data)
    made.DoUnfold(0.01)
    return made


def axis(*bins):
    """A node given one axis of these bins."""
    ROOT.TUnfoldBinning("node").AddAxis("t", *bins)


def unequal():
    """A decomposition whose truth has fewer bins than its data."""
    data, truth = ROOT.TH1D("d", "d", 3, 0, 3), ROOT.TH1D("t", "t", 2, 0, 2)
    ROOT.TSVDUnfold(data, data, truth, ROOT.TH2D("r", "r", 3, 0, 3, 3, 0, 3))


def two_axes(*place):
    node = ROOT.TUnfoldBinning("node")
    node.AddAxis("a", 2, 0.0, 2.0, False, False)
    node.AddAxis("b", 2, 0.0, 2.0, False, False)
    node.GetGlobalBinNumber(*place)


@pytest.mark.parametrize(
    ("wrong", "said"),
    [
        (lambda: axis(0, 0.0, 1.0, False, False), "number of bins 0 is not positive"),
        (lambda: axis(2, 1.0, 1.0, False, False), "xmin=1.000000 required to be smaller than"),
        (lambda: axis(2, [0.0, 2.0, 2.0], False, False), r"bins not in order x\[2\]=2.000000 <="),
        (lambda: ROOT.TUnfoldBinning("n", 3).AddAxis("t", 1, 0.0, 1.0, False, False),
         "node already has 3 bins without axis"),
        (lambda: ROOT.TUnfoldBinning("n", 3).GetGlobalBinNumber(1.0), "no axes are defined for"),
        (lambda: two_axes(1.0), "called with 1 argument for 2 dimensional distribution"),
        (lambda: two_axes(1.0, 1.0, 1.0), "called with 3 arguments for 2 dimensional"),
        (unequal, "All histograms must have equal dimension."),
        (lambda: unfolding().GetScanVariable(17), "mode 17 not implemented"),
    ],
)  # fmt: skip
def test_what_is_fatal_in_root_stops_the_macro(wrong, said):
    with pytest.raises(UnsupportedFeatureError, match=said):
        wrong()


def test_an_object_made_to_be_read_into_is_empty():
    for empty in (ROOT.TUnfold, ROOT.TUnfoldSys, ROOT.TUnfoldDensity, ROOT.TUnfoldIterativeEM):
        assert empty().ClassName() == empty.__name__


def test_correlations_of_bins_told_apart_by_nothing_are_warned_of(capfd):
    unfolding()._merged(np.ones((2, 2)), None)  # with the underflow and the overflow bin: four
    assert "Covariance matrix has rank 1 expect 4" in capfd.readouterr().err


def test_a_source_of_error_that_changes_nothing_is_not_added(capfd):
    made = unfolding()
    made.AddSysError(two_bins("same"), "same", ROOT.TUnfold.kHistMapOutputHoriz, 0)
    assert "source same has no influence and has not been added." in capfd.readouterr().err
    assert made.GetSysSources().GetSize() == 0


def test_one_condition_that_is_left_out_is_counted_as_one(capfd):
    response = two_bins()
    response.SetBinContent(0, 1, 1.0)  # something is seen of the underflow, not of the overflow
    ROOT.TUnfold(response, ROOT.TUnfold.kHistMapOutputHoriz, ROOT.TUnfold.kRegModeSize)
    assert "One regularisation condition has been skipped" in capfd.readouterr().err


def test_a_document_with_a_bin_of_no_width_is_refused(tmp_path, capfd):
    text = (
        "<?xml version='1.0'?><TUnfoldBinning><BinningNode name='a' factor='1'>"
        "<Axis name='t' lowEdge='1'><Bin width='0'/><Bin width='2'/></Axis>"
        "</BinningNode></TUnfoldBinning>"
    )
    parser = ROOT.TDOMParser()
    parser.ParseBuffer(text, len(text))
    with pytest.raises(UnsupportedFeatureError, match=r"bins not in order x\[1\]"):
        ROOT.TUnfoldBinningXML.ImportXML(parser.GetXMLDocument(), None)
    assert "bin withd can not be smaller than zero" in capfd.readouterr().err


def test_a_document_with_an_axis_of_no_bins_is_refused():
    text = (
        "<?xml version='1.0'?><TUnfoldBinning><BinningNode name='a' factor='1'>"
        "<Axis name='t' lowEdge='1'><Bin width='1' location='overflow'/></Axis>"
        "</BinningNode></TUnfoldBinning>"
    )
    parser = ROOT.TDOMParser()
    parser.ParseBuffer(text, len(text))
    with pytest.raises(UnsupportedFeatureError, match="number of bins 0 is not positive"):
        ROOT.TUnfoldBinningXML.ImportXML(parser.GetXMLDocument(), None)


def test_a_scheme_read_from_a_file_keeps_the_class_of_its_nodes(tmp_path):
    """The nodes of a ``TUnfoldBinningXML`` are of that class too, in a file as in memory."""
    tree = ROOT.TUnfoldBinningXML("tree")
    tree.AddBinning(ROOT.TUnfoldBinningXML("node")).AddAxis("t", 2, 0.0, 2.0, False, True)
    path = str(tmp_path / "binning.root")
    out = ROOT.TFile(path, "RECREATE")
    tree.Write()
    out.Close()
    read = ROOT.TFile(path).Get("tree")
    assert (read.ClassName(), read.GetChildNode().ClassName()) == ("TUnfoldBinningXML",) * 2
    assert read.GetChildNode().GetDistributionNumberOfBins() == 3
