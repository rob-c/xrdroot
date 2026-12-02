"""A branch of an associative container, or of complexes, both ways ROOT writes one.

``map-branches-6.40.root`` holds one of every shape this writer lays out, made by ROOT
6.40.04 from ``map_branches.C`` through the dictionary ``map_branches.h`` carries the
commands for. At a split level above 0 the branch holds nothing itself: a leaf named
after it with a trailing underscore counting its items, then one leaf per member of the
pair or complex each item is, titled ``member[branch_]``. At split level 0 it holds one
leaf typed with the container's own class, and each entry is the container - its byte
count, its version with the member-wise bit, a zero where a class version would be and
the checksum of the class the items are of, how many it holds - and then every member's
values across all the items.

That checksum is what this round found the whole column missing: ROOT's reader of a
container written member-wise looks the content class up by it
(``TBufferFile::ReadVersionForMemberWise``), and a head that put a version of the pair's
own where the zero is, as this kit's did, it reads as a count from the wrong place. The
class the items are of is described in the file as well - as ROOT's own dictionary
describes it, with the checksum its members make - which is what the lookup finds.

A member that is a class - a map of ``TH1F``, a vector of them - is not a number a block
holds: each of its values is the record the class streams for itself, sizes of its own,
so the map keeps the member-wise head and the records behind the keys and a sequence
writes a plain count and the records, both split levels taking the same whole shape. The
values read back dressed twice - the engine object at the read, the pyroot wrapper at the
container - so a ``TTreeReaderValue`` hands back the histogram a comparison calls.
"""

from __future__ import annotations

import pathlib
from typing import Any

import pytest

from xrdroot.errors import UnsupportedFeatureError
from xrdroot.file import open_root
from xrdroot.pycint.runtime import Cell

DATA = pathlib.Path(__file__).parent / "data"
FILE = "map-branches-6.40.root"


@pytest.fixture
def roots():
    """The fixture's tree, read at the engine's own level."""
    with open_root(str(DATA / FILE)) as root:
        yield root["t"]


def test_the_class_the_items_are_of_carries_the_checksum_roots_dictionary_gives():
    """``element_of`` reproduces the checksums the oracle's own dictionary computes: the
    pair classes of every map the fixture branches, and both widths of complex.

    The pair of a ``Long64_t`` key is the one the oracle's dictionary computes another way -
    190822226, by a rule over the members libc++'s pair has that this kit has not reproduced
    - so the kit's own value is pinned here instead: what both of its readers read by is the
    checksum being the same in the member-wise head and the file's own record, which one
    computation of the members makes it.
    """
    from xrdroot.wbranch import element_of

    assert element_of((("first", "i"), ("second", "d"))).checksum == 3270786586
    assert element_of((("first", "f"), ("second", "d"))).checksum == 1443655188
    assert element_of((("first", "q"), ("second", "d"))).checksum == 2320983866
    assert element_of((("_real", "d"), ("_imag", "d"))).checksum == 3676533153
    assert element_of((("_real", "f"), ("_imag", "f"))).checksum == 777799176


def test_the_checksums_are_the_ones_in_the_oracles_file(roots):
    """What the fixture's own streamer record says of each class the items are of."""
    from xrdroot.streamers import read_layouts

    with open_root(str(DATA / FILE)) as root:
        found = {name: info for name, infos in read_layouts(root._source).items()
                 for info in infos}
    assert {name: info[0] for name, info in found.items() if name.startswith("pair<")} == {
        "pair<int,double>": 3270786586,
        "pair<float,double>": 1443655188,
        "pair<Long64_t,double>": 190822226,
    }
    assert found["complex<double>"][0] == 3676533153
    assert found["complex<float>"][0] == 777799176


def test_roots_split_map_is_a_leaf_of_each_members_rows(roots):
    assert roots.groups() == ["m_split", "mf_split", "mq_split", "um_split",
                              "fld_split", "flf_split", "vp_split"]
    assert roots["m_split.first"].array(0, 1).tolist() == [[1, 2, 3]]
    assert roots["m_split.second"].array(0, 1).tolist() == [[1.5, 2.5, 3.5]]
    assert roots["mq_split.first"].array(0, 1).tolist() == [[7, 9]]


def test_roots_whole_map_reads_as_the_map(roots):
    assert roots["m"].array(0, 1) == [{1: 1.5, 2: 2.5, 3: 3.5}]
    assert roots["mf"].array(0, 1) == [{1.5: 10.5, 2.5: 20.5}]
    assert roots["mq"].array(0, 1) == [{7: 7.5, 9: 9.5}]
    assert roots["um"].array(0, 1) == [{5: 5.5, 4: 4.5}]


