"""Typed branches and selected template names must survive a file boundary."""

import subprocess
import sys
from pathlib import Path

import pytest

from pyrootsupport import fresh
from xrdroot import open_root
from xrdroot import pyroot as ROOT
from xrdroot.pycint.library.build import build_dictionary
from xrdroot.pycint.library.checks import GeneratorError
from xrdroot.pyroot.core.reflection import selected_names


@pytest.fixture(autouse=True)
def _session(tmp_path):
    yield from fresh(tmp_path)


def test_a_chain_preserves_the_width_and_offset_of_every_leaf():
    ROOT.gInterpreter.Declare("struct Sample33 { unsigned long long seq; float pos[2]; int id; };")
    first = 2**63 + 3
    for at in range(2):
        with ROOT.TFile(f"part{at}.root", "RECREATE") as file:
            t = ROOT.TTree("events", "")
            row = ROOT.Sample33()
            t.Branch("hit", row, "seq/l:pos[2]/F:id/I")
            row.seq, row.id = first + at, -at
            row.pos[0], row.pos[1] = at, 1.25
            t.Fill()
            file.Write()
    chain = ROOT.TChain("events")
    for at in range(2):
        chain.Add(f"part{at}.root")
    chain.Merge("merged.root")
    chain.Reset()
    with open_root("merged.root") as file:
        tree = file["events"]
        assert tree.keys() == ["hit.seq", "hit.pos", "hit.id"]
        assert tree["hit.seq"].array().tolist() == [first, first + 1]
        assert tree["hit.pos"].array().tolist() == [[0, 1.25], [1, 1.25]]
        assert tree["hit.id"].array().tolist() == [0, -1]
        assert [leaf.offset for leaf in tree.records[0].leaves] == [0, 8, 16]
        assert tree.records[0].title == "seq/l:pos[2]/F:id/I"


def test_a_jitted_filter_reads_the_longest_qualified_leaf_and_ignores_literals(capsys):
    ROOT.gInterpreter.Declare("struct One33 { int energy; };")
    tree = ROOT.TTree("events", "")
    hit = ROOT.One33()
    tree.Branch("h", hit, "energy/I")
    hit.energy = 42
    tree.Fill()
    frame = ROOT.RDataFrame(tree)
    assert frame.HasColumn("h.energy")
    expr = 'int rdf_col_0 = 1; cout << "h.energy" << h.energy << endl; return h.energy > rdf_col_0;'
    assert frame.Filter(expr).Count().GetValue() == 1
    assert "h.energy42" in capsys.readouterr().out
    frame.close()


def test_a_loaded_dictionary_keeps_its_template_defaults_and_alternative_names():
    header = Path("selected.hxx")
    header.write_text("""
    struct Tag33 {};
    template<class T> struct Traits33 { typedef Tag33 Tag; };
    template<class T, class Policy = typename Traits33<T>::Tag>
    struct Container33 { T item; };
    namespace ROOT::Meta::Selection {
      template<class T, class Policy> struct Container33
        : KeepFirstTemplateArguments<1>, SelectNoInstance {};
    }
    struct Force33 { Container33<int,Tag33> c; };
    """)
    lib = build_dictionary("Selected33", [header])
    assert ROOT.gSystem.Load(str(lib)) == 0
    short = "Container33<int>"
    full = "Container33<int,Tag33>"
    assert ROOT.RField[short].TypeName() == full
    assert ROOT.RField.TypeName[full]() == full
    assert ROOT.RField["int"].TypeName() == "std::int32_t"
    assert ROOT.Internal.GetDemangledTypeName(short) == full
    assert ROOT.TClassTable.GetClassAlternativeNames(short) == []
    _check_selected_field(short, full)


def _check_selected_field(short, full):
    field = ROOT.RField[full]("c")
    assert field.GetTypeName() == short
    assert ROOT.Internal.GetDemangledTypeName(full) == short
    assert ROOT.TClassTable.GetClassAlternativeNames(short) == ["Container33<int, Tag33>"]
    assert ROOT.TClass.GetClass(short) is ROOT.TClass.GetClass(full)
    assert ROOT.RField[short].TypeName() == full
    value = field.CreateValue()
    assert value.GetPtr[short]() is value.GetRef[full]()
    assert selected_names("Container33") == ("Container33", "Container33")
    assert selected_names("Container33<>")[1] == "Container33<>"


