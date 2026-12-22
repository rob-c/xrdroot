"""RNTuple dictionaries survive the transition from one class version to another."""

from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint.library.build import build_dictionary
from xrdroot.pyroot.ntuple.streaming import encode


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def test_a_streamed_base_uses_the_on_file_member_order_and_the_new_dictionary():
    header, link = Path("event.hxx"), Path("selection.h")
    header.write_text("""
        struct StreamerBase { int fBase = 0; virtual ~StreamerBase() = default;
            ClassDef(StreamerBase, 2)
        };
        struct StreamerDerived : public StreamerBase { int fSecond = 20; int fFirst = 10;
            ClassDefOverride(StreamerDerived, 3)
        };
        struct StreamerContainer { std::unique_ptr<StreamerBase> fPtr;
            ClassDefNV(StreamerContainer, 2)
        };
        struct Event { StreamerContainer fField; int fY = 42;
            ClassDefNV(Event, 3)
        };
    """)
    link.write_text("""
        #pragma link C++ class StreamerBase+;
        #pragma link C++ class StreamerDerived+;
        #pragma link C++ options = rntupleStreamerMode(true) class StreamerContainer+;
        #pragma link C++ class Event+;
        #pragma read sourceClass="StreamerBase" source="int fBase;" version="[2]" \
        targetClass="StreamerBase" target="fBase" \
        code="{ fBase = onfile.fBase + 1000; }"
    """)
    lib = build_dictionary("EventReader", [header], linkdef=link)
    assert ROOT.gSystem.Load(str(lib)) == 0
    assert ROOT.TClass.GetClass("StreamerContainer").GetCheckSum() == 2499333481
    model = ROOT.RNTupleModel.Create()
    model.MakeField["Event"]("event")
    assert isinstance(model.GetConstField("event.fField"), ROOT.RStreamerField)
    path = Path(__file__).parent / "data" / "streamed-event-6.40.root"
    with ROOT.RNTupleReader.Open("ntpl", str(path)) as reader:
        field = reader.GetModel().GetConstField("event.fField")
        assert isinstance(field.Clone("copy"), ROOT.RStreamerField)
        event = reader.GetModel().GetDefaultEntry().GetPtr["Event"]("event")
        reader.LoadEntry(0)
        assert event.fY == 42
        child = event.fField.fPtr
        assert isinstance(child, ROOT.StreamerDerived)
        assert (child.fBase, child.fFirst, child.fSecond) == (1000, 1, 2)


@pytest.mark.parametrize("entries", [0, 3])
def test_a_streamed_field_can_share_a_type_with_a_native_field(entries):
    ROOT.gInterpreter.Declare("struct PackedHit { int energy = 7; };")
    model = ROOT.RNTupleModel.Create()
    field = ROOT.RStreamerField("hit", "PackedHit")
    assert field.kind().width is None
    model.AddField(field)
    hit = model.GetDefaultEntry().GetPtr["PackedHit"]("hit")
    model.MakeField["PackedHit"]("plain")
    assert model.EstimateWriteMemoryUsage() > 0
    with ROOT.RNTupleWriter.Recreate(model, "hits", "hits.root") as writer:
        for i in range(entries):
            hit.energy = i
            assert writer.Fill() > 0
            writer.CommitCluster()
    with ROOT.RNTupleReader.Open("hits", "hits.root") as reader:
        model = reader.GetModel()
        assert isinstance(model.GetConstField("hit"), ROOT.RStreamerField)
        assert not isinstance(model.GetConstField("plain"), ROOT.RStreamerField)
        assert reader.GetNEntries() == entries
        bound = model.GetDefaultEntry().GetPtr["PackedHit"]("hit")
        view = reader.GetView["PackedHit"]("hit")
        for i in reversed(range(entries)):
            reader.LoadEntry(i)
            assert bound.energy == view(i).energy == i
    with pytest.raises(UnsupportedFeatureError, match="class dictionary"):
        encode(42)


