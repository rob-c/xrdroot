"""A clone of a split object branch, as ``ROOT``'s own clone re-branches it.

``TTree::CloneTree`` of a tree holding an object of a class the session declares
writes the deep branch tree the source's file had: ROOT's clone shares the source's
branch addresses and re-streams the object at ``Fill``, so the file it writes is
the one the class's own dictionary makes, not a flat column per leaf
(roottest/root/io/tree/copy). Where no address was bound, each member's own column
answers instead, and a member no column holds - a string, a collection - is
refused unless the object is there to stream it.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime import Cell


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


#: The classes the family declares, as ``classes.C`` declares its own: a base with no
#: members of its own below ``TObject``, and one with a string only an object answers.
#: Each source ends with its own writer, the family's ``write.C`` shape.
EMCL = r"""
#include "TFile.h"
#include "TTree.h"
class PhysObj : public TObject {
public:
   ClassDefOverride(PhysObj,1)
};
class Emcl : public PhysObj {
public:
   int e;
   Emcl() : e(0) {}
   ClassDefOverride(Emcl,1)
};
void write_one(const char *name) {
   Emcl *e = new Emcl;
   e->e = 2;
   TFile *file = new TFile(name,"RECREATE");
   TTree *tree = new TTree("T","T");
   tree->Branch("emcl","Emcl",&e);
   tree->Fill();
   file->Write();
   file->Close();
}
"""

#: The same, with a ``TRef`` naming the object, so its word names a process too.
POINTED = r"""
#include "TFile.h"
#include "TTree.h"
#include "TRef.h"
class PhysObj : public TObject {
public:
   ClassDefOverride(PhysObj,1)
};
class Emcl : public PhysObj {
public:
   int e;
   Emcl() : e(0) {}
   ClassDefOverride(Emcl,1)
};
void write_one(const char *name) {
   Emcl *e = new Emcl;
   e->e = 5;
   TFile *file = new TFile(name,"RECREATE");
   TTree *tree = new TTree("T","T");
   tree->Branch("emcl","Emcl",&e);
   TRef(e);
   tree->Fill();
   file->Write();
   file->Close();
}
"""

#: A class holding a ``TString``, which no column of a split branch answers.
TEXTUAL = r"""
#include "TFile.h"
#include "TTree.h"
class Textual : public TObject {
public:
   TString text;
   int e;
   Textual() : text(), e(0) {}
   ClassDefOverride(Textual,1)
};
void write_one(const char *name) {
   Textual *t = new Textual;
   t->text = "hi";
   t->e = 1;
   TFile *file = new TFile(name,"RECREATE");
   TTree *tree = new TTree("T","T");
   tree->Branch("emcl","Textual",&t);
   tree->Fill();
   file->Write();
   file->Close();
}
"""

#: The class declared with another name for one member, as a later model would rename it.
RENAMED = r"""
class Emcl : public TObject {
public:
   int renamed;
   Emcl() : renamed(0) {}
   ClassDefOverride(Emcl,1)
};
void none() {}
"""

#: The class declared wider than the file's tree carries leaves for.
WIDER = r"""
class Emcl : public TObject {
public:
   int e;
   int extra;
   Emcl() : e(0), extra(0) {}
   ClassDefOverride(Emcl,1)
};
void none() {}
"""

#: The class declared with a container member, which this writer cannot split again.
VECTORED = r"""
#include <vector>
struct Cell { int at; };
class Emcl : public TObject {
public:
   std::vector<Cell> v;
   int e;
   Emcl() : v(), e(0) {}
   ClassDefOverride(Emcl,1)
};
void none() {}
"""


def _written(source: str, name: str) -> str:
    """A file ``name`` written by the writer its source ends with, its classes declared."""
    run_source(source, "write_one.C", (name,))
    return name


def _basket(path: str, column: str) -> bytes:
    """The bytes one column's basket holds, of the file at ``path``."""
    read = ROOT.TFile.Open(path)
    basket = read.Get("T")._backing()[column].basket(0)
    data = bytes(basket.data[: basket.last - basket.keylen])
    read.Close()
    return data


def test_a_clone_rebranches_a_split_object_branch_through_the_bound_object():
    """The deep branch tree again - the base's members under the base's own branch - and the
    same basket bytes the source's file holds, read out of the object ``GetEntry`` filled."""
    path = _written(EMCL, "emcl.root")
    old = ROOT.TFile.Open(path).Get("T")
    held: object = Cell(0)
    old.SetBranchAddress("emcl", held)
    out = ROOT.TFile("copy.root", "RECREATE")
    clone = old.CloneTree(0)
    clone.SetDirectory(out)
    old.GetEntry(0)
    assert clone.Fill() > 0
    assert "ClonedObject" in repr(clone._store.slots["emcl"])
    clone.Write()
    out.Close()

    back = ROOT.TFile.Open("copy.root").Get("T")
    assert [info.name for info in back._every_branch()] == [
        "emcl",
        "PhysObj",
        "TObject",
        "fUniqueID",
        "fBits",
        "e",
    ]
    for column in ("e", "fUniqueID", "fBits"):
        assert _basket("copy.root", column) == _basket(path, column)
    assert _basket("copy.root", "fBits") == b"\x00\x00\x00\x00"


