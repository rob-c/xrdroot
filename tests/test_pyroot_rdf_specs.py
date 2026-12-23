"""A dataset specified sample by sample: ROOT's ``RSample``, ``RDatasetSpec`` and ``FromSpec``.

The values asserted are those of ROOT 6.40.04 for the same samples - a macro run on the
oracle made three files of nine entries, two samples with metadata and a per-sample column
for each thing ``rdfsampleinfo_`` gives - and the refusals are ROOT's exceptions, word
for word.
"""

from __future__ import annotations

import json
import os

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.cppstd.containers import std
from xrdroot.cppstd.objects import Pair
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.rdf.experimental import MISMATCH, NO_SAMPLES, SEVERAL_NTUPLES
from xrdroot.rdf.sources import holds_ntuple

RDatasetSpec = ROOT.RDF.Experimental.RDatasetSpec
RSample = ROOT.RDF.Experimental.RSample
RMetaData = ROOT.RDF.Experimental.RMetaData


@pytest.fixture
def files(tmp_path, monkeypatch):
    """Three files of nine entries between them, named as a program in their folder names
    them: ``sp0.root`` and ``sp00.root`` of a tree ``t``, ``sp1.root`` of a tree ``u``."""
    monkeypatch.chdir(tmp_path)
    for name, tree, values in [("sp0.root", "t", [0, 1]), ("sp00.root", "t", [2, 3, 4]),
                               ("sp1.root", "u", [5, 6, 7, 8])]:  # fmt: skip
        with xrdroot.create(name) as out:
            out[tree] = {"x": np.asarray(values, dtype=np.uint64)}
    return tmp_path


def _metadata(**values):
    made = RMetaData()
    for key, value in values.items():
        made.Add(key, value)
    return made


def _two_samples():
    spec = RDatasetSpec()
    spec.AddSample(("first", "t", ["sp0.root", "sp00.root"], _metadata(lumi=1.5, n=3, tag="sim")))
    spec.AddSample(("second", "u", "sp1.root", _metadata(lumi=0.5, n=4, tag="data")))
    return spec


def _taken(frame, column):
    found = list(frame.Take(column).GetValue())
    frame.close()
    return found


def test_a_sample_is_made_as_each_of_roots_constructors_makes_it(files):
    meta = _metadata(lumi=2.0)
    one = RSample("a", "t", "sp0.root")
    several = RSample("b", "t", ["sp0.root", "sp00.root"], meta)
    pairs = RSample("c", [("u", "sp1.root"), ("t", "sp0.root")])
    each = RSample("d", ["t", "u"], ["sp0.root", "sp1.root"], meta)
    assert (one.GetSampleName(), one.GetTreeNames(), one.GetFileNameGlobs()) == (
        "a", ["t"], ["sp0.root"])  # fmt: skip
    assert (several.GetTreeNames(), several.GetFileNameGlobs()) == (
        ["t", "t"], ["sp0.root", "sp00.root"])  # fmt: skip
    assert (pairs.GetTreeNames(), pairs.GetFileNameGlobs()) == (
        ["u", "t"], ["sp1.root", "sp0.root"])  # fmt: skip
    assert (each.GetTreeNames(), each.GetFileNameGlobs()) == (
        ["t", "u"], ["sp0.root", "sp1.root"])  # fmt: skip
    assert several.GetMetaData() is meta and each.GetMetaData().GetD("lumi") == 2.0
    assert isinstance(one.GetMetaData(), RMetaData) and one.GetSampleId() == 0
    with_meta = RSample("e", [("t", "sp0.root")], meta)
    assert with_meta.GetMetaData() is meta and with_meta.GetFileNameGlobs() == ["sp0.root"]
    assert RSample("f", ["t"], []).GetTreeNames() == []  # one name for no file at all


def test_a_sample_takes_the_strings_vectors_and_pairs_of_a_cxx_program(files):
    """A translated program's ``std::string`` is not Python's ``str``, nor its vector a list."""
    names = std.vector["std::string"](["sp0.root", "sp00.root"])
    given = RSample(std.string("a"), std.string("t"), names)
    assert (given.GetSampleName(), given.GetTreeNames()) == ("a", ["t", "t"])
    assert given.GetFileNameGlobs() == ["sp0.root", "sp00.root"]
    pair = std.pair["std::string", "std::string"]("u", "sp1.root")
    assert RSample("b", [pair]).GetFileNameGlobs() == ["sp1.root"]
    assert RSample("c", std.string("t"), std.string("sp0.root")).GetTreeNames() == ["t"]


