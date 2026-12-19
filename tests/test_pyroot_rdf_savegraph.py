"""``SaveGraph``, against the drawings ROOT 6.40.04 makes of the same graphs."""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint.execute import run_source

#: ROOT's colour and shape of each kind of box.
LOOKS = {
    "result": ("#e47c7e", "box"),
    "run": ("#e6e5e6", "box"),
    "filter": ("#0f9d58", "hexagon"),
    "range": ("#9574b4", "diamond"),
    "define": ("#4285f4", "ellipse"),
    "data": ("#f4b400", "ellipse"),
}


def dot(*boxes: tuple[int, str, str], lines: str = "") -> str:
    """ROOT's drawing of these boxes - number, kind and label - and lines ``"0>1 1>2"``."""
    drawn = []
    for number, kind, label in boxes:
        colour, shape = LOOKS[kind]
        drawn.append(
            f'\t{number} [label="{label}", style="filled", fillcolor="{colour}", '
            f'shape="{shape}"];\n'
        )
    joined = [f"\t{line.replace('>', ' -> ')};\n" for line in lines.split()]
    return "digraph {\n" + "".join(drawn) + "".join(joined) + "}"


def labels(text: str) -> list[str]:
    """The labels alone, in the order drawn."""
    return [line.split('"')[1] for line in text.splitlines() if "label=" in line]


save = ROOT.RDF.SaveGraph


def test_a_result_is_drawn_back_to_the_data_and_to_a_file_when_named(tmp_path: Any) -> None:
    head = ROOT.RDataFrame(2)
    main = head.Define("d1", "1").Filter("d1 < 2", "main")
    mean = main.Define("d2", "1").Filter("d2 == 1").Mean("d2")
    boxes = (
        (5, "result", "Mean"),
        (3, "filter", "Filter"),
        (4, "define", r"Define\nd2"),
        (1, "filter", "main"),
        (2, "define", r"Define\nd1"),
        (0, "data", r"Empty source\nEntries: 2"),
    )
    expected = dot(*boxes, lines="3>5 4>3 1>4 2>1 0>2")
    assert save(mean) == save(head) == expected
    assert save(head, str(tmp_path / "g.dot")) == (tmp_path / "g.dot").read_text() == expected
    mean.GetValue()
    run = ((5, "run", r"Mean\n(already run)"), *boxes[1:])
    assert save(mean) == dot(*run, lines="3>5 4>3 1>4 2>1 0>2")


def test_a_graph_nothing_was_made_of_is_empty_and_a_range_is_a_diamond() -> None:
    head = ROOT.RDataFrame(5)
    assert save(head) == "digraph {\n}"
    ranged = head.Range(3)
    data = (0, "data", r"Empty source\nEntries: 5")
    assert save(ranged) == dot((1, "range", "Range"), data, lines="0>1")


def test_every_result_has_the_name_root_gives_it(capsys: Any) -> None:
    run_source(
        """
        void graph() {
            ROOT::RDataFrame d(6);
            auto x = d.Define("x", "rdfentry_ * 1.").Define("y", "x + 1");
            auto add = [](double a, double b) { return a + b; };
            auto h0 = x.Histo1D("x");
            auto h1 = x.Histo1D<double>("x");
            auto hw = x.Histo1D("x", "y");
            auto h3 = x.Histo3D({"h3", "t", 3, 0, 3, 3, 0, 3, 3, 0, 3}, "x", "y", "y");
            auto hn = x.HistoND({"hn", "t", 2, {3, 3}, {0., 0.}, {3., 3.}}, {"x", "y"});
            auto hs = x.HistoNSparseD({"hs", "t", 2, {3, 3}, {0., 0.}, {3., 3.}}, {"x", "y"});
            auto p2 = x.Profile2D({"p2", "t", 3, 0, 3, 3, 0, 3}, "x", "y", "y");
            auto bars = x.GraphAsymmErrors("x", "y", "x", "x", "x", "x");
            auto sum = x.Reduce(add, "x");
            auto filled = x.Fill<double>(TH1D("fm", "t", 3, 0, 3), {"x"});
            auto stats = x.Stats("x");
            auto taken = x.Take<double>("x");
            cout << ROOT::RDF::SaveGraph(d);
        }
        """,
        "graph.C",
    )
    assert labels(capsys.readouterr().out) == [
        r"TH1D\nx", r"Define\ny", r"Define\nx", r"Empty source\nEntries: 6", "Aggregate",
        r"TH1D\nfm", "Take", r"TH1D\nx", r"TH1D\nx_weighted_y", r"TH3D\nh3",
        r"THnT<double>\nhn", r"THnSparseT<TArrayD>\nhs", r"TProfile2D\np2", "GraphAsymmErrors",
        r"TStatistic\n",
    ]  # fmt: skip


