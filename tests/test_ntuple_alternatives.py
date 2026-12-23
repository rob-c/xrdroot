"""Typed entry storage, physical pages and schema recovery across file boundaries."""

from __future__ import annotations

from array import array

import pytest

from pyrootsupport import fresh
from xrdroot import open_root
from xrdroot import pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.ntuple import RException, RPageSinkFile, RPageSourceFile
from xrdroot.pyroot.ntuple.fields import (
    MAX_VARIANT_ALTERNATIVES,
    RFieldPtr,
    field_type,
)
from xrdroot.session import gROOT


@pytest.fixture(autouse=True)
def _session(tmp_path):
    opened = set(gROOT.files)
    yield from fresh(tmp_path)
    assert set(gROOT.files) <= opened


@pytest.mark.xfail(
    strict=True,
    reason="pycxx's std::variant tells its alternatives apart by name, so two alternatives "
    "of one C++ type - variant<int,int> - answer one index for both; the tag is the "
    "instance's, which the engine does not carry yet",
)
def test_repeated_alternatives_keep_their_discriminators_across_clusters():
    model = ROOT.RNTupleModel.Create()
    item = model.MakeField["std::variant<int,int>"]("v")
    opt = model.MakeField["std::optional<float>"]("opt")
    ptr = model.MakeField["std::unique_ptr<int>"]("ptr")
    byte = model.MakeField["std::byte"]("b")
    many = model.MakeField["std::vector<std::variant<int,double>>"]("vs")
    assert (item.value.index(), item.value.held) == (0, 0)
    assert (opt.value, ptr.value) == (None, None)
    assert model.get() is model and model.EstimateWriteMemoryUsage() > 0
    assert [c.GetFieldName() for c in model.GetField("v")] == ["_0", "_1"]
    writer = ROOT.RNTupleWriter.Recreate(model, "t", "v.root")
    writer.Fill()
    writer.FlushCluster()
    item.value, opt.value, ptr.value, byte.value = (1, 9), 0.5, 0, 255
    many.push_back(ROOT.std.variant["int", "double"](1.5))
    many.push_back(ROOT.std.variant["int", "double"](5))
    assert many.size() == 2
    writer.Fill()
    many.clear()
    item.value, opt.value, ptr.value = None, None, None
    assert item.value.valueless_by_exception()
    writer.Fill()
    writer.CommitDataset()
    _check_repeated_alternatives()


def _check_repeated_alternatives():
    with open_root("v.root") as f:
        assert f["t"]["b"].cxx_type == "std::byte"
        assert list(f["t"]["v"].array(tagged=True)) == [(0, 0), (1, 9), None]
    reader = ROOT.RNTupleReader.Open("t", "v.root")
    entry = reader.GetModel().GetDefaultEntry()
    reader.LoadEntry(1)
    assert (entry["v"].index(), entry["v"].held) == (1, 9)
    assert (entry["opt"], entry["ptr"], entry["b"]) == (0.5, 0, 255)
    assert [(each.index(), each.held) for each in entry["vs"]] == [(1, 1.5), (0, 5)]
    reader.LoadEntry(2)
    assert entry["v"].valueless_by_exception()
    assert (entry["opt"], entry["ptr"]) == (None, None)
    assert entry["vs"] == []
    reader._close()


def test_a_field_value_can_be_reset_and_checked_by_type():
    field = ROOT.RFieldBase.Create("x", "std::variant<int,double>>").Unwrap()
    val = field.CreateValue()
    val.GetPtr["void"]().value = (1, 2.5)
    held = val.GetRef["variant<int,double>"]()
    assert (held.index(), held.held) == (1, 2.5)
    val.EmplaceNew()
    assert (val.GetPtr().value.index(), val.GetPtr().value.held) == (0, 0)
    with pytest.raises(RException, match="Cannot access"):
        val.GetRef["int"]()
    assert ROOT.RFieldBase.Create("vec", "vector<int>").Unwrap().CreateValue().GetRef().size() == 0
    for spelling in ("variant<>", "optional<int", "unique_ptr<int,double>"):
        with pytest.raises(UnsupportedFeatureError):
            ROOT.RFieldBase.Create("x", spelling)
    model = ROOT.RNTupleModel.Create()
    ptr = model.MakeField["variant<int,double>"]("x")
    entry = model.GetDefaultEntry()
    with pytest.raises(ValueError, match="Invalid alternative"):
        entry["x"] = (-1, 1)
    entry["x"] = (1, 3.5)  # the tagged pair an entry hands out, given back to it
    assert (ptr.value.index(), ptr.value.held) == (1, 3.5)
    writer = ROOT.RNTupleWriter.Recreate(model, "t", "errors.root")
    with pytest.raises(ValueError, match="Invalid alternative"):
        ptr.value = (2, 1)  # no third alternative: refused where the store is made
    writer.CommitDataset()


