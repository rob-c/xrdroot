"""Read nested vectors across C++ dictionaries, TChains and RNTuple snapshots."""

from pathlib import Path

import pytest

from pyrootsupport import fresh
from xrdroot import open_root
from xrdroot import pyroot as ROOT


@pytest.fixture(autouse=True)
def _session(tmp_path):
    yield from fresh(tmp_path)


def test_stream_aliases_and_template_bases_use_their_full_dictionary_types():
    lookup = ROOT.TClass.GetClass
    stream = lookup("std::stringstream")
    ios = lookup("basic_iostream<char, char_traits<char>>")
    assert ios is lookup("iostream")
    assert stream.GetBaseClass("std::iostream") == ios
    assert stream.GetBaseClass("ostream") == lookup("std::ostream")
    assert lookup("wifstream").GetBaseClass("wios") == lookup("std::wios")
    assert lookup("basic_ios").GetBaseClass("ios_base") is None
    assert lookup("basic_istream<char,Policy>").GetBaseClass("basic_ios<char,Policy>")
    assert lookup("basic_object<int>").GetBaseClass("ios") is None
    assert lookup("basic_ios<char>::char_type").GetName() == "basic_ios<char>::char_type"


def test_normalisation_only_drops_the_default_comparator():
    normal = ROOT.TClassEdit.GetNormalizedName
    assert normal("std::map<int, long, std::less<int>>") == "map<int,long>"
    assert normal("set<char,less<int>>") == "set<char,less<int> >"
    assert normal("set<int,less<int>>") == "set<int>"
    assert normal("map<int,less<int>>") == "map<int,less<int> >"
    assert normal("std::vector<unsigned long long") == "vector<ULong64_t>"


def test_reflection_substitutes_the_arguments_of_a_template_named_at_runtime():
    lookup = ROOT.TClass.GetClass
    ROOT.gInterpreter.Declare("""
    template<class X, class Y> struct Data32 { X x; };
    template<class T, class U> struct Sample32 : Data32<U,T> { T code; };
    bool normal32() {
        std::string n;
        TClassEdit::GetNormalizedName(n,"std::vector<int, std::allocator<int>>::iterator");
        return n == "vector<int>::iterator";
    }
    """)
    assert ROOT.normal32()
    cls = lookup("Sample32<long long,Float16_t>")
    assert cls is lookup("Sample32<Long64_t,Float16_t>")
    assert cls.HasInterpreterInfo() and cls.GetClassInfo()
    assert cls.GetListOfBases().At(0).GetName() == "Data32<Float16_t,Long64_t>"
    assert cls.GetDataMember("code").GetTypeName() == "Long64_t"
    assert not lookup("Sample32<int>").HasInterpreterInfo()


def test_a_templated_member_preserves_its_signed_and_unsigned_64_bit_fields():
    ROOT.gInterpreter.Declare("""
    template <typename T> struct Box32 { T value; };
    struct Container32 { Box32<long long> a; Box32<unsigned long long> b; };
    """)
    obj = ROOT.Container32()
    obj.a.value = -(2**55 + 3)
    obj.b.value = 2**63 + 9
    with ROOT.TFile("wide.root", "RECREATE") as out:
        out.WriteObject(obj, "box")
    with ROOT.TFile("wide.root") as src:
        read = src.Get("box")
        assert read.a.value == obj.a.value and read.b.value == obj.b.value


def test_stack_histograms_release_their_directory_names_at_scope_exit(capsys):
    ROOT.gInterpreter.Declare("""
    void book32() { TH1F h("local32","",10,0,1); h.Fill(0.5); }
    """)
    ROOT.book32()
    ROOT.book32()
    assert not ROOT.gROOT.FindObject("local32")
    assert "Replacing existing" not in capsys.readouterr().err


def _options():
    return ROOT.RDF.RSnapshotOptions(outputFormat=ROOT.RDF.ESnapshotOutputFormat.kRNTuple)


def _fixture():
    # ROOT 6.40.04, rootcling dictionaries, split level zero. Each inner record has
    # a version and checksum, preceded by a bare vector count.
    ROOT.gInterpreter.Declare("struct TwoInts { int a, b; };")
    return str(Path(__file__).parent / "data/nested-vectors-6.40.root")