def test_a_cached_alias_preserves_the_source_entry_after_filtering():
    df = ROOT.RDataFrame(6).Alias("source", "rdfentry_").Filter("source % 2 == 1")
    saved = df.Cache(["source"])
    assert df.GetNRuns() == 0
    assert saved.AsNumpy()["source"].tolist() == [1, 3, 5]
    assert saved.Sum("source").GetValue() == 9
    assert df.GetNRuns() == 1


def _write_count(i, capsys):
    holder = ROOT.DetectorCount()
    path = f"counts{i}.root"
    with ROOT.TFile(path, "RECREATE") as handle:
        tree = ROOT.TTree("events", "")
        tree.Branch("detector", holder, "pulses/I")
        holder.pulses = i
        tree.Fill()
        holder.pulses = i + 1
        tree.Show()
        shown = capsys.readouterr().out.splitlines()
        assert shown[0] == "======> EVENT:-1"
        assert shown[1].split() == ["pulses", "=", str(i + 1)]
        assert tree.GetReadEntry() == -1 and tree.GetEntries() == 1
        handle.Write()
    return path


def test_a_chain_rebinds_a_single_struct_member_and_clones_its_leaf_name(capsys):
    ROOT.gInterpreter.Declare("struct DetectorCount { int pulses = 0; };")
    chain = ROOT.TChain("events")
    for i in (4, 8):
        path = _write_count(i, capsys)
        chain.Add(path)
    target = ROOT.DetectorCount()
    assert chain.SetBranchAddress("detector", target) == 0
    for entry in (1, 0, 1):
        assert chain.GetEntry(entry) > 0
        assert target.pulses == [4, 8][entry]
    with ROOT.TFile("clone.root", "RECREATE") as handle:
        chain.CloneTree()
        handle.Write()
    with ROOT.TFile("clone.root") as handle:
        clone = handle.Get("events")
        assert clone.GetBranch("detector").GetListOfLeaves().At(0).GetName() == "pulses"
        assert clone.SetBranchAddress("detector", target) == 0
        clone.GetEntry(0)
        assert target.pulses == 4


def test_rdf_resolves_an_array_leaf_whose_name_includes_its_dimensions():
    from types import SimpleNamespace

    from xrdroot.pyroot.rdf.treeutils import _leaf_in_branch

    leaves = [
        SimpleNamespace(GetName=lambda: "x[2]", GetTitle=lambda: "x[2]/I"),
        SimpleNamespace(GetName=lambda: "y[3]", GetTitle=lambda: "y[3]/D"),
    ]
    branch = SimpleNamespace(GetLeaf=lambda name: None, GetListOfLeaves=lambda: leaves)
    assert _leaf_in_branch(branch, "y") is leaves[1]


def test_container_patterns_keep_explicit_wrappers_and_nested_template_arguments():
    from xrdroot.pycint.library import build, manifest

    header, selection = Path("wrapped.hxx"), Path("wrapped.xml")
    header.write_text("""
        namespace detector { template<class T> class Packet {}; }
        struct DetectorHit {};
        struct Fragments {
            std::vector<std::unique_ptr<DetectorHit>> hits;
            std::vector<float> times;
        };
    """)
    selection.write_text("""
        <rootdict>
          <class name="detector::Packet<std::vector<std::unique_ptr<DetectorHit>>>" />
          <class pattern="Detector*" />
          <class pattern="std::vector<*" />
          <exclusion><class name="std::vector<float>" /></exclusion>
        </rootdict>
    """)
    library = build_dictionary("ReadHits", [header], selection=selection)
    names = manifest.read(library).selected
    assert "vector<unique_ptr<DetectorHit>>" in names
    assert "DetectorHit" in names and "vector<float>" not in names
    assert all(name.count("<") == name.count(">") for name in names)
    assert ROOT.gSystem.Load(str(library)) == 0
    wrapper = "detector::Packet<vector<unique_ptr<DetectorHit>>>"
    assert ROOT.TClass.GetClass(wrapper).HasDictionary()
    assert build._template_arguments("float; int x", 0) == ""
    assert build._template_arguments("int", 0) == ""
