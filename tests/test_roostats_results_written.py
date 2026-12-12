"""RooStats' results written to a file are the records ROOT writes: its donor's, made again."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from refmachine import roots
from xrdroot import open_root
from xrdroot.cli.diff import Tolerance, compare

#: What ``roostats_write_results.C`` wrote with ROOT 6.40.04.
DONOR = Path(__file__).parent / "data/roostats-write-results-6.40.root"


@pytest.fixture(autouse=True)
def elsewhere(tmp_path: Path, monkeypatch: Any) -> Iterator[None]:
    """A directory to write in, and no file left current."""
    monkeypatch.chdir(tmp_path)
    ROOT.gROOT.cd()
    yield
    ROOT.gROOT.cd()


def example(name: str, value: float, shift: float) -> Any:
    """The donor's test: five toys of the null, weighted, and three of the alternate."""
    stats = ROOT.RooStats
    made = stats.HypoTestResult(name)
    null, weights = [0.1, 0.4, 1.2, 2.5, 0.3 + shift], [1, 0.5, 2, 1, 1]
    alt = [1.1, 1.9 + shift, 2.8]
    made.SetNullDistribution(stats.SamplingDistribution("null", "null toys", null, weights, "q"))
    made.SetAltDistribution(stats.SamplingDistribution("alt", "alternate toys", alt, "q"))
    made.SetTestStatisticData(value)
    return made


def written() -> None:
    """Everything the donor's macro writes, into the current file."""
    stats = ROOT.RooStats
    mu, q = ROOT.RooRealVar("mu", "strength", 1, 0, 5), ROOT.RooRealVar("q", "q", 1.5, -10, 10)
    stats.SamplingDistribution("sampled", "sampled", [3, 1, 2], "x").Write()
    stats.HypoTestResult("bare", 0.05, 0.4).Write()
    toys = example("toys", 1.5, 0)
    toys.SetTitle("from toys")
    toys.SetAllTestStatisticsData(ROOT.RooArgList(q))
    info = ROOT.RooDataSet("info", "fits", ROOT.RooArgSet(mu))
    info.add(ROOT.RooArgSet(mu))
    toys.SetFitInfo(info)
    toys.SetBackgroundAsAlt(True)
    assert toys.Write() > 0
    scan = stats.HypoTestInverterResult("scan", mu, 0.95)
    scan.UseCLs()
    for i in range(4):
        each = stats.HypoTestResult("", 0.5 / (i + 1), 0.9 / (i + 1))
        each.SetBackgroundAsAlt(True)
        scan.Add(i + 0.5, each)
    last = example("last", 1.9, 0.25)
    last.SetBackgroundAsAlt(True)
    scan.Add(4.5, last)
    scan.UpperLimit()
    scan.Write()


def test_a_test_its_toys_and_a_scan_are_the_records_root_writes() -> None:
    with ROOT.TFile("ours.root", "RECREATE"):
        written()
    with open_root(DONOR) as native, open_root("ours.root") as made:
        assert set(made.keys()) == set(native.keys())
        assert [made.key(name).classname for name in ("sampled", "bare", "scan")] == [
            "RooStats::SamplingDistribution", "RooStats::HypoTestResult",
            "RooStats::HypoTestInverterResult"]  # fmt: skip
        assert list(compare(native, made, Tolerance())) == []


def test_a_scan_written_answers_the_same_when_it_is_read_back() -> None:
    with ROOT.TFile("ours.root", "RECREATE"):
        written()
    file = ROOT.TFile("ours.root")
    scan, donors = file.Get("scan"), ROOT.TFile(str(DONOR)).Get("scan")
    assert (scan.ArraySize(), scan.GetXValue(4)) == (5, 4.5)
    assert scan.UpperLimit() == roots(donors.UpperLimit())
    assert scan.GetResult(4).GetNullDistribution().GetSize() == 5