def test_a_bound_view_keeps_the_object_and_checks_the_requested_type():
    ROOT.gInterpreter.Declare("struct Reading33 { int energy; };")
    model = ROOT.RNTupleModel.Create()
    item = model.MakeField["Reading33"]("hit")
    with ROOT.RNTupleWriter.Recreate(model, "events", "views.root") as writer:
        for number in [4, 5]:
            item.energy = number
            writer.Fill()
    with ROOT.RNTupleReader.Open("events", "views.root") as reader:
        target = ROOT.Reading33()
        view = reader.GetView("hit", target, "Reading33")
        assert view(0) is target and target.energy == 4
        assert view(1) is target and target.energy == 5
        assert reader.GetView("hit", target)(0) is target and target.energy == 4
        with pytest.raises(ROOT.RException, match="incompatible"):
            reader.GetView("hit", target, "double")


def test_a_dictionary_rejects_custom_deleters_only_for_selected_classes(capsys):
    header = Path("unique.hxx")
    header.write_text("""
    struct Delete33 {};
    struct Custom33 { std::unique_ptr<int, Delete33> x; };
    struct Default33 { std::unique_ptr<int, std::default_delete<int>> y; };
    template<class T> using Owned33 = std::unique_ptr<T, std::function<void(T*)>>;
    struct Callback33 { Owned33<int> z; };
    """)
    selection = Path("sel.xml")
    selection.write_text('<lcgdict><class name="Default33" /></lcgdict>')
    assert build_dictionary("Default33", [header], selection=selection).is_file()
    with pytest.raises(GeneratorError):
        build_dictionary("Custom33", [header])
    errors = capsys.readouterr().err
    assert "Custom33::x" in errors and "Delete33" in errors
    assert "Callback33::z" in errors and "function<void(int*)>" in errors
    assert "Default33" not in errors


def test_a_dependent_default_remains_dependent_without_a_fixed_typedef():
    from xrdroot.pycint import translate

    translate("""
    template<class T> struct TraitsFor33 { typedef T Alias; };
    template<class T, class Tag = typename TraitsFor33<T>::Alias> struct Parametric33 {};
    namespace ROOT { namespace Meta { namespace Selection {
      template<class T,class Tag> struct Parametric33 : KeepFirstTemplateArguments<1> {};
      template<class T> struct External33 : KeepFirstTemplateArguments<1> {};
    } } }
    namespace { struct Dummy33 {}; }
    """)
    from xrdroot.pycint.metaselection import _resolved
    from xrdroot.pycxx.ctype import CType

    default = CType("Absent::Type", scope_args=[CType("T")])
    assert _resolved(default, {}) is default


def test_vector_methods_resolve_coordinates_within_the_same_branch():
    from xrdroot.formula.objects import learned

    samples = [{"fX": 3., "fY": 4., "fZ": 12.}, {"fX": 0., "fY": 0., "fZ": 0.}]
    whole = learned({"other": samples[::-1], "vec": samples})
    assert whole.read("vec.Mag", samples).tolist() == [13., 0.]
    assert whole.read("vec.Mag2", samples).tolist() == [169., 0.]
    assert whole.read("vec.Pt", samples).tolist() == [5., 0.]
    # The trigonometric library can round the last bit differently across platforms.
    assert whole.read("vec.Theta", samples) == pytest.approx([0.3947911196997615, 0.])
    assert whole.read("vec.Phi", samples) == pytest.approx([0.9272952180016122, 0.])


def test_a_split_four_vector_keeps_its_spatial_object_and_energy(capsys):
    with ROOT.TFile("vectors.root", "RECREATE"):
        tree = ROOT.TTree("t", "t")
        values = ROOT.TClonesArray("TLorentzVector")
        tree.Branch("ca", values)
        values.AddAt(ROOT.TLorentzVector(1, 2, 3, 42.42), 0)
        values.AddAt(ROOT.TLorentzVector(4, 5, 6, 84.84), 1)
        tree.Fill()
        tree.Write()
    oracle = Path(__file__).parent / "data" / "lorentz-clones-6.40.root"
    with open_root("vectors.root") as ours, open_root(oracle) as reference:
        assert ours["t"].keys() == reference["t"].keys()
        for key in reference["t"].keys():
            assert bytes(ours["t"][key].basket(0).data) == bytes(reference["t"][key].basket(0).data)
    with ROOT.TFile("vectors.root") as file:
        tree = file.Get("t")
        target = ROOT.TClonesArray("TLorentzVector")
        tree.SetBranchAddress("ca", target)
        tree.GetEntry(0)
        assert target.At(0).X() == 1 and target.At(1).E() == 84.84
    frame = ROOT.RDataFrame("t", "vectors.root")
    assert list(frame.Take["ROOT::RVecD"]("ca.fE").GetValue()[0]) == [42.42, 84.84]
    frame.close()
    assert "Branch ca.fE" in capsys.readouterr().err


