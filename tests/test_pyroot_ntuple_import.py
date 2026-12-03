"""A tree imported into an RNTuple as ROOT's importer lays it out, the projected fields it
makes of a tree's counted arrays, and a histogram of no range booked over one of them."""

from __future__ import annotations

import numpy as np
import pytest

import pyntuple
import xrdroot
import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.rntuple.writer import CollectionSpec, RecordSpec
from xrdroot.tree import Jagged

OFFSETS = np.array([0, 2, 2, 5])


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _tree(path: str = "tree.root") -> None:
    with xrdroot.create(path) as f:
        f["Events"] = {
            "run": np.array([1, 2, 3], np.int32),
            "Mu_pt": Jagged(np.arange(5, dtype=np.float32), OFFSETS),
            "Jet_id": Jagged(np.array([1, 0, 1, 1, 0], bool), OFFSETS),
        }


def test_a_tree_is_imported_as_plain_fields_and_collections_projected_by_their_names(
    capsys,
) -> None:
    _tree()
    importer = ROOT.Experimental.RNTupleImporter.Create("tree.root", "Events", "out.root")
    importer.SetConvertDotsInBranchNames(True)
    assert importer.GetWriteOptions().GetCompression() == 505
    importer.Import()
    assert capsys.readouterr().out == (
        "Importing 'run' [std::int32_t]\n"
        "Importing (projected) 'Jet_id' [ROOT::VecOps::RVec<bool>]\n"
        "Importing (projected) 'nJet_id' [ROOT::RNTupleCardinality<std::uint32_t>]\n"
        "Importing (projected) 'Mu_pt' [ROOT::VecOps::RVec<float>]\n"
        "Importing (projected) 'nMu_pt' [ROOT::RNTupleCardinality<std::uint32_t>]\n"
        "Done, wrote 0MB, 3 entries\n"
    )
    ntuple = pyntuple.open("out.root")
    assert ntuple.keys() == ["run", "_collection0", "_collection1", "Jet_id", "nJet_id",
                             "Mu_pt", "nMu_pt"]  # fmt: skip
    assert ntuple["Mu_pt"].array().tolist() == [[0.0, 1.0], [], [2.0, 3.0, 4.0]]
    assert ntuple["nMu_pt"].array().tolist() == [2, 0, 3]
    assert next(iter(ntuple["_collection0"].array())) == [{"Jet_id": True}, {"Jet_id": False}]
    reader = ROOT.RNTupleReader.Open("Events", "out.root")
    reader.PrintInfo()
    printed = capsys.readouterr().out
    lines = [line.split(": ")[1].strip(" *") for line in printed.splitlines() if ": " in line]
    assert lines[3:6] == ["_collection0", "_0", "Jet_id (bool)"]  # an untyped field: no type


def test_an_importer_appends_quietly_to_a_file_there_under_a_name_and_a_number_of_entries(
    capsys,
) -> None:
    _tree()
    with xrdroot.create("out.root") as f:
        f["other"] = {"x": np.zeros(2)}
    importer = ROOT.Experimental.RNTupleImporter.Create("tree.root", "Events", "out.root")
    importer.SetIsQuiet(True)
    importer.SetNTupleName("ntpl")
    importer.SetMaxEntries(2)
    importer.SetWriteOptions(ROOT.RNTupleWriteOptions())
    importer.Import()
    assert capsys.readouterr().out == ""
    assert sorted(key.name for key in xrdroot.open_root("out.root").all_keys()) == ["ntpl", "other"]
    assert pyntuple.open("out.root", "ntpl")["run"].array().tolist() == [1, 2]


def test_what_the_importer_does_not_lay_out_is_refused_in_a_sentence() -> None:
    with xrdroot.create("fixed.root") as f:
        f["Events"] = {"pair": np.zeros((3, 2))}
    importer = ROOT.Experimental.RNTupleImporter.Create("fixed.root", "Events", "out.root")
    with pytest.raises(xrdroot.UnsupportedFeatureError, match="the branch 'pair' is not imported"):
        importer.Import()
    with pytest.raises(xrdroot.UnsupportedFeatureError, match="give those rather than a TTree"):
        ROOT.Experimental.RNTupleImporter.Create("tree", "out.root")


