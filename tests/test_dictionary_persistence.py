"""Dictionary-backed objects and columns retain their types across storage boundaries."""

from __future__ import annotations

import shutil
from array import array
from types import SimpleNamespace

import pytest
from pycxx.native import Declaration, Dictionary, Object, Session

import xrdroot
from pyrootsupport import fresh
from xrdroot import cppyy
from xrdroot import pyroot as ROOT
from xrdroot.pycint.library import native
from xrdroot.pycint.library.build import build_dictionary
from xrdroot.pyroot.core import reflection, schemarules
from xrdroot.pyroot.ntuple.importer import _field_type, _record
from xrdroot.pyroot.rdf.entrywise import _inferred_return_type


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(reflection, "FILE_INFOS", {})
    monkeypatch.setattr(reflection, "LOADED_CLASSES", {})
    monkeypatch.setattr(reflection, "NATIVE_CLASSES", {})
    monkeypatch.setattr(native, "NATIVE_CLASSES", reflection.NATIVE_CLASSES)
    monkeypatch.setattr(schemarules, "RULES", {})
    yield from fresh(tmp_path)


def test_a_reference_follows_a_file_layout_into_a_loaded_dictionary():
    ref = ROOT.TClassRef("DelayedPoint")
    assert ROOT.TClassRef().GetClass() is None
    assert ref.GetClass() is None
    reflection.FILE_INFOS[ref.GetName()] = []
    old = ref.GetClass()
    assert old is not None and not old.IsLoaded()
    ROOT.gInterpreter.Declare("struct DelayedPoint { int x; };")
    assert ref.GetClass().HasInterpreterInfo() and ref.GetClass() != old
    assert ROOT.TClassRef(ref.GetClass()).GetName() == "DelayedPoint"


def test_an_rntuple_uses_the_stored_version_for_linkdef_read_rules(tmp_path):
    header = tmp_path / "Event.hxx"
    header.write_text("struct UpdatedEvent { int a = 0; int b = 0; };\n")
    link = tmp_path / "LinkDef.h"
    rule = ('#pragma read sourceClass="UpdatedEvent" version="[2]" source="int a" '
            'targetClass="UpdatedEvent" target="b" code="{ b = onfile.a * 3; }"\n')
    link.write_text('#pragma link C++ class UpdatedEvent+;\n' + rule + rule +
                    rule.replace("[2]", "[1]").replace("* 3", "* 5"))
    lib = build_dictionary("UpdatedEvent", [header], linkdef=link)
    assert ROOT.gSystem.Load(str(lib)) == 0
    from xrdroot.rntuple.writer import RecordSpec

    with xrdroot.create("test.root") as out:
        record = RecordSpec("UpdatedEvent", [("a", "int")], (2, 100))
        out.rntuple("nt", {"event": record}).extend({"event": {"a": [4, 7]}})
    with ROOT.RNTupleReader.Open("nt", "test.root") as reader:
        reader.LoadEntry(0)
        assert reader.GetModel().GetDefaultEntry()["event"].b == 12
        item = reader.GetView["UpdatedEvent"]("event")(1)
        assert (item.a, item.b) == (7, 21)


def _source(path, value):
    with ROOT.TFile(path, "RECREATE"):
        tree = ROOT.TTree("events", "")
        text, values = ROOT.std.string(str(value)), ROOT.std.vector("int")([value, value + 1])
        tree.Branch("tag", text)
        tree.Branch("values", values)
        tree.Branch("id", array("i", [value]), "id/I")
        tree.Fill()
        tree.Write()


def test_a_chain_appended_after_reading_imports_vectors_and_text_across_file_boundaries():
    first, more = ROOT.TChain("events"), ROOT.TChain("events")
    _source("one.root", 2)
    _source("two.root", 9)
    first.Add("one.root")
    more.Add("two.root")
    assert first.GetEntries() == 1
    assert first.Add(more) == 1 and first.GetEntries() == 2
    importer = ROOT.Experimental.RNTupleImporter.Create(first, "combined.root")
    importer.Import()
    with ROOT.RNTupleReader.Open("events", "combined.root") as reader:
        assert reader.column("tag") == ["2", "9"]
        assert reader.column("values").tolist() == [[2, 3], [9, 10]]
    frame = ROOT.RDF.FromRNTuple("events", "combined.root")
    assert frame.Sum("id").GetValue() == 11
    frame.close()
    first.Reset()
    more.Reset()


def test_chain_elements_report_missing_files_and_missing_trees_when_traversed():
    _source("one.root", 3)
    _source("two.root", 5)
    with xrdroot.create("other.root") as other:
        other["different"] = {"n": [2]}
    chain = ROOT.TChain("events")
    for path in ["one.root", "absent.root", "other.root", "two.root"]:
        chain.Add(path)
    elements = chain.GetListOfFiles()
    assert chain.GetEntries() == 2
    assert elements[0].GetEntries() == ROOT.TTree.kMaxEntries
    assert chain.LoadTree(0) == 0
    assert elements[0].GetEntries() == 1
    assert elements[1].GetEntries() == ROOT.TTree.kMaxEntries
    assert chain.LoadTree(1) == 0
    assert [e.GetEntries() for e in elements] == [1, 0, 0, 1]
    assert [e.GetLoadResult() for e in elements] == [0, -3, -4, 0]
    _check_draw_ranges(chain)
    chain.Reset()


def _check_draw_ranges(chain):
    assert chain.Draw("id", "", "goff", 1) == 1
    assert chain.Draw("id", "", "goff", 0) == 0
    assert chain.Draw("id", "", "goff") == 2