def test_a_split_spatial_vector_can_also_be_streamed_from_its_members():
    from xrdroot.pyroot.trees.objects import Vector3, _spatial_record

    vector = Vector3()
    point = ROOT.TVector3(3, 4, 5)
    assert _spatial_record(vector, {"fX": 3., "fY": 4., "fZ": 5.}) == vector.entry(point)
    with ROOT.TFile("spatial.root", "RECREATE"):
        tree = ROOT.TTree("t", "t")
        values = ROOT.TClonesArray("TVector3")
        tree.Branch("pts", values)
        values.AddAt(point, 0)
        tree.Fill()
        tree.Write()
    with ROOT.TFile("spatial.root") as file:
        tree = file.Get("t")
        target = ROOT.TClonesArray("TVector3")
        tree.SetBranchAddress("pts", target)
        tree.GetEntry(0)
        assert target.At(0).Z() == 5


def test_a_chain_copies_both_mixed_records_with_matching_leaf_names():
    ROOT.gInterpreter.Declare("struct Pair33 { long long seq; double val; };")
    with ROOT.TFile("pairs.root", "RECREATE") as file:
        tree = ROOT.TTree("tree", "tree")
        a, b = ROOT.Pair33(), ROOT.Pair33()
        a.seq, a.val, b.seq, b.val = 23, 2.5, 24, 4.5
        tree.Branch("a", a, "seq/L:val/D")
        tree.Branch("b", b, "seq/L:val/D")
        tree.Fill()
        file.Write()
    chain = ROOT.TChain("tree")
    chain.Add("pairs.root")
    chain.Merge("copy.root")
    chain.Reset()
    with open_root("copy.root") as file:
        tree = file["tree"]
        assert tree.keys() == ["a.seq", "a.val", "b.seq", "b.val"]
        assert [tree[k].array()[0] for k in tree.keys()] == [23, 2.5, 24, 4.5]


def test_translated_logical_operators_build_a_cut_expression():
    ROOT.gInterpreter.Declare("TCut cuts33(TCut a, TCut b){ return a && !b || b; }")
    combined = ROOT.cuts33(ROOT.TCut("a"), ROOT.TCut("b"))
    assert combined.GetTitle() == "((a)&&(!(b)))||(b)"


def test_a_column_read_through_a_chain_registers_the_file_dictionary_once(capfd):
    # The nested-vector tests declare TwoInts in their interpreter for the life of the process.
    source = Path(__file__).parent / "data" / "nested-vectors-6.40.root"
    read = """
import sys
from xrdroot import pyroot as ROOT
chain = ROOT.TChain("t")
chain.Add(sys.argv[1])
assert chain.Draw("Entry$", "", "goff") == 1
assert chain.Draw("Entry$", "", "goff") == 1
chain.Reset()
"""
    subprocess.run([sys.executable, "-c", read, str(source)], check=True)
    assert capfd.readouterr().err.count("no dictionary for class TwoInts is available") == 1


def test_a_legacy_boolean_with_a_larger_memory_size_has_the_same_streamed_type():
    from xrdroot.pyroot.core.reflection import _differs

    # ROOT's older TLeaf v2 records Bool_t with fSize 4 and the same kBool tag.
    prefix = ("TStreamerBasicType", "fIsRange", "", 18)
    dims = (0, 0, (0, 0, 0, 0, 0))
    old = (*prefix, 4, *dims, "Bool_t", ())
    current = (*prefix, 1, *dims, "bool", ())
    assert not _differs(old, current)
    assert _differs(old, (*prefix[:3], 3, 8, *dims, "Long64_t", ()))