def test_nested_records_and_numbers_match_cern_baskets_and_import_through_a_chain():
    path = _fixture()
    columns = ["vv", "vvv", "vvti"]
    frame = ROOT.RDataFrame("t", path)
    frame.Snapshot("t", "copy.root", columns).close()
    frame.close()
    with open_root(path) as oracle, open_root("copy.root") as copy:
        for key in columns:
            source = oracle["t"][key]
            target = copy["t"][key]
            assert target.record.classname == source.record.classname
            assert bytes(source.basket(0).data) == bytes(target.basket(0).data)
    chain = ROOT.TChain("t")
    chain.Add(path)
    chain.Add("copy.root")
    joined = ROOT.RDataFrame(chain)
    kind = "ROOT::VecOps::RVec<ROOT::VecOps::RVec<TwoInts>>"
    assert joined.GetColumnType("vvti") == kind
    assert [row[0][1].b for row in joined.Take[kind]("vvti").GetValue()] == [4, 4]
    joined.Snapshot("t", "joined.root", columns, _options()).close()
    joined.close()
    chain.Reset()
    ROOT.Experimental.RNTupleImporter.Create(path, "t", "imported.root").Import()
    for filename, count in (("imported.root", 1), ("joined.root", 2)):
        with ROOT.RNTupleReader.Open("t", filename) as reader:
            assert reader.GetNEntries() == count
            assert reader.GetView("vvti")(count - 1)[0][1].a == 3
            assert list(reader.GetView("vvv")(0)[1][1]) == [7, 8]


def test_computed_records_and_ragged_rows_are_written_to_rntuple():
    _fixture()
    ROOT.gInterpreter.Declare("""
    auto nested32() {
        return ROOT::RDataFrame(2)
            .Define("one", [] { return TwoInts{11,2}; })
            .Define("rows", [] { return RVec<RVec<TwoInts>>{{{1,2},{3,4}},{}}; })
            .Define("nums", [] { return RVec<RVec<int>>{{7,8},{},{4}}; });
    }
    """)
    df = ROOT.nested32()
    out = df.Snapshot("events", "nested.root", ["one", "rows", "nums"], _options())
    assert out.Sum("one.a").GetValue() == 22
    out.close()
    df.close()
    with ROOT.RNTupleReader.Open("events", "nested.root") as reader:
        row = reader.GetView("rows")(1)
        assert row[0][1].a == 3 and not row[1].size()
        assert [list(v) for v in reader.GetView("nums")(0)] == [[7, 8], [], [4]]


def test_a_branch_and_a_record_member_keep_every_nested_vector_count():
    _fixture()
    ROOT.gInterpreter.Declare("""
    struct Bag32 {
        std::vector<std::vector<int>> codes;
        std::vector<std::vector<TwoInts>> entries;
    };
    void write32(){
        TFile file("direct32.root","RECREATE");
        TTree t("t","t");
        std::vector<std::vector<std::vector<TwoInts>>> deep{{{{7,5}}},{}};
        Bag32 bag;
        bag.codes={{3,8},{}};
        bag.entries={{{1,2}}};
        t.Branch("values",&deep,32000,0);
        t.Branch("data",&bag,32000,0);
        t.Fill();
        t.Write();
    }
    """)
    ROOT.write32()
    ROOT.Experimental.RNTupleImporter.Create("direct32.root", "t", "imported.root").Import()
    with ROOT.RNTupleReader.Open("t", "imported.root") as reader:
        assert reader.GetView("values")(0)[0][0][0].b == 5
        bag = reader.GetView("data")(0)
        assert bag.entries[0][0].a == 1
        assert [list(v) for v in bag.codes] == [[3, 8], []]


def test_template_members_keep_their_reduced_precision_streamer_names():
    ROOT.gInterpreter.Declare("""
    template<typename T> struct SampleValue32 { T v; };
    struct Stored32 { SampleValue32<Double32_t> a; SampleValue32<Float16_t> b; };
    """)
    one = ROOT.Stored32()
    one.a.v, one.b.v = 3.5, 2.5
    with ROOT.TFile("sizes.root", "RECREATE") as out:
        out.WriteObject(one, "obj")
    with open_root("sizes.root") as raw:
        names = {"SampleValue32<Double32_t>", "SampleValue32<Float16_t>"}
        assert names <= set(raw._source.streamers())
    with ROOT.TFile("sizes.root") as src:
        obj = src.Get("obj")
        assert (obj.a.v, obj.b.v) == (3.5, 2.5)


def test_worker_rows_reconstruct_objects_only_for_known_classes():
    from xrdroot.pyroot.rdf.objects import kinds

    assert kinds("vector<vector<Missing32>>") is None
    _fixture()
    kind = kinds("vector<vector<TwoInts>>")
    raw = [[[{"a": 123, "b": 7}], []]]
    rows = kind.unpack(raw)
    assert kind.pack(rows) == raw
    assert rows[0][0][0].a == 123


def test_maps_inside_vectors_keep_their_keys_and_declared_values():
    ROOT.gInterpreter.Declare("""
    struct Elem32 { int x; };
    struct Tables32 { std::vector<std::map<int,Elem32>> tables; };
    """)
    one = ROOT.std.map["int", "Elem32"]()
    one[4] = ROOT.Elem32(3)
    obj = ROOT.Tables32()
    obj.tables.push_back(one)
    with ROOT.TFile("tables.root", "RECREATE") as f:
        f.WriteObject(obj, "tables")
    with ROOT.TFile("tables.root") as f:
        assert f.tables.tables[0][4].x == 3
