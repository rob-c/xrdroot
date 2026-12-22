"""Reflected names and branch values through trees, dictionaries and data frames."""

from __future__ import annotations

import subprocess
import sys
from array import array

import pytest

from pyrootsupport import fresh
from xrdroot import pyroot as ROOT
from xrdroot.cppstd.cells import Cell
from xrdroot.pyroot.core import reflection
from xrdroot.session import gROOT


@pytest.fixture(autouse=True)
def _session(tmp_path, monkeypatch):
    opened = set(gROOT.files)
    monkeypatch.setattr(reflection, "GENERATED", set())
    monkeypatch.setattr(reflection, "LOADED_CLASSES", {})
    yield from fresh(tmp_path)
    assert set(gROOT.files) <= opened


def test_a_vector_branch_streams_coordinates_and_reuses_its_bound_object(capsys):
    with ROOT.TFile("pos.root", "RECREATE"):
        tree = ROOT.TTree("events", "coordinates")
        point = ROOT.TVector3(1, 2, 3)
        tree.Branch("Pos", point, 32000, 0)
        tree.Fill()
        point.SetXYZ(4, 5, 6)
        tree.Fill()
        tree.Write()
        assert tree.Scan("Pos.X():Pos.Py():Pos.Z()") == 2
        assert "Pos.X()" in capsys.readouterr().out
    with ROOT.TFile("pos.root") as file:
        tree = file.Get("events")
        bound = Cell(None)
        tree.SetBranchAddress("Pos", bound)
        tree.GetEntry(0)
        first = bound.value
        assert (first.X(), first.Y(), first.Z()) == (1, 2, 3)
        tree.GetEntry(1)
        assert bound.value is first
        assert (first.X(), first.Y(), first.Z()) == (4, 5, 6)


def test_a_typed_histogram_checks_the_original_leaf_at_first_access(capsys):
    with ROOT.TFile("input.root", "RECREATE"):
        tree = ROOT.TTree("data", "")
        value = array("i", [42])
        tree.Branch("b", value, "b/I")
        tree.Fill()
        tree.Write()
    frame = ROOT.RDataFrame("data", "input.root")
    try:
        assert frame.GetColumnType("b") == "Int_t"
        booked = frame.Alias("alias", "b").Histo1D["double"]("alias")
        assert not booked.IsReady()
        with pytest.raises(RuntimeError, match="branch b contains data of type int"):
            booked.GetValue()
        assert "TTreeReaderValue<double>" in capsys.readouterr().err
        assert frame.Histo1D["int"]("b").GetValue().GetEntries() == 1
        changed = frame.Define("d", "b*0.5")
        assert changed.Histo1D["double"]("d").GetValue().GetMean() == 21
    finally:
        frame.close()


def test_split_groups_keep_their_declared_types_without_a_python_dictionary(monkeypatch):
    from xrdroot.pyroot.rdf import objects

    ROOT.gInterpreter.Declare("struct SplitItem { int value{3}; std::string label; };")
    with ROOT.TFile("objects.root", "RECREATE"):
        tree = ROOT.TTree("t", "")
        obj = ROOT.SplitItem()
        tree.Branch("item", obj)
        tree.Fill()
        tree.Write()
    monkeypatch.setattr(objects, "_declared_class", lambda name: None)
    frame = ROOT.RDataFrame("t", "objects.root")
    try:
        assert frame.GetColumnType("item") == "SplitItem"
    finally:
        frame.close()


def test_class_references_forward_public_members_and_skip_unresolved_names():
    table = ROOT.TClassTable()
    assert table.Next() == table.At(0)
    table.Init()
    assert list(iter(table.Next, None)) == table.GetTable()
    ref = ROOT.TClassRef("std::vector<int>")
    assert ref.Property() == ref.GetClass().Property()
    with pytest.raises(AttributeError):
        ref._missing()
    with pytest.raises(AttributeError):
        ROOT.TClassRef("NoSuchBinding").Property()
    assert ROOT.TClass.GetClass("std::vector<int>::push_back") is None
    assert ROOT.TClass.GetClass("NoSuchBinding").GetMethodAny("get") is None
    assert ROOT.TClass.GetClass("vector<double>::const_iterator") is not None
    assert ROOT.TClass.GetClass("vector<ns::C<int>::nested>") is not None