def test_a_file_source_recovers_a_model_and_checks_its_range(monkeypatch):
    sink = RPageSinkFile("t", "pages.root")
    model = ROOT.RNTupleModel.Create()
    model.MakeField["int"]("x")
    with monkeypatch.context() as patch:
        patch.setattr(ROOT.gInterpreter, "GetCurrentMacroName", lambda: "make.C")
        with pytest.raises(RException, match="unfrozen"):
            model.CreateEntry()
    with pytest.raises(RException, match="Initialise"):
        sink.CommitClusterGroup()
    sink.Init(model)
    with pytest.raises(RException, match="already"):
        sink.Init(model)
    sink.CommitClusterGroup()
    sink.CommitDataset()
    sink.CommitDataset()
    source = RPageSourceFile("t", "pages.root")
    with pytest.raises(RException, match="Attach"):
        source.GetNEntries()
    source.Attach()
    source.Attach()
    desc = source.GetSharedDescriptorGuard()
    made = desc.CreateModel()
    assert made.GetFieldNames() == ["x"] and made.IsFrozen() and not made.IsBare()
    options = desc.RCreateModelOptions()
    options.SetCreateBare(True)
    assert desc.CreateModel(options).IsBare()
    source.SetEntryRange((0, 0))
    assert source.GetEntryRange() == range(0)
    for bounds in ((0, 1), (-1, 0), (0, -1)):
        with pytest.raises(RException, match="invalid entry range"):
            source.SetEntryRange(bounds)
    source.Close()
    source.Close()


def test_a_zero_field_dataset_can_still_have_entries():
    writer = ROOT.RNTupleWriter.Recreate(ROOT.RNTupleModel.Create(), "t", "blank.root")
    for _ in range(3):
        writer.Fill()
    writer.CommitDataset()
    source = RPageSourceFile("t", "blank.root")
    source.Attach()
    assert source.GetNEntries() == 3
    source.SetEntryRange((1, 2))
    assert list(source.GetEntryRange()) == [1, 2]
    source.Close()


def test_an_unnamed_chain_is_imported_under_its_first_tree_name(capsys):
    with ROOT.TFile("a.root", "RECREATE"):
        tree = ROOT.TTree("run", "one event")
        value = array("i", [71])
        tree.Branch("n", value, "n/I")
        tree.Fill()
        assert tree.SetEntries() == 1
        with pytest.raises(UnsupportedFeatureError, match="entry count"):
            tree.SetEntries(2)
        tree.Write()
    chain = ROOT.TChain()
    chain.Add("a.root?#run")
    chain.ls()
    assert " a.roottree:run entries=<not calculated>" in capsys.readouterr().out
    chain.Print()
    lines = capsys.readouterr().out
    assert "*Chain" in lines and "one event" in lines and "n/I" in lines
    chain.ls()
    assert " a.roottree:run entries=1" in capsys.readouterr().out
    ROOT.Experimental.RNTupleImporter.Create(chain, "out.root").Import()
    with open_root("out.root") as f:
        assert list(f["run"]["n"].array()) == [71]
    chain.Add("absent.root?#run")
    chain.Print()
    assert "absent.root" in capsys.readouterr().err
    chain.Reset()
    assert chain.GetNtrees() == chain.GetEntries() == 0
    assert chain.GetTreeNumber() == -1
    chain.Add("a.root?#run")
    assert chain.GetEntries() == 1
    chain.Reset()


