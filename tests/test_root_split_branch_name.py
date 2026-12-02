"""What a split branch of an object is called, and what its leaf list is.

``roottest/root/tree/stl/runsimple.C`` writes ``t->Branch("obj.", &myobj)`` for
a ``std::vector<pair<int,long> >`` and reads it back with ``SetBranchAddress``.
The trailing dot is ROOT's mark that the name is a *prefix*: the branch keeps it
and every member it splits out is named ``prefix + member``, so ROOT 6.40.04
names a ``TNamed``'s split branch ``named.`` with the leaves ``named.:TNamed``
under it and the sub-branches ``named.TObject`` (no leaves of its own),
``named.fName`` and ``named.fTitle`` - measured with the oracle in
``~/.local/root-oracle`` (splitlevel 99; at splitlevel 0 the sub-branches are
absent and only the whole-object leaf is left).

The measurements here are the ones three rounds of ``tree/stl`` work needed and
did not have:

- a macro class with a base is split as ROOT splits it: under ``obj.`` a branch
  for the base, ``obj.Point3``, holding no leaf and the base's members under it
  as ``obj.Point3.fX`` and ``obj.Point3.fY`` - the base's name kept in theirs, as
  ``TBranchElement::Init`` keeps it under a branch whose name ends in a dot - and
  ``obj.fZ`` beside it, which the oracle prints for the very same macro;
- a macro class without a base is split, and each member's sub-branch is
  ``obj.fZ`` with the leaf ``obj.fZ:Double_t``, the naming ROOT uses;
- ``.typedef`` and ``.autodict 0`` - the two commands ``rootlogon.C`` runs
  before ``runsimple.C`` - change neither the name nor the leaf list, so they
  are not what moves this test;
- a ``std::vector`` of a class is refused today, with the sentence that says so.

These are characterisations, kept deliberately: the numbers are ROOT's, and the
refusals are xrdroot's, the difference the work still to do.
"""

from __future__ import annotations

import contextlib
import io
import re

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot import UnsupportedFeatureError
from xrdroot.pycint.execute import process_line, run_source
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.wclasses import declared

#: A class standing on a base of its own, and one that stands on nothing: ROOT splits
#: the second and, with a dictionary, both.
SOURCE = """
struct Point3 { double fX; double fY; Point3() : fX(0), fY(0) {} };
class Two : public Point3 { public: double fZ; Two() : fZ(0) {} };
class Alone { public: double fZ; Alone() : fZ(0) {} };
"""


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    declared_before = dict(DECLARED)
    yield from fresh(tmp_path)
    DECLARED.clear()
    DECLARED.update(declared_before)


def _translate() -> None:
    run_source(SOURCE, "<macro>")


def _leaves(branch) -> list[tuple[str, str]]:
    """A branch's leaves: each one's name and the type ROOT's ``TLeaf::GetTypeName`` gives it."""
    return [(leaf.GetName(), leaf.GetTypeName()) for leaf in branch.GetListOfLeaves() or []]


def _branched(obj) -> tuple[str, str, list[tuple[str, str]], dict[str, list[tuple[str, str]]]]:
    """One ``Branch("obj.", &obj)``: name, title, its leaves, and its sub-branches' leaves."""
    tree = ROOT.TTree("T", "T")
    tree.Branch("obj.", obj)
    branches = tree.GetListOfBranches()
    assert len(branches) == 1  # "obj." is a prefix, so it is one branch whatever it holds
    branch = branches[0]
    under = {sub.GetName(): _leaves(sub) for sub in branch.GetListOfBranches() or []}
    return branch.GetName(), branch.GetTitle(), _leaves(branch), under


def test_a_macro_class_with_a_base_is_split_with_a_branch_for_the_base() -> None:
    """ROOT splits ``obj.`` into a branch for the base, its members under it, and the class's
    own member beside it - what the oracle lists for ``Branch("obj.", &two)``."""
    _translate()
    name, title, leaves, under = _branched(DECLARED["Two"]())
    assert (name, title) == ("obj.", "obj.")  # the trailing dot is ROOT's prefix mark, kept
    assert leaves == [("obj.", "Two")]  # one leaf, named for the branch, typed by the class
    assert under == {"obj.Point3": [], "obj.fZ": [("obj.fZ", "Double_t")]}
    tree = ROOT.TTree("T", "T")
    tree.Branch("obj.", DECLARED["Two"]())
    base = tree.GetListOfBranches()[0].GetListOfBranches()[0]
    assert [sub.GetName() for sub in base.GetListOfBranches()] == [
        "obj.Point3.fX", "obj.Point3.fY"]


def test_a_base_this_writer_has_no_description_of_is_what_leaves_the_object_whole() -> None:
    """The refusal names the base and the way out, which is why the branch above has no splits."""
    _translate()
    with pytest.raises(UnsupportedFeatureError, match="Point3 is a base class this writer"):
        declared(DECLARED["Two"])


def test_a_macro_class_without_a_base_names_each_member_under_the_branch() -> None:
    """ROOT's convention, ``named.fName`` for a ``TNamed``: prefix, dot, member."""
    _translate()
    name, _title, leaves, under = _branched(DECLARED["Alone"]())
    assert name == "obj." and leaves == [("obj.", "Alone")]
    assert under == {"obj.fZ": [("obj.fZ", "Double_t")]}  # ROOT's ``named.fName:TString``


def test_the_typedef_and_autodict_commands_leave_the_split_branch_as_they_found_it() -> None:
    """``rootlogon.C``'s two commands are not what renames the branch, measured both sides."""
    _translate()
    before = _branched(DECLARED["Two"]())
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        assert process_line(".typedef") == 0
        assert process_line(".autodict 0") == 0
    # CINT's heading, then the typedefs of whatever macros this session already translated -
    # which is ROOT's behaviour and depends on the session, so the heading and the shape of the
    # lines are what is asserted here rather than a list another test could change.
    lines = said.getvalue().splitlines()
    assert lines[0] == "List of typedefs"
    assert all(re.match(r"^\S+\s+\d+\s+typedef \S", line) for line in lines[1:])
    assert _branched(DECLARED["Two"]()) == before


def test_a_vector_of_pairs_is_one_leaf_whose_rows_go_member_wise(tmp_path: object) -> None:
    """``runsimple.C:30``: ROOT writes the container whole, its members in two blocks.

    Round 182 stopped refusing this branch, so what the test now pins is the bytes it writes: one
    ``TLeafElement`` of the container's own type, and a file this kit and ROOT both read back as
    the rows that were filled.
    """
    import xrdroot
    from xrdroot.cppstd.containers import vector

    pairs: object = vector("std::pair<int, long>")()
    pairs.push_back((1, 100))
    pairs.push_back((2, 200))
    path = str(tmp_path / "pairs.root")
    written = ROOT.TFile(path, "RECREATE")
    tree = ROOT.TTree("T", "T")
    branch = tree.Branch("obj", pairs)
    tree.Fill()
    tree.Write()
    written.Close()

    assert [leaf.GetName() for leaf in branch.GetListOfLeaves()] == ["obj"]
    read = xrdroot.open_root(path)["T"]
    assert read.arrays(["obj"]) == {"obj": [[(1, 100), (2, 200)]]}
