"""RooFit's objects written by themselves are the records ROOT 6.40.04 writes for the same ones.

``tests/data/roofit_write_objects.C`` made the donors: datasets of every kind, a fit result and
a frame in one file, and the workspaces HistFactory makes of two channels in the other. The same
objects are made here, written, and compared with ROOT's member by member.
"""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot import open_root
from xrdroot.cli.diff import Tolerance, compare
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.roofit import rng
from xrdroot.roofit.messages import service

DATA = Path(__file__).parent / "data"
OBJECTS = DATA / "roofit-write-objects-6.40.root"
HISTFACTORY = DATA / "roofit-write-histfactory-6.40.root"

#: How near a fitted number is to ROOT's. The fit takes the steps ROOT's does, but Minuit2's
#: compiled arithmetic and the C library's last bits are the machine's: its EDM and its errors,
#: second differences of a likelihood of a few hundred, carry that to about a part in 1e5.
FITTED = Tolerance(atol=1e-7, rtol=2e-5)


@pytest.fixture(autouse=True)
def _session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(rng, "_GENERATOR", [])
    monkeypatch.chdir(tmp_path)
    with contextmanager(fresh)(tmp_path):
        service().reset()
        ROOT.RooMsgService.instance().setGlobalKillBelow(ROOT.RooFit.WARNING)
        yield
        service().reset()


def datasets(x: Any) -> None:
    """The donor's plain, weighted and binned datasets, written to the current file."""
    w, c = ROOT.RooRealVar("w", "w", 1, 0, 5), ROOT.RooCategory("c", "c", {"a": 0, "b": 1})
    plain = ROOT.RooDataSet("plain", "plain title", [x, c])
    weighted = ROOT.RooDataSet("weighted", "weighted", [x, w], WeightVar="w")
    for at in range(3):
        x.setVal(at + 0.5)
        x.setError(0.1 * at)
        c.setIndex(at % 2)
        plain.add([x, c])
        weighted.add([x], 1 + at / 2.0)
    assert plain.Write() > 0 and weighted.Write() > 0  # before binning them reads their events
    x.removeError()
    x.setBins(4)
    ROOT.RooDataHist("binned", "binned title", [x], weighted).Write()
    both = ROOT.RooDataHist("both", "both", [x, c], plain)
    both.get(1)
    both.Write()


def fitted(x: Any) -> None:
    """The donor's fit result, and its frame: data, a curve."""
    m, s = ROOT.RooRealVar("m", "m", 5, 0, 10), ROOT.RooRealVar("s", "s", 2, 0.1, 10)
    width = ROOT.RooFormulaVar("width", "s*k", [s, ROOT.RooRealVar("k", "k", 1)])
    g = ROOT.RooGaussian("g", "g", x, m, width)
    data = g.generate({x}, 200)
    g.fitTo(data, Save=True, PrintLevel=-1).Write("fit")
    frame = x.frame(ROOT.RooFit.Title("frame"))
    data.plotOn(frame)
    g.plotOn(frame)
    frame.Write("frame")


def compared(donor: Path, written: str, keys: set[str], tolerance: Tolerance) -> list[str]:
    """How the objects of these names differ: ROOT's, then those written here."""
    with open_root(donor) as native, open_root(written) as made:
        found = list(compare(native, made, tolerance))
        assert keys <= set(made.keys())
    return [line for line in found if line.split(".")[0].split(":")[0] in keys]


def test_datasets_sets_fits_and_frames_are_the_records_root_writes() -> None:
    ROOT.RooRandom.randomGenerator().SetSeed(1)
    x = ROOT.RooRealVar("x", "x", 0, 10)
    with ROOT.TFile("ours.root", "RECREATE"):
        datasets(x)
        ROOT.RooArgSet(x, ROOT.RooRealVar("y", "y", 0, 40)).Write("set")
        ROOT.RooArgList(x, ROOT.RooRealVar("y", "y", 0, 40)).Write("list")
        fitted(x)
    exact = {"plain", "weighted", "binned", "both"}
    assert compared(OBJECTS, "ours.root", exact, Tolerance()) == []
    assert compared(OBJECTS, "ours.root", {"fit"}, FITTED) == []
    differing = compared(OBJECTS, "ours.root", {"frame"}, FITTED)
    #: An unnamed frame is named after its address, so only its name differs.
    assert [line.split(":")[0] for line in differing] == ["frame.TNamed.fName"]
    with open_root("ours.root") as made:
        assert {"set", "list"} <= set(made.keys())


