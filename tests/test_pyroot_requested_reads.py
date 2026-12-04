"""A key or a branch read into the class the pointer asked for.

The suite's own data-model-evolution shape: one session writes a file whose
``Values`` carries five members - the last three of them gone in the newer
model - and another session, declaring a three-member ``Values`` and a
two-member ``Track``, reads the same file into the classes its pointers name.
``GetObject`` answers the class asked for, a container is rebuilt as the
container asked for - each item the class its element names - and a tree's
branch reads into the declared pointer the same way, the member-wise record
its ``vector<Values>`` member holds read by the checksum of its own head
rather than by the class the reading session declares.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime import Cell

WRITE = r"""
#include <vector>
#include <map>
#include <string>
#include "TFile.h"
#include "TTree.h"

struct Inside {
   Inside() : fA(0),fB(0),fC(0) {}
   int fA;
   int fB;
   int fC;
};

class Values {
public:
   Values() : fX(0),fY(0) {}
   Values(int x, int y) : fX(x),fY(y) {}
   int fX;
   int fY;
   int fWillBeGone;
   Inside fGone;
   TObject subobj;
};

class Holder {
public:
   Holder() : fX(0) {}
   int fX;
   Values fSingle;
   std::vector<int> fVec;
   std::vector<Values> fValues;
   std::map<string,int> fMap;
   void Fill(int seed) {
      fX = seed;
      fSingle.fX = 10*seed+seed;
      fSingle.fY = 2*(10*seed+seed);
      fVec.clear();
      fValues.clear();
      for(int i = 0; i < 10*seed; ++i) {
         fVec.push_back(-i);
         fValues.push_back(Values(100*seed+i,1000*seed+i));
      }
      fMap["one"] = 100*seed;
      fMap["two"] = -200*seed;
   }
};

void requested_write(const char *filename = "requested.root") {
   TFile *f = TFile::Open(filename,"RECREATE");
   Values val(7,9);
   f->WriteObject(&val,"val");
   Holder h;
   h.Fill(1);
   f->WriteObject(&(h.fVec),"vecint");
   f->WriteObject(&(h.fValues),"vec");
   f->WriteObject(&h,"holder");
   TTree *t = new TTree("T","T");
   t->Branch("holder",&h);
   t->Branch("vec",&h.fValues);
   t->Branch("vecint",&h.fVec);
   t->Fill();
   h.Fill(2);
   t->Fill();
   f->Write();
   delete f;
}
"""

#: The newer model the reading session declares: a ``Values`` of three members, a ``Track``
#: of two, and holders whose every member's type changed with the model.
READ = r"""
#include <vector>
#include <list>
#include <set>
#include <map>
#include <string>
#include "TFile.h"

class Values {
public:
   Values() : fX(0),fY(0),fZ(0) {}
   Values(int x, int y) : fX(x),fY(y),fZ(0) {}
   int fX;
   int fY;
   int fZ;
};

class Track {
public:
   Track() : fX(0),fY(0) {}
   Track(float x, float y) : fX(x),fY(y) {}
   float fX;
   float fY;
   bool operator<(const Track &right) const { return fX > right.fX; }
};

class Holder {
public:
   float fX;
   Track fSingle;
   std::vector<float> fVec;
   std::vector<Track> fValues;
   std::map<string,long> fMap;
};

class listHolder {
public:
   float fX;
   Track fSingle;
   std::list<float> fVec;
   std::list<Track> fValues;
   std::map<string,long> fMap;
};