def test_a_field_modifier_changes_the_physical_precision_of_only_one_branch():
    with ROOT.TFile("data.root", "RECREATE"):
        tree = ROOT.TTree("run", "")
        a, b = array("f", [1.0001]), array("f", [1.0001])
        tree.Branch("a", a, "a/F")
        tree.Branch("b", b, "b/F")
        tree.Fill()
        tree.Write()
    importer = ROOT.Experimental.RNTupleImporter.Create("data.root", "run", "data.root")
    importer.SetNTupleName("group/reduced")
    real = ROOT.ENTupleColumnType
    rep = ROOT.RFieldBase.ColumnRepresentation_t

    def modify(field):
        if field.GetFieldName() == "a":
            field.SetColumnRepresentatives([rep(real.kReal16)])

    importer.SetFieldModifier(modify)
    importer.Import()
    with pytest.raises(RException, match="already contains"):
        importer.Import()
    with open_root("data.root") as f:
        assert f.key("group/reduced").name == "reduced"
        assert "run/anything" not in f
    with ROOT.RNTupleReader.Open("group/reduced", "data.root") as reader:
        model = reader.GetModel()
        assert model.GetField("a").GetColumnRepresentatives() == [rep([real.kReal16])]
        assert model.GetField("b").GetColumnRepresentatives() == [[real.kSplitReal32]]
        reader.LoadEntry(0)
        entry = model.GetDefaultEntry()
        assert entry["a"] == 1.0 and entry["b"] == b[0]


def test_an_import_keeps_the_entry_count_of_a_tree_without_branches():
    with ROOT.TFile("input.root", "RECREATE"):
        tree = ROOT.TTree("run", "")
        assert tree.SetEntries() == 0
        assert tree.SetEntries(3) == 3
        tree.Write()
    importer = ROOT.Experimental.RNTupleImporter.Create("input.root", "run", "empty.root")
    importer.Import()
    with open_root("empty.root") as f:
        assert f["run"].num_entries == 3


def test_an_optional_can_hold_a_tagged_choice():
    model = ROOT.RNTupleModel.Create()
    value = model.MakeField["optional<variant<int,float>>"]("choice")
    writer = ROOT.RNTupleWriter.Recreate(model, "events", "choices.root")
    writer.Fill()
    value.value = ROOT.std.variant["int", "float"](0.5)
    writer.Fill()
    writer.CommitDataset()
    with ROOT.RNTupleReader.Open("events", "choices.root") as reader:
        choice = reader.GetView["optional<variant<int,float>>"]("choice")
        #: ROOT's view of a nullable field hands out the ``std::optional`` itself, so an
        #: entry that kept nothing is an empty optional and not ``None``.
        assert not choice(0).has_value()
        assert (choice(1).value().index(), choice(1).value().held) == (1, 0.5)


def test_a_field_modifier_leaves_imported_record_layouts_intact():
    ROOT.gInterpreter.Declare("struct MixedPoint { float x; };")
    with ROOT.TFile("points.root", "RECREATE"):
        tree = ROOT.TTree("t", "")
        point = ROOT.MixedPoint()
        point.x = 2.5
        tree.Branch("p", point, 32000, 0)
        tree.Branch("a", array("i", [7]), "a/I")
        tree.Fill()
        tree.Write()
    importer = ROOT.Experimental.RNTupleImporter.Create("points.root", "t", "out.root")
    fields = []
    importer.SetFieldModifier(lambda field: fields.append(field.GetFieldName()))
    importer.Import()
    assert fields == ["a"]
    with open_root("out.root") as f:
        assert f["t"]["p"].array()[0]["x"] == 2.5


def test_a_variant_wider_than_root_s_tagger_is_refused_where_the_field_is_made():
    """ROOT keeps a variant's alternative in the tag its layout gives, and its
    ``RVariantField`` refuses more than 125 of them rather than write a tag that wraps:
    ``rfield_variant``'s ``VariantLimits`` asks for 126 and 125."""
    assert MAX_VARIANT_ALTERNATIVES == 125
    widest = ",".join(["char"] * MAX_VARIANT_ALTERNATIVES)
    assert len(field_type(f"std::variant<{widest}>").choices) == MAX_VARIANT_ALTERNATIVES
    too_wide = r"invalid number of variant fields \(outside \[1\.\.125\]\)"
    with pytest.raises(RException, match=too_wide):
        field_type(f"std::variant<{widest},bool>")