def test_tree_names_are_one_for_every_file_or_one_each():
    for trees, globs in [(["t", "u"], ["a", "b", "c"]), ([], ["a"]), (["t", "u"], [])]:
        with pytest.raises(RuntimeError) as told:
            RSample("s", trees, globs)
        assert str(told.value) == MISMATCH
    with pytest.raises(RuntimeError) as told:
        RDatasetSpec().WithGlobalFriends(["t", "u"], ["a", "b", "c"], "z")
    assert str(told.value) == MISMATCH == "Mismatch between number of trees and file globs."


def test_a_samples_glob_names_the_files_it_matches_in_a_chains_order(files):
    """ROOT adds each glob to a ``TChain`` and keeps the names that gives: the files in
    their order, the tree's name once for each. The oracle's sample of ``sp0*.root`` names
    its two files in full, by the folder it ran in, and ``sp1.root`` as it was written."""
    here = os.getcwd()
    sample = RSample("a", "t", "sp0*.root")
    assert sample.GetTreeNames() == ["t", "t"]
    assert sample.GetFileNameGlobs() == [f"{here}/sp0.root", f"{here}/sp00.root"]
    spec = RDatasetSpec().AddSample(("a", "t", "sp0*.root")).AddSample(("b", "u", "sp1.root"))
    assert spec.GetTreeNames() == ["t", "t", "u"]
    assert spec.GetFileNameGlobs() == [f"{here}/sp0.root", f"{here}/sp00.root", "sp1.root"]
    frame = ROOT.RDataFrame(spec).DefinePerSample("where", "rdfsampleinfo_.AsString()")
    where = frame.Take("where")
    assert list(frame.Take("x").GetValue()) == list(range(9))
    assert list(where.GetValue()) == (
        [f"{here}/sp0.root/t"] * 2 + [f"{here}/sp00.root/t"] * 3 + ["sp1.root/u"] * 4
    )
    frame.close()


def test_a_spec_numbers_copies_of_its_samples_and_gives_them_up(files):
    sample = RSample("a", "t", "sp0.root")
    spec = RDatasetSpec().AddSample(("first", "u", "sp1.root")).AddSample(sample)
    kept = spec.GetSamples()
    assert [each.GetSampleId() for each in kept] == [0, 1] and sample.GetSampleId() == 0
    assert kept[1] is not sample and kept[1] == sample and kept[0] != sample
    assert len({kept[1], sample}) == 1 and sample != "a"
    assert (spec.GetEntryRangeBegin(), spec.GetEntryRangeEnd()) == (0, 2**63 - 1)
    moved = ROOT.Internal.RDF.MoveOutSamples(spec)
    assert moved == kept and spec.GetSamples() == [] and spec.GetSampleNames() == []


def test_a_per_sample_string_reads_the_samples_name_and_its_metadata(files):
    """ROOT compiles the string as the body of a function of ``rdfslot_`` and
    ``rdfsampleinfo_``; the values are the oracle's for these samples."""
    frame = ROOT.RDataFrame(_two_samples())
    expected = {
        "lumi": ('rdfsampleinfo_.GetD("lumi")', [1.5] * 5 + [0.5] * 4),
        "n": ('rdfsampleinfo_.GetI("n")', [3] * 5 + [4] * 4),
        "tag": ('rdfsampleinfo_.GetS("tag")', ["sim"] * 5 + ["data"] * 4),
        "name": ("rdfsampleinfo_.GetSampleName()", ["first"] * 5 + ["second"] * 4),
        "id": ("rdfsampleinfo_.GetSampleId()", [0] * 5 + [1] * 4),
        "where": ("rdfsampleinfo_.AsString()",
                  ["sp0.root/t"] * 2 + ["sp00.root/t"] * 3 + ["sp1.root/u"] * 4),
        "count": ("rdfsampleinfo_.NEntries()", [2, 2, 3, 3, 3, 4, 4, 4, 4]),
        "slot": ("rdfslot_ + 1", [1] * 9),
        "big": ('return rdfsampleinfo_.GetD("lumi") > 1;', [True] * 5 + [False] * 4),
    }  # fmt: skip
    booked = {}
    for column, (text, _) in expected.items():
        frame = frame.DefinePerSample(column, text)
        booked[column] = frame.Take(column)
    found = {column: list(result.GetValue()) for column, result in booked.items()}
    assert found == {column: values for column, (_, values) in expected.items()}
    frame.close()


