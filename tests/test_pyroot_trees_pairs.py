"""A branch of a ``std::vector<std::pair<A,B>>``, written member-wise as ROOT collects one."""

import struct

import numpy as np

import xrdroot
from xrdroot.cppstd.objects import Pair
from xrdroot.pyroot import ROOT
from xrdroot.pyroot.trees.addresses import _pair_members


def _filled(rows=3):
    vector = ROOT.std.vector("pair<int,double>")()
    for index in range(rows):
        vector.push_back(Pair(index * 10, index * 1.5))
    return vector


def test_a_vector_of_pairs_says_which_two_members_it_holds():
    """The codes have to be known before an entry exists: ROOT lays the rows out member-wise."""
    assert _pair_members("pair<int,double>") == (("first", "i"), ("second", "d"))
    assert _pair_members("int") == ()
    assert _pair_members("pair<ClassA,int>") == ()
    assert _pair_members("pair<int>") == ()


def test_a_vector_of_pairs_reads_and_writes_its_rows(tmp_path):
    """ROOT writes one count per entry and then every member of every element, in two blocks."""
    path = str(tmp_path / "pairs.root")
    vector = _filled()
    written = ROOT.TFile(path, "RECREATE")
    tree = ROOT.TTree("TestTree", "")
    tree.Branch("TestVectorP", vector)
    tree.Fill()
    tree.Write()
    written.Close()

    tree = xrdroot.open_root(path)["TestTree"]
    assert tree.arrays(["TestVectorP"]) == {"TestVectorP": [[(0, 0.0), (10, 1.5), (20, 3.0)]]}


def test_a_branch_of_pairs_is_one_leaf_of_the_container(tmp_path):
    """ROOT writes such a branch whole: one ``TLeafElement`` whose type is the container."""
    path = str(tmp_path / "named.root")
    written = ROOT.TFile(path, "RECREATE")
    tree = ROOT.TTree("TestTree", "")
    branch = tree.Branch("TestVectorP", _filled())
    tree.Fill()
    tree.Write()
    written.Close()

    assert len(branch.GetListOfLeaves()) == 1
    assert branch.GetListOfLeaves()[0].GetName() == "TestVectorP"


def test_a_pair_column_packs_one_entry_at_a_time():
    """The column lays a row out on its own, which is what a ``Fill`` of one entry asks for.

    The head is ROOT's own, as ``TBufferFile::WriteVersionMemberWise`` writes it for a
    content class with no class version: a zero where one would be, then the checksum of
    the ``pair<int,double>`` the rows are - 3270786586, measured on the 6.40 oracle's own
    file and reproduced by the kit's checksum of the pair's members.
    """
    from xrdroot.wcolumns import PairsColumn

    column = PairsColumn("pairs", (("first", "i"), ("second", "d")), 32000, 3270786586)
    packed = column.pack([Pair(7, 0.5)])
    assert packed[:4] == bytes.fromhex("40000018")
    assert packed[4:6] == bytes.fromhex("400a")
    assert packed[6:8] == bytes.fromhex("0000")
    assert packed[8:12] == bytes.fromhex("c2f43e1a")
    assert packed[12:16] == bytes.fromhex("00000001")
    assert packed[16:] == np.asarray([7], dtype=">i4").tobytes() + np.asarray(
        [0.5], dtype=">f8"
    ).tobytes()


def test_a_pairs_column_packs_the_records_a_held_member_holds():
    """A member that is a class is not a number a block holds: the column separates it from
    the numbered members, and the entry it packs carries each item's value as the record the
    class streams - measured, not counted, in the entry's size."""
    from xrdroot.wbranch import element_of
    from xrdroot.wcolumns import PairsColumn, RecordsColumn

    made = xrdroot.Histogram.of(ROOT.TH1F("h1", "ht", 10, -1.0, 1.0))
    column = PairsColumn("pairs", (("first", "i"), ("second", "TH1F")), 32000,
                         element_of((("first", "i"), ("second", "TH1F"))).checksum)
    assert column.itemsize == 4  # the first member alone: the class's records are measured
    assert [name for name, _code in column.held] == ["second"]
    packed, sizes = column.pack_many([[Pair(1, made)]])
    assert sizes[0] == 16 + 4 + len(xrdroot.writer.object_payload(made)[1])
    assert struct.unpack(">I", packed[:4])[0] & 0x40000000  # the byte count says it is one
    assert packed[16:20] == struct.pack(">i", 1)  # every key, then every held value's record
    one = RecordsColumn("v", 32000).pack([made])  # a sequence of one class: count and records
    assert struct.unpack(">IHI", one[:10]) == ((len(one) - 4) | 0x40000000, 10, 1)
    assert one[10:] == xrdroot.writer.object_payload(made)[1]


def test_the_members_a_nested_containers_own_entry_is_laid_out_by() -> None:
    """The spelling a branch's address names is read before a single entry exists: a map's
    pair of members, a sequence's one class or container - and the shapes no record holds
    answer none, which the caller refuses in words rather than writing."""
    from xrdroot.wcolumns import nested_members

    assert nested_members("map<int,TH1F>") == (("first", "i"), ("second", "TH1F"))
    assert nested_members("vector<TH1F>") == (("", "TH1F"),)
    # A part with brackets of its own splits around them: the item a sequence of maps holds.
    assert nested_members("vector<map<int,TH1F>>") == (("", "map<int,TH1F>"),)
    # No record holds these: a sequence of numbers, a string, an array whose second
    # argument is a size - the shapes the column build refuses by name.
    assert nested_members("vector<int>") is None
    assert nested_members("vector<string>") is None
    assert nested_members("array<int,3>") is None