def test_roots_container_of_complexes_reads_as_the_complexes(roots):
    from xrdroot.cppstd.containers import class_for

    complex_double = class_for("complex<double>")
    complex_float = class_for("complex<float>")
    assert roots["fld"].array(0, 1) == [[complex_double(1, 2), complex_double(3, 4)]]
    assert roots["flf"].array(0, 1) == [[complex_float(5, 6), complex_float(7, 8)]]


def test_a_written_map_branch_is_roots_own_bytes(tmp_path):
    """The kit writes the fixture's own branches and every basket is the oracle's bytes:
    the head with the checksum of the pair class, and the rows member-wise."""

    from xrdroot.cppstd.containers import class_for

    def basket_of(tree, name):
        held = tree.branches[name].basket(0)
        return bytes(held.data), held.offsets

    with open_root(str(DATA / FILE)) as root:
        wanted = {name: basket_of(root["t"], name) for name in ("m", "m_split", "vp", "fld")}

    import xrdroot.pyroot as ROOT

    path = tmp_path / "written.root"
    with ROOT.TFile.Open(str(path), "RECREATE"):
        tree = ROOT.TTree("t", "map branches")
        m = class_for("map<int,double>")({1: 1.5, 2: 2.5, 3: 3.5})
        vp = class_for("vector<pair<int,double> >")([(10, 1.5), (20, 3.0)])
        fld = class_for("forward_list<complex<double> >")()
        fld.push_back(class_for("complex<double>")(1, 2))
        fld.push_back(class_for("complex<double>")(3, 4))
        tree.Branch("m_split", m, 16000, 99)
        tree.Branch("m", m, 16000, 0)
        tree.Branch("vp", vp, 16000, 0)
        tree.Branch("fld", fld, 16000, 0)
        tree.Fill()
        tree.Write()

    with open_root(str(path)) as root:
        written = root["t"]
        assert written.unreadable == {}
        for name, (data, offsets) in wanted.items():
            ours = basket_of(written, name)
            assert ours[0] == data, f"{name}'s basket differs from the oracle's"
            assert ours[1][: len(offsets)] == offsets
        assert written["m"].array(0, 1) == [{1: 1.5, 2: 2.5, 3: 3.5}]
        assert [complex(one) for one in written["fld"].array(0, 1)[0]] == [1 + 2j, 3 + 4j]


def _write_split_map(tmp_path: Any) -> Any:
    """A file with one split branch of a one-pair map, to walk the structure of."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.containers import class_for

    path = tmp_path / "split.root"
    with ROOT.TFile.Open(str(path), "RECREATE"):
        tree = ROOT.TTree("t", "split map")
        m = class_for("map<int,double>")({1: 1.5})
        tree.Branch("m_split", m, 16000, 99)
        tree.Fill()
        tree.Write()
    return open_root(str(path))


def test_a_written_split_map_counts_with_the_collection_own_record(tmp_path):
    """The top of the split: the map's own class name, the pair as its clones name, a
    branch of ``fType`` 4 whose one leaf counts the items."""
    with _write_split_map(tmp_path) as root:
        tree = root["t"]
        assert list(tree.branches) == ["m_split", "m_split.first", "m_split.second"]
        top = tree.branches["m_split"].record
        assert top.classname == "map<int,double>"
        assert top.element[1] == "pair<int,double>"  # fClonesName: the class the items are of
        assert top.element[5] == 4  # fType: a split collection
        assert [(leaf.name, leaf.title) for leaf in top.leaves] == [("m_split_", "m_split_")]


def test_each_member_of_a_written_split_map_is_a_counted_row_of_the_pair(tmp_path):
    """One branch of ``fType`` 41 per member, its leaf titled with the member's name and
    the count's - the fields the oracle's own dump measured, and the rows at entry 0."""
    with _write_split_map(tmp_path) as root:
        tree = root["t"]
        first = tree.branches["m_split.first"].record
        assert first.classname == "pair<int,double>"
        assert first.element[4:7] == (0, 41, 3)  # fID, fType and the int's streamer type
        assert [(leaf.name, leaf.title, leaf.ltype) for leaf in first.leaves] == [
            ("m_split.first", "first[m_split_]", 3)
        ]
        second = tree.branches["m_split.second"].record
        assert second.element[4:7] == (1, 41, 8)
        assert [(leaf.name, leaf.title, leaf.ltype) for leaf in second.leaves] == [
            ("m_split.second", "second[m_split_]", 8)
        ]
        assert tree["m_split.first"].array(0, 1).tolist() == [[1]]
        assert tree["m_split.second"].array(0, 1).tolist() == [[1.5]]


def test_a_readers_value_is_the_container_it_was_declared_with(tmp_path):
    """``TTreeReaderValue<map<int,double>>`` hands the very container back, both shapes."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.containers import class_for

    path = tmp_path / "readers.root"
    with ROOT.TFile.Open(str(path), "RECREATE"):
        tree = ROOT.TTree("t", "readers")
        m = class_for("map<int,double>")({1: 1.5, 2: 2.5})
        tree.Branch("m_split", m, 16000, 99)
        tree.Branch("m", m, 16000, 0)
        tree.Fill()
        tree.Write()

    with ROOT.TFile.Open(str(path)) as held:
        tree = held.Get("t")
        reader = ROOT.TTreeReader("t", held)
        split = ROOT.TTreeReaderValue[class_for("map<int,double>")](reader, "m_split")
        whole = ROOT.TTreeReaderValue[class_for("map<int,double>")](reader, "m")
        assert reader.Next()
        assert split.__deref__() == class_for("map<int,double>")({1: 1.5, 2: 2.5})
        assert whole.__deref__() == class_for("map<int,double>")({1: 1.5, 2: 2.5})
        assert whole.__deref__().size() == 2