def test_incompatible_chains_and_colliding_names_fail_before_writing(tmp_path):
    _source("one.root", 3)
    with xrdroot.create("two.root") as file:
        file["events"] = {"b": [1], "a_b": [2]}
    chain = ROOT.TChain("events")
    chain.Add("one.root")
    chain.Add("two.root")
    make = ROOT.Experimental.RNTupleImporter.Create
    with pytest.raises(ROOT.RException, match="different schema"):
        make(chain, "out.root").Import()
    chain.Reset()
    with ROOT.TFile("two.root") as file:
        tree = file.Get("events")
        # Simulate ROOT's dotted branch names, which the Python tree writer rejects.
        branches = tree._backing().branches
        branches["a.b"] = branches.pop("b")
        importing = make(tree, "out.root")
        importing.SetConvertDotsInBranchNames(True)
        with pytest.raises(ROOT.RException, match="produce the field"):
            importing.Import()
    assert not (tmp_path / "out.root").exists()


def test_a_dataframe_resolves_overloads_by_column_width_and_calls_functors():
    ROOT.gInterpreter.Declare("""
        int pickWidth(int i) {return 3;}
        int pickWidth(const unsigned long long& i) {return 7;}
        int slotWidth(unsigned int slot, int i) {return 4;}
        int slotWidth(unsigned int slot, unsigned long long i) {return 8;}
        struct CountedValue { int operator()() const {return 5;} };
    """)
    df = ROOT.RDataFrame(2)
    assert df.Define("x", ROOT.pickWidth, ["rdfentry_"]).Sum("x").GetValue() == 14
    assert df.DefineSlot("y", ROOT.slotWidth, ["rdfentry_"]).Sum("y").GetValue() == 16
    assert df.Define("z", ROOT.CountedValue()).Sum("z").GetValue() == 10
    assert _inferred_return_type(len) is None
    # Leave conversions to the ordinary overload resolver when no prototype matches exactly.
    other = df.Define("flag", "true")
    assert other.Define("viaBool", ROOT.pickWidth, ["flag"]).Sum("viaBool").GetValue() == 6


def _round_trip(cls):
    source = cls.New()
    source.value = 4
    with ROOT.TFile("persist.root", "RECREATE") as out:
        out.WriteObject(source, "item")
        tree = ROOT.TTree("events", "")
        tree.Branch("split", source)
        tree.Branch("whole", source, 32000, 0)
        for source.value in (5, 7):
            tree.Fill()
        tree.Write()
    with ROOT.TFile("persist.root") as file:
        assert file.Get("item").value == 4
        tree = file.Get("events")
        a, b = cls.New(), cls.New()
        tree.SetBranchAddress("split", a)
        tree.SetBranchAddress("whole", b)
        for i, expected in enumerate((5, 7)):
            tree.GetEntry(i)
            assert a.value == b.value == expected
    chain = ROOT.TChain("events")
    chain.Add("persist.root")
    chain.Add("persist.root")
    ROOT.Experimental.RNTupleImporter.Create(chain, "records.root").Import()
    with ROOT.RNTupleReader.Open("events", "records.root") as reader:
        assert reader.GetView("split")(1).value == 7
        reader.LoadEntry(2)
        assert reader.GetModel().GetDefaultEntry()["whole"].value == 5
    df = ROOT.RDF.FromRNTuple("events", "records.root")
    assert df.GetColumnType("split.value") == "std::int32_t"
    assert df.Define("both", "split.value+whole.value").Sum("both").GetValue() == 48
    df.close()


def test_import_requires_a_complete_layout_before_reading_members():
    with pytest.raises(xrdroot.UnsupportedFeatureError, match="the branch 'opaque'"):
        _field_type("opaque", SimpleNamespace(leaf=None))
    members = {}
    branch = SimpleNamespace(
        record=SimpleNamespace(classname="Sample", element=(0, 0, 123, 1)),
        name="sample",
        _source=SimpleNamespace(streamers=lambda: {"Sample": members}),
    )
    with pytest.raises(xrdroot.UnsupportedFeatureError, match="without a class layout"):
        _record(branch)
    members["bins"] = SimpleNamespace(name="bins", typename="int", dims=(2,))
    with pytest.raises(xrdroot.UnsupportedFeatureError, match="Sample::bins"):
        _record(branch)


def test_a_native_record_uses_only_the_session_which_published_its_layout(tmp_path, monkeypatch):
    session = Session()

    class Scalar(Object):
        def __init__(self):
            self._session = session
            self._type = "NativeCounter"
            self.value = 0

        __setattr__ = object.__setattr__
        __getattr__ = object.__getattribute__

    entry = Declaration("NativeCounter", "struct_decl", "", "public", 1, size=4)
    field = Declaration("NativeCounter::value", "field_decl", "int", "public", 1, offset_bits=0)
    union = Declaration("NativeCounter", "union_decl", "", "public", 1, size=4)
    assert not native._streamable(union, [field])
    item = Dictionary(tmp_path / "counter.hxx", None, (entry, field), "")
    monkeypatch.setattr(native, "_symbol", lambda *args: Scalar)
    reflection.NATIVE_CLASSES["NativeCounter"] = native._record(session, item, entry)
    _round_trip(ROOT.TClass.GetClass("NativeCounter"))
    other = Scalar()
    other._session = Session()
    with ROOT.TFile("other.root", "RECREATE") as file:
        with pytest.raises(xrdroot.UnsupportedFeatureError, match="same session"):
            file.WriteObject(other, "wrong")


def test_the_compiler_allocates_the_objects_restored_from_keys_and_branches():
    pytest.importorskip("clang.cindex")
    if not shutil.which("clang++"):
        pytest.skip("Native calls require clang++.")
    cppyy.cppdef("namespace ioTest {struct Reading { int value = 0; };}", native=True)
    _round_trip(ROOT.TClass.GetClass("ioTest::Reading"))