def test_projected_fields_read_another_fields_columns_under_types_of_their_own() -> None:
    with xrdroot.create("p.root") as f:
        record = RecordSpec("", [("pt", "float")])
        ntuple = f.rntuple("n", {"run": "std::int32_t", "c": CollectionSpec("", record)})
        ntuple.project("pt", "ROOT::VecOps::RVec<float>", "c._0.pt")
        ntuple.project("n", "ROOT::RNTupleCardinality<std::uint32_t>", "c")
        ntuple.project("again", "std::int32_t", "run")
        for name, cxx, source, wanted in (
            ("run", "std::int32_t", "run", "already has a field called 'run'"),
            ("x", "float", "nowhere.at.all", "no field at 'nowhere.at.all'"),
            ("x", "ROOT::RNTupleCardinality<std::uint32_t>", "run", "must be a collection"),
            ("x", "std::vector<double>", "c._0.pt", "must be a field of double"),
            ("x", "float", "run", "must be a field of float"),
            ("x", "std::vector<std::int32_t>", "run", "is in no collection"),
        ):
            with pytest.raises(ValueError, match=wanted):
                ntuple.project(name, cxx, source)
        ntuple.extend({"run": np.array([7, 8], np.int32),
                       "c": {"pt": Jagged(np.arange(4, dtype=np.float32), [1, 2, 4])}})  # fmt: skip
        ntuple.extend({"run": [9], "c": [[{"pt": 5.0}]]})
    read = pyntuple.open("p.root")
    assert read["pt"].array().tolist() == [[1.0], [2.0, 3.0], [5.0]]
    assert read["n"].array().tolist() == [1, 2, 1] and read["again"].array().tolist() == [7, 8, 9]


@pytest.mark.parametrize(
    ("given", "wanted"),
    [
        ({"pt": [1.0]}, "a Jagged of every entry's items"),
        (
            {
                "pt": Jagged(np.zeros(2, np.float32), [0, 1, 2]),
                "eta": Jagged(np.zeros(2, np.float32), [0, 2, 2]),
            },
            "different numbers of items",
        ),
        ({}, "given no member's items"),
    ],
)
def test_a_collection_given_a_member_at_a_time_must_agree_on_its_items(given, wanted) -> None:
    with xrdroot.create("p.root") as f:
        record = RecordSpec("", [("pt", "float"), ("eta", "float")])
        ntuple = f.rntuple("n", {"c": CollectionSpec("", record)})
        with pytest.raises(ValueError, match=wanted):
            ntuple.extend({"c": given})


def test_a_record_given_a_member_at_a_time_needs_as_many_values_of_each() -> None:
    with xrdroot.create("p.root") as f:
        ntuple = f.rntuple("n", {"r": RecordSpec("R", [("a", "float"), ("b", "float")])})
        with pytest.raises(ValueError, match="different numbers of entries: \\[1, 2\\]"):
            ntuple.extend({"r": {"a": [1.0], "b": [1.0, 2.0]}})
        ntuple.extend({"r": {"a": [1.0, 2.0], "b": [3.0, 4.0]}})
        empty = f.rntuple("e", {"r": RecordSpec("E", [])})
        empty.extend({"r": {}})
        assert len(empty) == 0
    assert pyntuple.open("p.root", "n")["r"].array()[1] == {"a": 2.0, "b": 4.0}


def test_a_histogram_of_no_range_finds_it_from_the_first_values_as_roots_buffer_does() -> None:
    """``Histo1D({"h", "", 100, 0, 0}, "x")``: ROOT's ``TH1`` of no range keeps a buffer,
    finds good limits for its own bins from it, and grows for the values after."""
    with xrdroot.create("x.root") as f:
        f["t"] = {"x": np.concatenate([np.linspace(15.0, 843.0, 1000), [1200.0]])}
    frame = ROOT.RDataFrame("t", "x.root")
    made = frame.Histo1D(("h", "a title", 100, 0, 0), "x")
    axis = made.GetXaxis()
    assert (made.GetNbinsX(), axis.GetXmin(), axis.GetXmax()) == (100, 0.0, 1840.0)  # ROOT's
    assert (made.GetName(), made.GetTitle(), made.GetEntries()) == ("h", "a title", 1001.0)
    assert axis.GetTitle() == ""
    assert frame.Histo1D(("h", "", 10, 0, 1), "x").GetXaxis().GetXmax() == 1.0
    assert frame.Histo1D(("h", "", [0.0, 1.0, 2.0]), "x").GetNbinsX() == 2
    model = xrdroot.Histogram.book("m", (4, 0.0, 1.0))
    assert frame.Histo1D(model, "x").GetNbinsX() == 4