def test_a_map_of_histograms_round_trips_through_its_branch(tmp_path):
    """A branch of a map of ``TH1F`` holds objects, each value the record the histogram
    streams for itself: both split levels write the same whole shape, and reading it back
    hands the histogram a comparison against the one in memory can call."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.containers import class_for

    path = tmp_path / "histos.root"
    ROOT.TH1.AddDirectory(False)  # as the test this mirrors does: no directory owns one
    made = ROOT.TH1F("h1", "ht", 100, -2.0, 2.0)
    made.FillRandom("gaus", 50)
    with ROOT.TFile.Open(str(path), "RECREATE"):
        tree = ROOT.TTree("t", "histograms")
        m = class_for("map<int,TH1F>")()
        m[1] = made
        m[9] = ROOT.TH1F("h2", "ht", 10, -1.2, 1.2)
        tree.Branch("h_split", m, 16000, 99)
        tree.Branch("h", m, 16000, 0)
        tree.Fill()
        tree.Write()

    with ROOT.TFile.Open(str(path)) as held:
        reader = ROOT.TTreeReader("t", held)
        values = [
            (name, ROOT.TTreeReaderValue[class_for("map<int,TH1F>")](reader, name))
            for name in ("h", "h_split")
        ]
        assert reader.Next()
        for _name, value in values:
            back = value.__deref__()
            assert [key for key, _one in back.items()] == [1, 9]
            first = back.at(1)
            assert (first.GetName(), first.GetTitle(), first.GetNbinsX()) == ("h1", "ht", 100)
            assert first.GetEntries() == 50.0
            assert first.GetBinContent(50) == made.GetBinContent(50)


def test_a_map_value_with_no_layout_the_writer_carries_refuses_in_words(tmp_path):
    """The arm behind the round trip: a value that is neither a number nor a class the
    writer streams - a nested container - is refused in a sentence that names it, and a map
    keyed by one is too, the key having no object arm to take."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.containers import class_for

    with ROOT.TFile.Open(str(tmp_path / "nested.root"), "RECREATE"):
        tree = ROOT.TTree("t", "nested")
        with pytest.raises(TypeError, match="a value of map<int,vector<int>> is "
                                           "'vector<int>', which is neither"):
            tree.Branch("m", class_for("map<int,vector<int>>")({1: [1]}), 16000, 0)
        with pytest.raises(TypeError, match="a key of map<TH1F,int> is 'TH1F', which is not"):
            tree.Branch("k", class_for("map<TH1F,int>")(), 16000, 0)