def test_a_variant_read_from_a_file_keeps_the_tag_the_file_wrote():
    """A read hands the entry a variant, and the entry keeps the alternative *it* holds.

    Two alternatives may be one Python type - an empty ``std::optional<int>`` and a
    ``float`` - so the tag read from the file is what the holder must keep, not the
    alternative a Python value would be matched to.
    """
    model = ROOT.RNTupleModel.Create()
    item = model.MakeField["std::variant<double,int>"]("v")
    writer = ROOT.RNTupleWriter.Recreate(model, "t", "tag.root")
    item.value = 2.0
    writer.Fill()
    item.value = 4
    writer.Fill()
    writer.CommitDataset()
    reader = ROOT.RNTupleReader.Open("t", "tag.root")
    entry = reader.GetModel().GetDefaultEntry()
    reader.LoadEntry(1)
    assert entry["v"].index() == 1
    assert entry["v"].held == 4
    # ``std::get_if<int>`` asks for the alternative by the name a macro writes, and the file
    # keeps ``std::int32_t``: the two are one C++ type.
    assert ROOT.std.get_if["int"](entry["v"]) == [4]
    assert ROOT.std.holds_alternative["int"](entry["v"])
    reader._close()


def test_a_vector_of_variants_takes_an_alternative_as_cpp_converts_one():
    """``vector<variant<…>>::emplace_back(optional<int>())``: the variant's converting
    constructor, so the item is held as a variant of that alternative's tag."""
    model = ROOT.RNTupleModel.Create()
    many = model.MakeField["std::vector<std::variant<std::optional<int>,float>>"]("vs")
    many.emplace_back(ROOT.std.optional["int"](42))
    many.push_back(1.5)
    assert many.size() == 2
    assert many[0].index() == 0 and many[1].index() == 1
    assert many[0].held.value() == 42


def test_a_vector_of_optionals_takes_the_value_itself_as_an_item():
    """A vector of ``std::optional``\\ s holds the value or nothing, not a variant of it."""
    model = ROOT.RNTupleModel.Create()
    opts = model.MakeField["std::vector<std::optional<int>>"]("os")
    opts.push_back(ROOT.std.optional["int"](7))
    opts.push_back(None)
    assert opts.size() == 2 and opts[0].value() == 7 and not opts[1]


def test_a_vector_of_nested_variants_takes_a_nested_variant_as_its_alternative():
    model = ROOT.RNTupleModel.Create()
    many = model.MakeField["std::vector<std::variant<std::variant<int,float>,float>>"]("vs")
    many.emplace_back(ROOT.std.variant["int", "float"](2.0))
    many.push_back(3.0)
    many.push_back(many[0])  # already a variant of the field's: the item itself
    assert many[0].index() == 0 and many[1].index() == 1 and many[2].index() == 0
    assert many[0].held.index() == 1


def test_a_copy_that_throws_leaves_the_variant_holding_no_alternative():
    """``*v = T()`` is C++'s copy assignment: the alternative the variant held is destroyed
    before the new one is copy-constructed, so a copy constructor that throws leaves the
    variant ``valueless_by_exception()`` - which is what a fill then writes as no
    alternative at all, and what a read of that entry gives back."""

    class ThrowOnCopy:
        """A class of a program's whose copy constructor throws, as ``ThrowForVariant`` does."""

        def __deepcopy__(self, memo: dict[int, object]) -> ThrowOnCopy:
            raise RuntimeError("copy ctor")

    kind = field_type("std::variant<std::string,ThrowOnCopy>")
    ptr = RFieldPtr(kind)
    ptr.value = "text"
    assert ptr.value.index() == 0
    with pytest.raises(RuntimeError, match="copy ctor"):
        ptr.value = ROOT.std.variant["std::string", "ThrowOnCopy"](ThrowOnCopy())
    assert ptr.value.valueless_by_exception()


def test_a_value_handed_to_a_field_as_an_optional_is_the_value_or_nothing():
    """A macro's ``std::optional`` is what a nullable field's column keeps: the value it
    holds, or nothing - which ``std::optional::value()`` cannot be asked of an empty one,
    so the field answers the emptiness itself."""
    nullable = field_type("std::optional<int>")
    assert nullable.value(ROOT.std.optional["int"]()) is None
    assert nullable.value(ROOT.std.optional["int"](42)) == 42
    leaf = field_type("int")
    assert leaf.value(ROOT.std.optional["int"]()) is None
    assert leaf.value(ROOT.std.optional["int"](42)) == 42