def test_a_clone_copies_each_members_column_where_no_object_was_bound():
    """A whole copy of every entry - no address bound - reads each member's column, and the
    baskets it writes are the source's own."""
    path = _written(EMCL, "emcl.root")
    out = ROOT.TFile("whole.root", "RECREATE")
    clone = ROOT.TFile.Open(path).Get("T").CloneTree(-1)
    clone.SetDirectory(out)
    clone.Write()
    out.Close()
    for column in ("e", "fUniqueID", "fBits"):
        assert _basket("whole.root", column) == _basket(path, column)


def test_a_referenced_objects_word_is_copied_with_its_process_records():
    """An object a ``TRef`` names at fill time carries the word and the index of its process;
    the clone carries the record at the source's own index, so the bytes answer it again."""
    path = _written(POINTED, "pointed.root")
    whole = ROOT.TFile("whole.root", "RECREATE")
    clone = ROOT.TFile.Open(path).Get("T").CloneTree(-1)
    clone.SetDirectory(whole)
    clone.Write()
    whole.Close()
    word = _basket(path, "fBits")
    assert len(word) == 6  # the word, then the index of the process that numbered it
    assert _basket("whole.root", "fBits") == word


def test_a_clone_fills_entry_by_entry_from_each_members_column():
    """With no address bound, each ``Fill`` reads the entry the source last read - the
    columns' own values, packed again exactly as the source's file holds them."""
    path = _written(EMCL, "emcl.root")
    old = ROOT.TFile.Open(path).Get("T")
    out = ROOT.TFile("entrywise.root", "RECREATE")
    clone = old.CloneTree(0)
    clone.SetDirectory(out)
    old.GetEntry(0)
    assert clone.Fill() > 0
    clone.Write()
    out.Close()
    for column in ("e", "fUniqueID", "fBits"):
        assert _basket("entrywise.root", column) == _basket(path, column)


def test_a_member_no_column_answers_is_copied_as_the_source_holds_it_or_from_the_object():
    """A ``TString`` member no column answers is streamed from the object the address bound, and
    a copy that has no such object takes the bytes the source's basket holds - which are the
    entry last read, and so none before one was."""
    path = _written(TEXTUAL, "textual.root")
    old = ROOT.TFile.Open(path).Get("T")
    out = ROOT.TFile("whole.root", "RECREATE")
    old.CloneTree(-1).Write()
    out.Close()
    assert _basket("whole.root", "e") == _basket(path, "e")

    unbound = old.CloneTree(0)
    with pytest.raises(ValueError, match="read none yet; call GetEntry on it before Fill"):
        unbound.Fill()

    held: object = Cell(0)
    old.SetBranchAddress("emcl", held)
    out = ROOT.TFile("copy.root", "RECREATE")
    clone = old.CloneTree(0)
    clone.SetDirectory(out)
    old.GetEntry(0)
    assert clone.Fill() > 0
    clone.Write()
    out.Close()
    assert _basket("copy.root", "e") == _basket(path, "e")


def test_a_class_the_session_declares_by_another_name_is_refused():
    """A class whose declared members are not the leaves the file's tree carries cannot be
    re-streamed, and the clone says so rather than guessing what a leaf was named for."""
    path = _written(EMCL, "emcl.root")
    run_source(RENAMED, "renamed.C")
    with pytest.raises(UnsupportedFeatureError) as refused:
        ROOT.TFile.Open(path).Get("T").CloneTree(0)
    assert "load the declaration the file was written with first" in str(refused.value)


def test_a_class_the_session_declares_wider_than_the_file_is_refused():
    """A declaration that lays out more members than the file's tree carries leaves cannot
    be paired with it either, and the refusal names both counts."""
    path = _written(EMCL, "emcl.root")
    run_source(WIDER, "wider.C")
    with pytest.raises(UnsupportedFeatureError) as refused:
        ROOT.TFile.Open(path).Get("T").CloneTree(0)
    assert "lays out 4 members where the file's tree carries 3" in str(refused.value)


def test_a_class_the_session_declares_unsplittably_is_refused():
    """A later model with a container of objects in it cannot be split by this writer again, so
    there is no branch tree to re-stream through; the clone says to write the tree anew."""
    path = _written(EMCL, "emcl.root")
    run_source(VECTORED, "vectored.C")
    with pytest.raises(UnsupportedFeatureError) as refused:
        ROOT.TFile.Open(path).Get("T").CloneTree(0)
    assert "write the tree anew from an object of the class instead" in str(refused.value)


def test_a_split_object_no_session_declares_is_refused():
    """Without the class declared there is nothing to re-stream the object through; the clone
    says which macro to run rather than writing a tree of flat columns the file never had."""
    from xrdroot.pycxx.runtime.namespace import DECLARED

    path = _written(EMCL, "emcl.root")
    DECLARED.pop("Emcl")
    with pytest.raises(UnsupportedFeatureError) as refused:
        ROOT.TFile.Open(path).Get("T").CloneTree(0)
    assert "run the macro that declares the class before cloning the tree" in str(refused.value)