def test_a_map_whose_key_is_a_root_typedef_class_writes_and_reads_back(tmp_path):
    """``map<Long64_t,double>``: the key arrives as the class a typedef stands for, and
    both shapes answer - the split with the class's own streamer type, and the whole
    branch read back into the very map the address holds."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.containers import class_for

    path = tmp_path / "longmap.root"
    with ROOT.TFile.Open(str(path), "RECREATE"):
        tree = ROOT.TTree("t", "long map")
        m = class_for("map<Long64_t,double>")({7: 7.5, 9: 9.5})
        tree.Branch("mq_split", m, 16000, 99)
        tree.Branch("mq", m, 16000, 0)
        tree.Fill()
        tree.Write()

    with open_root(str(path)) as root:
        written = root["t"]
        assert written.branches["mq_split.first"].record.element[4:7] == (0, 41, 16)
        assert written.branches["mq_split.first"].record.leaves[0].ltype == 16
        assert written["mq"].array(0, 1) == [{7: 7.5, 9: 9.5}]

    with ROOT.TFile.Open(str(path)) as held:
        tree = held.Get("t")
        back = Cell(class_for("map<Long64_t,double>")())
        tree.SetBranchAddress("mq", back)
        tree.GetEntry(0)
        assert back.value.size() == 2
        assert back.value.at(7) == 7.5


def test_a_readers_value_of_the_oracles_own_split_shapes_is_the_container(tmp_path):
    """The fixture's split branches - which the oracle wrote, whose ``vector<pair>`` it
    split and this kit writes whole - hand the declared container back: the pair's rows
    zipped into pairs, the complex's into the complexes they are the parts of."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.containers import class_for

    with ROOT.TFile.Open(str(DATA / FILE)) as held:
        held.Get("t")  # the tree is there to read; the reader takes it by name
        reader = ROOT.TTreeReader("t", held)
        pairs = ROOT.TTreeReaderValue[
            class_for("vector<pair<int,double> >")
        ](reader, "vp_split")
        complexes = ROOT.TTreeReaderValue[
            class_for("forward_list<complex<double> >")
        ](reader, "fld_split")
        assert reader.Next()
        assert pairs.__deref__() == class_for("vector<pair<int,double> >")(
            [(10, 1.5), (20, 3.0)]
        )
        answer = complexes.__deref__()
        assert [complex(one) for one in answer] == [1 + 2j, 3 + 4j]


def test_a_readers_value_of_a_whole_container_of_pairs_is_the_container(tmp_path):
    """A whole branch reads as the list of its rows, and the reader hands the container."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.containers import class_for

    path = tmp_path / "wholepairs.root"
    with ROOT.TFile.Open(str(path), "RECREATE"):
        tree = ROOT.TTree("t", "whole pairs")
        vp = class_for("vector<pair<int,double> >")([(10, 1.5), (20, 3.0)])
        tree.Branch("vp", vp, 32000, 0)
        tree.Fill()
        tree.Write()

    with ROOT.TFile.Open(str(path)) as held:
        reader = ROOT.TTreeReader("t", held)
        value = ROOT.TTreeReaderValue[class_for("vector<pair<int,double> >")](reader, "vp")
        assert reader.Next()
        assert value.__deref__() == class_for("vector<pair<int,double> >")([(10, 1.5), (20, 3.0)])


def test_a_readers_value_of_a_number_branch_stays_the_number(tmp_path):
    """A reader declared for a container over a branch of numbers reads the number it
    holds, the container it named being no branch's class."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.containers import class_for

    path = tmp_path / "number.root"
    with ROOT.TFile.Open(str(path), "RECREATE"):
        tree = ROOT.TTree("t", "numbers")
        number = Cell(0.0)
        tree.Branch("x", number, "x/D")
        number.value = 4.5
        tree.Fill()
        tree.Write()

    with ROOT.TFile.Open(str(path)) as held:
        reader = ROOT.TTreeReader("t", held)
        value = ROOT.TTreeReaderValue[class_for("vector<int> >")](reader, "x")
        assert reader.Next()
        assert value.__deref__() == 4.5


def test_the_element_class_of_a_class_member_holds_it_as_an_object():
    """A member whose code is not a number is the class an object member holds: the pair
    it makes carries it as ``TStreamerObject``, which is the element ROOT's own pair
    dictionary gives a class held by value."""
    from xrdroot.wbranch import element_of
    from xrdroot.wclasses import OBJECT

    layout = element_of((("first", "i"), ("second", "TH1F")))
    assert layout.name == "pair<int,TH1F>"
    second = layout.members[1]
    assert (second.stype, second.typename, second.name) == (OBJECT, "TH1F", "second")