def test_a_per_sample_string_may_come_as_a_cxx_string_and_give_one(files):
    declared = ROOT.gInterpreter.Declare(
        "std::string spec_tag(unsigned int, const ROOT::RDF::RSampleInfo &id) {"
        ' return id.GetS("tag"); }'
    )
    assert declared
    frame = ROOT.RDataFrame(_two_samples())
    text = std.string('rdfsampleinfo_.GetD("lumi") * 2')
    assert _taken(frame.DefinePerSample("twice", text), "twice") == [3.0] * 5 + [1.0] * 4

    def tag(slot, sample):
        return std.string(sample.GetS("tag") + str(slot))

    tag.__module__ = "__cint__"  # a macro's function, whose string is C++'s
    tagged = ROOT.RDataFrame(_two_samples()).DefinePerSample("tag", tag)
    assert _taken(tagged, "tag") == ["sim0"] * 5 + ["data0"] * 4
    named = ROOT.RDataFrame(_two_samples()).DefinePerSample("tag", ROOT.spec_tag)
    assert _taken(named, "tag") == ["sim"] * 5 + ["data"] * 4


def test_a_cxx_function_reads_its_samples_entries_as_a_pair(files):
    """ROOT's ``dataframe_definepersample.cxx`` compares ``id.EntryRange()`` with a
    ``std::make_pair``; two samples are the same when they are of the same file and tree."""
    seen = []

    def first(slot, sample):
        seen.append(sample)
        return sample.EntryRange() == Pair(0, 2)  # what a translated std::make_pair is

    first.__module__ = "__cint__"
    frame = ROOT.RDataFrame("t", ["sp0.root", "sp00.root"]).DefinePerSample("first", first)
    assert _taken(frame, "first") == [True, True, False, False, False]
    # ROOT counts each file's entries from the file's own first
    assert [tuple(each.EntryRange()) for each in seen] == [(0, 2), (0, 3)]
    assert (seen[0].EntryRange().first, seen[1].EntryRange().second) == (0, 3)
    assert seen[0] == seen[0] and seen[0] != seen[1] and seen[0] != "sp0.root/t"
    assert len({seen[0], seen[0], seen[1]}) == 2 and seen[1].AsString() == "sp00.root/t"


def test_data_of_no_samples_refuses_a_samples_name_in_roots_words(files):
    plain = ROOT.RDataFrame("t", "sp0.root")
    named = plain.DefinePerSample("name", "rdfsampleinfo_.GetSampleName()").Take("name")
    with pytest.raises(RuntimeError) as told:
        named.GetValue()
    assert str(told.value) == (
        "RSampleInfo: sample data was requested but no samples are available."
    )
    plain.close()
    wrong = ROOT.RDataFrame(_two_samples()).DefinePerSample("n", 'rdfsampleinfo_.GetI("lumi")')
    with pytest.raises(RuntimeError) as told:
        wrong.Take("n").GetValue()
    assert str(told.value) == "Metadata value found at key 'lumi' is not of type int."
    wrong.close()


def test_a_per_sample_string_that_is_not_cxx_is_refused_in_a_sentence():
    with pytest.raises(UnsupportedFeatureError) as told:
        ROOT.RDataFrame(4).DefinePerSample("bad", "rdfsampleinfo_.( not C++")
    assert "the DefinePerSample expression 'rdfsampleinfo_.( not C++' is not supported" in str(
        told.value
    )


def test_a_range_of_no_entries_asks_no_sample_for_its_metadata(files):
    """ROOT's ``dataframe_datasetspec.py`` reads a per-sample column over ranges that hold
    nothing, ``REntryRange(2, 2)`` and one past the end of the data."""
    for begin, end in [(2, 2), (9, 9)]:
        spec = _two_samples().WithGlobalRange(RDatasetSpec.REntryRange(begin, end))
        frame = ROOT.RDataFrame(spec).DefinePerSample("lumi", 'rdfsampleinfo_.GetD("lumi")')
        assert _taken(frame, "lumi") == []
    spec = _two_samples().WithGlobalRange(RDatasetSpec.REntryRange(4, 7))
    frame = ROOT.RDataFrame(spec).DefinePerSample("lumi", 'rdfsampleinfo_.GetD("lumi")')
    assert _taken(frame, "lumi") == [1.5, 0.5, 0.5]