def test_a_header_included_from_a_macro_does_not_supply_its_own_dictionary(tmp_path):
    (tmp_path / "position.h").write_text("struct LocalPosition { int x; };\n")
    (tmp_path / "test.C").write_text('#include "position.h"\nstruct LocalTest { int n; };\n')
    ROOT.gROOT.ProcessLine(".L test.C+")
    desc = ROOT.TClass.GetClass("LocalPosition")
    assert desc.HasInterpreterInfo() and not desc.IsLoaded()
    ROOT.gInterpreter.GenerateDictionary("LocalPosition", "position.h")
    assert desc.IsLoaded()


def test_a_reflected_method_checks_its_receiver_and_argument_count(capsys):
    get = ROOT.TClass.GetClass("std::shared_ptr<int>").GetMethodAny("get")
    assert get.GetPrototype() == "int* shared_ptr<int>::get() const"
    call = ROOT.TMethodCall(get)
    assert call.GetMethod() is get and call.IsValid()
    call.Execute()
    pointer = ROOT.TClass.GetClass("__shared_ptr<int>")
    ROOT.TMethodCall(pointer.GetMethodAny("swap")).Execute(object())
    errors = capsys.readouterr().err
    assert "The method get is called without an object." in errors
    assert "Not enough arguments provided for swap" in errors
    unique = ROOT.TClass.GetClass("std::unique_ptr<int>")
    assert unique.GetMethodAny("release").GetReturnTypeName() == "int*"
    assert ROOT.gInterpreter.GetInterpreterTypeName("std::__shared_ptr<int>") == "__shared_ptr<int>"

    class Owner:
        def get(self):
            return 7

    assert call.Execute(Owner()) == 7
    ROOT.gInterpreter.Declare("struct StaticValue { static int read() { return 11; } };")
    method = ROOT.TClass.GetClass("StaticValue").GetMethodAny("read")
    assert ROOT.TMethodCall(method).Execute() == 11


def test_a_translated_counter_keeps_its_integer_width_in_a_snapshot():
    from xrdroot.pyroot.rdf.entrywise import _counted_function

    def next_value():
        return next(items)

    items = iter([1 << 40, 0.5, 4])
    assert _counted_function(next_value) is next_value
    next_value.__module__ = "__cint__"
    counter = _counted_function(next_value)
    assert counter() == 1 << 40
    assert counter() == 0.5
    assert counter().dtype == "int32"
    ROOT.gInterpreter.ProcessLine("""
        ROOT::RDataFrame inputFrame(2);
        int valueCount = 0;
        auto withCount = inputFrame.Define("counter", [&valueCount]() { return valueCount++; });
        withCount.Snapshot("counts", "values.root", {"counter"});
    """)
    frame = ROOT.RDataFrame("counts", "values.root")
    try:
        assert frame.GetColumnType("counter") == "Int_t"
        assert frame.Histo1D["int"]("counter").GetValue().GetMean() == 0.5
    finally:
        frame.close()


def test_data_frame_and_reflection_import_without_the_plot_extra():
    program = """
import sys
sys.modules["matplotlib"] = None
from xrdroot import pyroot as ROOT

assert ROOT.RDataFrame(5).Count().GetValue() == 5
field = ROOT.RFieldBase.Create("v", "variant<int,float>").Unwrap()
assert field.GetTypeName() == "std::variant<std::int32_t,float>"
"""
    subprocess.run([sys.executable, "-c", program], check=True, timeout=30)