def counts(name: str, first: float, second: float) -> Any:
    made = ROOT.TH1F(name, name, 2, 1, 2)
    made.SetBinContent(1, first)
    made.SetBinContent(2, second)
    made.SetDirectory(0)
    return made


def measurement(name: str) -> tuple[Any, Any, Any]:
    """A measurement, its channel of the donor's data, and that channel's signal."""
    factory = ROOT.RooStats.HistFactory
    meas, one = factory.Measurement(name, name), factory.Channel("one")
    meas.SetPOI("mu")
    meas.SetLumiRelErr(0.1)
    one.SetData(counts("data", 122, 112))
    signal = factory.Sample("signal")
    signal.AddNormFactor("mu", 1, 0, 3)
    return meas, one, signal


def channel() -> Any:
    """The donor's first: an overall systematic, and statistical errors constrained."""
    meas, one, signal = measurement("meas")
    one.SetStatErrorConfig(0.05, "Poisson")
    signal.SetHisto(counts("signal", 20, 10))
    signal.AddOverallSys("syst", 0.95, 1.05)
    flat = ROOT.RooStats.HistFactory.Sample("flat")
    flat.SetHisto(counts("flat", 100, 100))
    flat.ActivateStatError()
    one.AddSample(signal)
    one.AddSample(flat)
    meas.AddChannel(one)
    return meas


def pieces() -> Any:
    """The donor's second: a shape systematic, and gamma and log-normal constraints."""
    meas, one, signal = measurement("pieces")
    meas.AddGammaSyst("gamma", 0.1)
    meas.AddLogNormSyst("lognormal", 0.2)
    signal.SetHisto(counts("signal", 120, 110))
    signal.AddOverallSys("gamma", 0.9, 1.1)
    signal.AddOverallSys("lognormal", 0.8, 1.2)
    shape = ROOT.RooStats.HistFactory.HistoSys()
    shape.SetName("shape")
    shape.SetHistoLow(counts("low", 110, 115))
    shape.SetHistoHigh(counts("high", 130, 105))
    signal.AddHistoSys(shape)
    one.AddSample(signal)
    meas.AddChannel(one)
    return meas


@pytest.mark.parametrize(("make", "key"), [(channel, "combined"), (pieces, "pieces")])
def test_histfactorys_workspaces_are_the_records_root_writes(make: Any, key: str) -> None:
    """Every node, dataset, snapshot and ``ModelConfig``, in ROOT's order with ROOT's state."""
    made = ROOT.RooStats.HistFactory.MakeModelAndMeasurementFast(make())
    made.SetName(key)
    assert made.writeToFile("ours.root")
    assert compared(HISTFACTORY, "ours.root", {key}, Tolerance()) == []


def test_a_pave_or_shape_on_a_frame_is_written_as_the_pad_writes_one() -> None:
    """``paramOn``'s box, which is not placed in its pad until it is painted; text; an arrow."""
    x = ROOT.RooRealVar("x", "x", 0, 10)
    g = ROOT.RooGaussian("g", "g", x, ROOT.RooRealVar("m", "m", 5, 0, 10), ROOT.RooFit.RooConst(1))
    frame = x.frame(ROOT.RooFit.Name("marked"))
    g.paramOn(frame, ROOT.RooFit.Layout(0.55))
    for one in (ROOT.TText(2, 3, "Signal"), ROOT.TArrow(1, 2, 3, 4, 0.01, "|>")):
        frame.addObject(one)
    with ROOT.TFile("marked.root", "RECREATE"):
        frame.Write()
    with open_root("marked.root") as file:
        held = [one for one, _option in file["marked"]["_items"]]
    assert [one.classname for one in held] == ["TPaveText", "TText", "TArrow"]
    box = held[0].members["TPave"]
    assert [box["TBox"][name] for name in ("fX1", "fX2", "fY2")] == [0.55, 0.99, 0.95]
    assert [box[name] for name in ("fX1NDC", "fY1NDC", "fX2NDC", "fY2NDC", "fInit")] == [0] * 5
    text = held[1].members
    assert (text["TText"] if "TText" in text else text)["TNamed"]["fTitle"] == "Signal"


def test_what_has_no_layout_here_is_refused_by_name() -> None:
    x = ROOT.RooRealVar("x", "x", 0, 10)
    shape = ROOT.RooBreitWigner("b", "b", x, ROOT.RooRealVar("m", "m", 5), ROOT.RooFit.RooConst(1))
    with (
        ROOT.TFile("refused.root", "RECREATE"),
        pytest.raises(UnsupportedFeatureError, match="workspace class RooBreitWigner"),
    ):
        shape.Write()
