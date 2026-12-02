"""A branch of a ``std::vector<std::pair<A,B>>``, written member-wise as ROOT collects one."""

import numpy as np
import pytest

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


def test_a_pair_whose_member_is_not_a_number_is_no_row_a_branch_writes():
    """A ``pair<ClassA,int>`` is a container of objects, which this writer does not lay out."""
    with pytest.raises(TypeError):
        from xrdroot.wcolumns import PairsColumn

        PairsColumn("pairs", (("first", "ClassA"), ("second", "i")), 32000, 0)