void requested_read() {}
"""


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


@pytest.fixture(autouse=True)
def _written(_fresh):
    run_source(WRITE, "requested_write.C", ("requested.root",))
    run_source(READ, "requested_read.C")


def _file():
    return ROOT.TFile.Open("requested.root", "READ")


def test_a_single_key_read_into_the_class_asked_for_answers_that_class():
    tr = Cell(None, "Track")
    found = _file().GetObject("val", tr)
    assert type(found).__name__ == "Track" and tr.value is found
    assert (found.fX, found.fY) == (7.0, 9.0)


def test_a_container_of_the_old_class_is_rebuilt_as_the_container_asked_for():
    vec = Cell(None, "vector<Track>")
    found = _file().GetObject("vec", vec)
    assert str(found.__cpp_name__) == "vector<Track>"
    assert [(one.fX, one.fY) for one in found] == [(100.0 + i, 1000.0 + i) for i in range(10)]


def test_the_same_container_read_into_a_list_keeps_its_order_and_into_a_set_sorts():
    lst = Cell(None, "list<Track>")
    st = Cell(None, "set<Track>")
    listed, sorted_ = _file().GetObject("vec", lst), _file().GetObject("vec", st)
    assert [one.fX for one in listed] == [100.0 + i for i in range(10)]
    assert [one.fX for one in sorted_] == [109.0 - i for i in range(10)]  # operator<


def test_a_container_of_numbers_read_into_the_container_asked_for_converts_them():
    st = Cell(None, "set<float>")
    found = _file().GetObject("vecint", st)
    assert str(found.__cpp_name__) == "set<float>"
    assert list(found) == [float(-i) for i in range(9, -1, -1)]


def test_a_whole_object_read_into_the_class_asked_for_converts_every_member():
    h = Cell(None, "Holder")
    found = _file().GetObject("holder", h)
    assert type(found).__name__ == "Holder"
    assert (found.fX, found.fSingle.fX, found.fSingle.fY) == (1.0, 11.0, 22.0)
    assert str(found.fVec.__cpp_name__) == "vector<float>"
    assert list(found.fVec) == [float(-i) for i in range(10)]
    assert (found.fValues[0].fX, found.fValues[0].fY) == (100.0, 1000.0)
    assert dict(found.fMap) == {"one": 100, "two": -200}


def test_the_same_object_read_into_a_holder_of_lists_gives_that_shape():
    h = Cell(None, "listHolder")
    found = _file().GetObject("holder", h)
    assert type(found).__name__ == "listHolder"
    assert str(found.fVec.__cpp_name__) == "list<float>"
    assert str(found.fValues.__cpp_name__) == "list<Track>"
    assert [one.fX for one in found.fValues] == [100.0 + i for i in range(10)]


def test_a_tree_branch_read_into_the_declared_pointer_answers_the_class_asked_for():
    tree = _file().Get("T")
    vecbr = Cell(None, "vector<Track>")
    vecintbr = Cell(None, "set<float>")
    h = Cell(None, "listHolder")
    tree.SetBranchAddress("vec", vecbr)
    tree.SetBranchAddress("vecint", vecintbr)
    tree.SetBranchAddress("holder", h)
    tree.GetEntry(0)
    assert [(one.fX, one.fY) for one in vecbr.value] == [
        (100.0 + i, 1000.0 + i) for i in range(10)
    ]
    assert list(vecintbr.value) == [float(-i) for i in range(9, -1, -1)]
    assert type(h.value).__name__ == "listHolder"
    assert [one.fX for one in h.value.fValues] == [100.0 + i for i in range(10)]
    tree.GetEntry(1)
    assert [(one.fX, one.fY) for one in vecbr.value][:2] == [(200.0, 2000.0), (201.0, 2001.0)]


def test_the_memberwise_record_read_by_its_own_checksum_says_nothing(capsys):
    """The file's ``holder`` holds a member-wise ``vector<Values>`` written by the older
    model's five members, where the session declares three: the record's own checksum
    names the layout that wrote it, so the read neither warns nor leaves bytes over."""
    h = Cell(None, "Holder")
    _file().GetObject("holder", h)
    assert "CreateReadMemberWiseActions" not in capsys.readouterr().out
    assert (h.value.fValues[0].fX, h.value.fValues[9].fY) == (100.0, 1009.0)


def test_an_object_of_no_shape_of_the_asked_class_is_left_as_it_is():
    """A vector of numbers asked for as one Track is no conversion this kit makes: the
    found object stands, and the caller's own class names what it really is."""
    tr = Cell(None, "Track")
    found = _file().GetObject("vecint", tr)
    assert str(found.__cpp_name__) == "vector<int>"


def test_a_container_of_containers_asked_for_is_left_as_it_is():
    nested = Cell(None, "vector<vector<int>>")
    found = _file().GetObject("vecint", nested)
    assert str(found.__cpp_name__) == "vector<int>"


def test_a_container_asked_for_of_one_object_is_left_as_it_is():
    one = Cell(None, "vector<Track>")
    found = _file().GetObject("val", one)
    assert type(found).__name__ == "Values"


#: A ``ClassDef``'d class writes a plain version at its member-wise record's head, and the
#: layout is the class in memory's - not the file's - so a class that gained a member since
#: the file was written is warned about and read past, as ROOT reads past it.
VERSIONED = r"""
#include <vector>
#include "TFile.h"
class Noted {
public:
   Noted() : fA(0) {}
   int fA;
   ClassDef(Noted, 1);
};
class Box {
public:
   std::vector<Noted> fItems;
   int fAfter[4];
};
void versioned_write(const char *filename = "versioned.root") {
   TFile *f = TFile::Open(filename,"RECREATE");
   Box box;
   for (int i = 0; i < 3; ++i) {
      Noted one;
      one.fA = 10 + i;
      box.fItems.push_back(one);
   }
   box.fAfter[0] = 7;
   f->WriteObject(&box,"box");
   delete f;
}
"""

GROWN = r"""
#include <vector>
#include "TFile.h"
class Noted {
public:
   Noted() : fA(0), fB(0) {}
   int fA;
   int fB;
   ClassDef(Noted, 1);
};
class Box {
public:
   std::vector<Noted> fItems;
   int fAfter[4];
};
void versioned_read() {}
"""


def test_a_plain_version_head_leaves_the_layout_to_the_class_in_memory(capsys, tmp_path):
    for _ in fresh(tmp_path):
        run_source(VERSIONED, "versioned_write.C", ("versioned.root",))
        run_source(GROWN, "versioned_read.C")
        box = Cell(None, "Box")
        found = ROOT.TFile.Open("versioned.root", "READ").GetObject("box", box)
        out = capsys.readouterr().out
        assert "CreateReadMemberWiseActions" in out and "read too many bytes" in out
        assert [one.fA for one in found.fItems] == [10, 11, 12]


def test_a_checksum_the_file_does_not_record_falls_back_to_the_class_in_memory():
    """The chooser reads the file's layouts once; a checksum the file does not record - a
    record from a vintage it never described - is the class in memory's to read."""
    from xrdroot import interp
    from xrdroot.file import open_root
    from xrdroot.streamers import read_infos

    with open_root("requested.root") as found:
        (layout,) = (info[1] for info in read_infos(found._source) if info[0] == "Values")
        choose = interp._member_wise_choice("Values", found._source, (), [])
        columns, by_memory = choose((0, layout[0]))
        assert columns and not by_memory  # the file's own layout, read cleanly
        assert choose((0, layout[0] ^ 1)) == ([], True)  # an unknown one: memory's answer