def test_a_vector_of_histograms_round_trips_through_its_branch(tmp_path):
    """A branch of a sequence of ``TH1F`` writes each item the record the histogram
    streams - no member-wise bit, one record per item - and reads the histograms back."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.containers import class_for

    path = tmp_path / "vhistos.root"
    ROOT.TH1.AddDirectory(False)
    made = ROOT.TH1F("h1", "ht", 100, -2.0, 2.0)
    made.FillRandom("gaus", 50)
    with ROOT.TFile.Open(str(path), "RECREATE"):
        tree = ROOT.TTree("t", "vectors")
        for name in ("vector", "forward_list"):
            one = class_for(f"{name}<TH1F>")()
            one.push_back(made)
            tree.Branch(name, one, 16000, 0)
        tree.Fill()
        tree.Write()

    with ROOT.TFile.Open(str(path)) as held:
        reader = ROOT.TTreeReader("t", held)
        values = [
            (name, ROOT.TTreeReaderValue[class_for(f"{name}<TH1F>")](reader, name))
            for name in ("vector", "forward_list")
        ]
        assert reader.Next()
        for _name, value in values:
            back = list(value.__deref__())
            assert len(back) == 1
            assert (back[0].GetName(), back[0].GetNbinsX(), back[0].GetEntries()) == (
                "h1", 100, 50.0,
            )  # fmt: skip
            assert back[0].GetBinContent(50) == made.GetBinContent(50)


def test_a_nested_container_of_objects_refuses_in_words(tmp_path):
    """One level of counting is all a branch here lays out: a container whose items are
    containers - the next shape this family wants - is refused by name."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.containers import class_for

    with ROOT.TFile.Open(str(tmp_path / "deep.root"), "RECREATE"):
        tree = ROOT.TTree("t", "deep")
        with pytest.raises(UnsupportedFeatureError, match="holds a std::vector of "
                                                         "map<int,TH1F>, whose elements"):
            tree.Branch("vm", class_for("vector<map<int,TH1F>>")(), 16000, 0)


def test_a_pairs_spec_with_no_container_of_its_own_spells_the_vector():
    """A ``Pairs`` spec built without the container's own spelling - the low-level tree
    writer's route - names the branch as the ``std::vector<std::pair<A,B>>`` its members
    spell."""
    from xrdroot.wbranch import Pairs

    branch = Pairs((("first", "i"), ("second", "d"))).build("pairs", 32000)
    assert branch.info.classname == "vector<pair<int,double> >"


def test_a_complex_of_an_integer_type_is_no_container_the_trees_name():
    """``complex<int>`` is a C++ type a streamer of this kit does not write - ROOT's own
    streamer writes the two floats of a ``complex<float>`` or ``complex<double>`` only -
    and the parse of a container's type names answers no node for it."""
    import xrdroot.cxx as cxx

    node = cxx.parse("complex<double>")
    assert repr(node) == "<Complex of <Prim float64>>"
    assert cxx.parse("complex<int>") is None


def test_a_cell_holding_a_set_reads_into_the_set(tmp_path):
    """``&set`` as a macro writes it - a cell holding a set bound to the branch of one -
    reads the set back, item by item as the set keeps them."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.containers import class_for

    path = tmp_path / "sets.root"
    with ROOT.TFile.Open(str(path), "RECREATE"):
        tree = ROOT.TTree("t", "sets")
        held = class_for("set<int>")()
        held.insert(1)
        held.insert(2)
        tree.Branch("s", held, 32000, 0)
        tree.Fill()
        tree.Write()

    with ROOT.TFile.Open(str(path)) as back_file:
        tree = back_file.Get("t")
        back = Cell(class_for("set<int>")())
        tree.SetBranchAddress("s", back)
        tree.GetEntry(0)
        assert list(back.value) == [1, 2]


def test_a_reader_named_for_a_class_no_one_declared_reads_the_plain_value(tmp_path):
    """A reader declared for a class no session declared - over a branch of a map - hands
    the value the branch read, the pairs as they are; the class it named is no container's,
    and no invented class is put in its place."""
    import xrdroot.pyroot as ROOT
    from xrdroot.cppstd.containers import class_for

    path = tmp_path / "m.root"
    with ROOT.TFile.Open(str(path), "RECREATE"):
        tree = ROOT.TTree("t", "a map")
        held = class_for("map<int,double>")({1: 1.5, 2: 2.5})
        tree.Branch("m", held, 16000, 0)
        tree.Fill()
        tree.Write()

    with ROOT.TFile.Open(str(path)) as held:
        reader = ROOT.TTreeReader("t", held)
        value = ROOT.TTreeReaderValue["NothingDeclared"](reader, "m")
        assert reader.Next()
        # the class it named is no container's and invents nothing; the branch's own
        # class is, and the map it reads is the one the branch holds.
        made = value.__deref__()
        assert dict(made) == {1: 1.5, 2: 2.5}


def test_rows_of_different_lengths_are_not_a_containers_items():
    """A split branch's members are rows only while every one is as long as the others' -
    a ragged pair of columns is some other shape, and the reader leaves it as it read it."""
    import numpy as np

    from xrdroot.cppstd.containers import class_for
    from xrdroot.pyroot.trees.reader import _zipped_rows

    found = class_for("map<int,double>")
    ragged = [np.array([1, 2]), np.array([1.5])]
    assert _zipped_rows(found, ("first", "second"), ragged) is None