def test_a_histogram_is_called_what_it_is_called_now() -> None:
    made = ROOT.RDataFrame(3).Histo1D(("h", "t", 3, 0, 3), "rdfentry_")
    made.SetName("renamed")
    assert labels(save(made))[0] == r"TH1D\nrenamed\n(already run)"


def test_a_helper_of_the_programs_own_says_its_name() -> None:
    class Helper:
        def GetResultPtr(self) -> int:
            return 1

        def Exec(self, slot: int, value: float) -> None:
            """Nothing to keep."""

        def GetActionName(self) -> str:
            return "Mine"

    booked = ROOT.RDataFrame(3).Book(Helper(), ["rdfentry_"])
    assert labels(save(booked))[0] == "Mine"


def test_an_object_filled_is_its_class_and_its_name() -> None:
    target = ROOT.TEfficiency("eff", "", 2, 0, 2)
    frame = ROOT.RDataFrame(2).Define("good", "rdfentry_ > 0").Define("x", "1.")
    assert labels(save(frame.Fill(target, ["good", "x"])))[0] == r"TEfficiency\neff"
    numbers = ROOT.TStatistic("numbers")
    assert labels(save(frame.Fill(numbers, ["x"])))[0] == r"TStatistic\nnumbers"


def test_the_data_is_called_what_root_calls_its_data_source(tmp_path: Any) -> None:
    target = str(tmp_path / "t.root")
    head = ROOT.RDataFrame(3)
    written = head.Define("x", "1.").Snapshot("t", target, ["x"])
    assert save(written) == dot((0, "data", "TTreeDS"))
    assert labels(save(head)) == [
        r"Snapshot\n(already run)", r"Define\nx", r"Empty source\nEntries: 3"
    ]  # fmt: skip
    options = ROOT.RDF.RSnapshotOptions()
    options.fOutputFormat = ROOT.RDF.ESnapshotOutputFormat.kRNTuple
    tuples = str(tmp_path / "n.root")
    ROOT.RDataFrame(3).Define("x", "1.").Snapshot("n", tuples, ["x"], options)
    (tmp_path / "a.csv").write_text("a,b\n1,2\n")
    sources = {
        "TTreeDS": ROOT.RDataFrame("t", target),
        "RNTupleDS": ROOT.RDataFrame("n", tuples),
        "RCsv": ROOT.RDF.FromCSV(str(tmp_path / "a.csv")),
        "RVecDS": ROOT.RDF.FromNumpy({"a": np.arange(3)}),
        "TrivialDS": ROOT.RDF.MakeTrivialDataFrame(3),
    }
    for label, frame in sources.items():
        counted = frame.Count()
        assert labels(save(counted)) == ["Count", label]
        described = str(frame.Describe().AsString()).splitlines()[0]
        tree = f"Dataframe from TChain t in file {target}"
        assert described == (tree if label == "TTreeDS" else f"Dataframe from datasource {label}")


def test_several_files_of_one_ntuple_are_its_data_source_too(tmp_path: Any) -> None:
    options = ROOT.RDF.RSnapshotOptions()
    options.fOutputFormat = ROOT.RDF.ESnapshotOutputFormat.kRNTuple
    files = [str(tmp_path / f"{n}.root") for n in "ab"]
    for each in files:
        ROOT.RDataFrame(3).Define("x", "1.").Snapshot("n", each, ["x"], options)
    joined = ROOT.RDataFrame("n", files).Count()
    assert labels(save(joined)) == ["Count", "RNTupleDS"]


def test_a_graph_with_varied_results_is_refused() -> None:
    head = ROOT.RDataFrame(3)
    frame = head.Define("x", "1.").Vary("x", "ROOT::RVecD{x - 1, x + 1}", 2)
    varied = ROOT.RDF.Experimental.VariationsFor(frame.Histo1D("x"))
    with pytest.raises(UnsupportedFeatureError, match="before asking for the variations"):
        save(head)
    assert varied


def test_a_programs_own_helper_is_drawn_as_root_draws_a_custom_action() -> None:
    """ROOT labels the action it makes of a helper a ``Fill`` is given - not a ROOT object -
    with the name of its custom action, whatever the helper is called."""

    class Helper:
        def Fill(self, x: float) -> None:
            pass

        def Reset(self) -> None:
            pass

    frame = ROOT.RDataFrame(2).Define("x", "1.")
    assert labels(save(frame.Fill(Helper(), ["x"]))) == [
        "Fill custom object", r"Define\nx", r"Empty source\nEntries: 2"
    ]  # fmt: skip