def test_friends_are_given_as_each_of_roots_overloads_gives_them(files):
    def friend_of(*given):
        return RDatasetSpec().AddSample(("", "t", "sp00.root")).WithGlobalFriends(*given)

    one = friend_of("u", "sp1.root", "fr")
    several = friend_of("t", ["sp0.root", "sp00.root"], "fr")
    pairs = friend_of([("t", "sp0.root"), ("u", "sp1.root")], "fr")
    each = friend_of(["u", "t"], ["sp1.root", "sp0.root"], "fr")
    unnamed = friend_of("u", "sp1.root")
    cxx = friend_of([std.pair["std::string", "std::string"]("u", "sp1.root")], std.string("fr"))
    assert _taken(ROOT.RDataFrame(one), "fr.x") == [5, 6, 7]
    assert _taken(ROOT.RDataFrame(several), "fr.x") == [0, 1, 2]
    assert _taken(ROOT.RDataFrame(pairs), "fr.x") == [0, 1, 5]
    assert _taken(ROOT.RDataFrame(each), "fr.x") == [5, 6, 7]
    assert _taken(ROOT.RDataFrame(unnamed), "u.x") == [5, 6, 7]
    assert _taken(ROOT.RDataFrame(cxx), "fr.x") == [5, 6, 7]
    # The pairs are one chain of trees of their own names, which ROOT makes with no name:
    # its ``Describe`` of one says the alias alone. A friend of one tree is that tree.
    assert [tuple(pair) for pair in pairs.GetFriendInfo().fFriendNames] == [("", "fr")]
    assert tuple(each.GetFriendInfo().fFriendNames[0]) == ("", "fr")
    assert tuple(unnamed.GetFriendInfo().fFriendNames[0]) == ("u", "u")


def _json(path, **parts):
    with open(path, "w", encoding="utf-8") as out:
        json.dump(parts, out)
    return str(path)


#: The specification of ROOT's ``pyspec.json``, of this module's files.
SAMPLES = {
    "sampleA": {"trees": ["t"], "files": ["sp0.root", "sp00.root"],
                "metadata": {"lumi": 1.0, "n": 3, "tag": "sim"}},
    "sampleB": {"trees": ["u"], "files": ["sp1.root"], "metadata": {"lumi": 0.5}},
}  # fmt: skip


def test_a_frame_is_made_from_a_json_specification(files):
    friends = {
        "friendTree": {"trees": ["t"], "files": ["sp0.root", "sp00.root"] * 2},
        "friendChain": {"trees": ["t", "t", "u"], "files": ["sp00.root", "sp0.root", "sp1.root"]},
    }  # fmt: skip
    path = _json(files / "spec.json", samples=SAMPLES, friends=friends, range=[1, 5])
    frame = ROOT.RDF.Experimental.FromSpec(path)
    frame = frame.DefinePerSample("name", "rdfsampleinfo_.GetSampleName()")
    frame = frame.DefinePerSample("lumi", 'rdfsampleinfo_.GetD("lumi")')
    booked = {column: frame.Take(column) for column in
              ("x", "name", "lumi", "friendTree.x", "friendChain.x")}  # fmt: skip
    assert {column: list(result.GetValue()) for column, result in booked.items()} == {
        "x": [1, 2, 3, 4],
        "name": ["sampleA"] * 4,
        "lumi": [1.0] * 4,
        "friendTree.x": [1, 2, 3, 4],
        "friendChain.x": [3, 4, 0, 1],
    }
    frame.close()


def test_a_json_specification_says_its_samples_metadata_and_range(files):
    spec = ROOT.Internal.RDF.RetrieveSpecFromJson(_json(files / "a.json", samples=SAMPLES))
    assert spec.GetSampleNames() == ["sampleA", "sampleB"]  # in the file's order
    assert spec.GetTreeNames() == ["t", "t", "u"]
    first, second = spec.GetSamples()
    assert (first.GetMetaData().GetI("n"), first.GetMetaData().GetS("tag")) == (3, "sim")
    assert second.GetMetaData().GetD("lumi") == 0.5 and second.GetSampleId() == 1
    assert (spec.GetEntryRangeBegin(), spec.GetEntryRangeEnd()) == (0, 2**63 - 1)
    bare = {"only": {"trees": ["t"], "files": ["sp0.root"]}}
    ended = ROOT.Internal.RDF.RetrieveSpecFromJson(
        _json(files / "b.json", samples=bare, range=[2])
    )
    assert (ended.GetEntryRangeBegin(), ended.GetEntryRangeEnd()) == (0, 2)
    with pytest.raises(RuntimeError) as told:  # a sample given no metadata has none
        ended.GetSamples()[0].GetMetaData().GetD("lumi")
    assert str(told.value) == "No key with name lumi in the metadata object."
    ignored = ROOT.Internal.RDF.RetrieveSpecFromJson(
        _json(files / "c.json", samples=bare, range=[1, 2, 3])
    )
    assert ignored.GetEntryRangeEnd() == 2**63 - 1  # ROOT reads one number or two


def test_a_json_specification_is_refused_in_roots_words(files):
    refused = {}
    for name, parts in [
        ("none", {"friends": {}}),
        ("empty", {"samples": {}}),
        ("trees", {"samples": {"a": {"files": ["sp0.root"]}}}),
        ("files", {"samples": {"a": {"trees": ["t"]}}}),
        ("metadata", {"samples": {"a": {"trees": ["t"], "files": ["sp0.root"],
                                         "metadata": {"on": True}}}}),
        ("friend", {"samples": {"a": {"trees": ["t"], "files": ["sp0.root"]}},
                    "friends": {"fr": {"trees": ["t", "u"], "files": ["sp0.root"]}}}),
    ]:  # fmt: skip
        with pytest.raises(RuntimeError) as told:
            ROOT.RDF.Experimental.FromSpec(_json(files / f"{name}.json", **parts))
        refused[name] = str(told.value)
    assert refused == {
        "none": NO_SAMPLES,
        "empty": NO_SAMPLES,
        "trees": "A list of tree names must be provided for sample a.",
        "files": "A list of files must be provided for sample a.",
        "metadata": "The metadata keys can only be of type [string|int|double].",
        "friend": "Mismatch between trees and files in a friend.",
    }
    assert NO_SAMPLES.startswith(
        "The input specification does not contain any samples. Please provide the samples "
        'in the specification like:\n{\n   "samples": {\n      "sampleA": {\n'
    ) and NO_SAMPLES.endswith("      ...\n   },\n})")


@pytest.fixture
def ntuples(tmp_path, monkeypatch):
    """Four files of an RNTuple ``ntuple`` of five entries each - file ``i`` holds ``i``
    times the entry's number - and one of an RNTuple of another name."""
    monkeypatch.chdir(tmp_path)
    for number in range(4):
        with xrdroot.create(f"nt{number}.root") as out:
            out.write("ntuple", {"x": number * np.arange(5, dtype=np.int32)}, rntuple=True)
    with xrdroot.create("wrong.root") as out:
        out.write("other", {"x": np.asarray([2], dtype=np.int32)}, rntuple=True)
    return tmp_path


def _ntuple_samples():
    spec = RDatasetSpec()
    spec.AddSample(RSample("mysample", "ntuple", ["nt0.root", "nt3.root"], _metadata(lum=10.0)))
    spec.AddSample(RSample("mysample1", "ntuple", "nt1.root", _metadata(lum=20.0)))
    spec.AddSample(RSample("mysample2", "ntuple", "nt2.root", _metadata(lum=30.0)))
    return spec


def test_samples_of_rntuples_are_read_as_one_data_source(ntuples):
    """What the first file calls the first name says what the data is: an RNTuple there
    makes the whole spec RNTuples of that name, read end to end in the samples' order."""
    assert holds_ntuple("ntuple", ["nt1.root", "nt2.root"])
    frame = ROOT.RDataFrame(_ntuple_samples())
    assert frame.Describe().AsString(True) == "Dataframe from datasource RNTupleDS"
    assert frame.Filter("x > 3").Count().GetValue() == 7
    lum = frame.DefinePerSample("lum", 'rdfsampleinfo_.GetD("lum")')
    assert lum.Filter("lum == 10.").Count().GetValue() == 10
    told = frame.DefinePerSample("id", "rdfsampleinfo_.AsString()")
    assert sorted({str(each) for each in told.Take("id").GetValue()}) == [
        "nt0.root/ntuple", "nt1.root/ntuple", "nt2.root/ntuple", "nt3.root/ntuple",
    ]  # fmt: skip
    frame.close()
    ranged = ROOT.RDataFrame(_ntuple_samples().WithGlobalRange((6, 19)))
    assert ranged.Count().GetValue() == 13
    assert _taken(ranged.Filter("rdfentry_ == 8"), "x") == [9]  # the fourth entry of nt3


def test_a_glob_of_rntuples_is_every_file_it_matches(ntuples):
    spec = RDatasetSpec()
    spec.AddSample(RSample("all", "ntuple", "nt*.root"))
    frame = ROOT.RDataFrame(spec)
    assert frame.Count().GetValue() == 20
    frame.close()


def test_rntuples_of_two_names_are_refused_in_roots_words(ntuples):
    spec = RDatasetSpec()
    spec.AddSample(RSample("a", "ntuple", "nt1.root"))
    spec.AddSample(RSample("b", "other", "wrong.root"))
    with pytest.raises(RuntimeError) as told:
        ROOT.RDataFrame(spec)
    assert str(told.value) == SEVERAL_NTUPLES == (
        "More than one RNTuple name was found, please make sure to use RNTuples with the "
        "same name."
    )
    assert not holds_ntuple("t", "wrong.root")  # nothing of that name: not an RNTuple
