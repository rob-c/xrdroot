"""A member that moved to another name between two schemas of one class, read through the
rule the session declared.

``#pragma read`` is rootcling's schema-evolution rule: the dictionary a macro or a header
builds carries it, and a read that fills the class the session declares consults it when
the file was written with another member's name - roottest/root/io/datamodelevolution/
cms-00's rename trio writes a ``Flow`` with ``charged`` and ``neutral`` and reads it back
through one that declares ``sumCharged`` and ``sumNeutral``, the data surviving the move.
A rule that does more than move one member of one class is not a rule this kit can apply:
it registers nothing, and the member stays where the class's constructor left it, as it
did before.
"""

# ruff: noqa: E501
# (the ``#pragma read`` lines the macros declare are as long as rootcling reads them)

from __future__ import annotations

from pathlib import Path

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pycint.execute import load, run_source
from xrdroot.pycint.library.manifest import read as read_library
from xrdroot.pycint.library.translate import rename_rules
from xrdroot.pyroot.core.declared import find_class


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


#: The schema the file is written with, the trio's ``execWriteRename.cxx`` shape: one
#: ``Holder`` of a ``vector<Electron>``, each ``Electron``'s ``Flow`` holding two floats.
V1 = r"""
#include "TFile.h"
#include "TTree.h"
#include <vector>

class Flow {
public:
   float charged;
   float neutral;
   void Fill(int seed) {
      charged = 100*seed + 1;
      neutral = 100*seed + 2;
   }
   ClassDefNV(Flow,2);
};

class Electron {
public:
   int  fValue;
   Flow fFlow;
   void Fill(int seed) {
      fValue = seed*10;
      fFlow.Fill(seed);
   }
};

class Holder {
public:
   std::vector<Electron> obj;
   void Fill(int seed = 2) {
      Electron e;
      for(int i = 0; i< seed; ++i) {
         e.Fill(i);
         obj.push_back(e);
      }
   }
};

void write_one(const char *name) {
   TFile *file = new TFile(name, "RECREATE");
   TTree *tree = new TTree("tree", "electron tree");
   Holder h;
   h.Fill();
   tree->Branch("holder.", &h);
   tree->Fill();
   file->Write();
   file->Close();
}
"""

#: The class the session declares instead, its members renamed, and the rules that move
#: them - what ``execReadRename1.cxx`` declares under ``#ifdef __ROOTCLING__``.
RENAMED = r"""
#include <vector>

class Flow {
public:
   float sumCharged;
   float sumNeutral;
   ClassDefNV(Flow,4);
};

#pragma read sourceClass="Flow" targetClass="Flow" version="[2]" source="float charged" target="sumCharged" code="{ sumCharged = onfile.charged; }"
#pragma read sourceClass="Flow" targetClass="Flow" version="[2]" source="float neutral" target="sumNeutral" code="{ sumNeutral = onfile.neutral; }"

class Electron {
public:
   int  fValue;
   Flow fFlow;
};

class Holder {
public:
   std::vector<Electron> obj;
};

void renamed() {}
"""

#: A rule whose source the file does not hold: the member it names is left alone, as the
#: row never carried a member to move into it.
STALE = r"""
#include <vector>

class Flow {
public:
   float elsewhere;
   ClassDefNV(Flow,5);
};

#pragma read sourceClass="Flow" targetClass="Flow" version="[2]" source="float notOnFile" target="elsewhere" code="{ elsewhere = onfile.notOnFile; }"

class Electron {
public:
   int  fValue;
   Flow fFlow;
};

class Holder {
public:
   std::vector<Electron> obj;
};

void stale() {}
"""


def _written() -> str:
    """The file the old schema writes, filled with its two electrons."""
    run_source(V1, "write_one.C", ("electron.root",))
    return "electron.root"


def _macro(name: str, text: str) -> str:
    """``text`` as the macro ``name``, in the working directory."""
    Path(name).write_text(text, encoding="utf-8")
    return name


def _read_through(macro: str) -> list[tuple[int, float]]:
    """The electrons the renamed class the macro declares reads out of it, each its
    ``fValue`` and its ``Flow``'s renamed member."""
    load(f"{macro}+")
    tree = ROOT.TFile.Open("electron.root").Get("tree")
    holder = find_class("Holder")()
    tree.SetBranchAddress("holder.", holder)
    tree.GetEntry(0)
    return [(one.fValue, float(one.fFlow.sumCharged if hasattr(one.fFlow, "sumCharged")
                                else one.fFlow.elsewhere)) for one in holder.obj]


def test_a_read_through_a_renamed_schema_moves_the_members_the_rules_name() -> None:
    """The library the renamed macro builds carries both rules, and the read fills each
    renamed member with the value the file holds under the name it was written with."""
    _written()
    assert _read_through(_macro("renamed.C", RENAMED)) == [(0, 1.0), (10, 101.0)]
    library = read_library(Path("renamed_C.xrdlib"))
    assert library is not None
    assert library.rules == [
        {"targetClass": "Flow", "source": "charged", "target": "sumCharged"},
        {"targetClass": "Flow", "source": "neutral", "target": "sumNeutral"},
    ]


def test_a_rule_whose_source_the_file_does_not_hold_leaves_the_member_alone() -> None:
    """A member nothing on file answers keeps the value its constructor left it at, the
    rule's own members being its guard."""
    _written()
    assert _read_through(_macro("stale.C", STALE)) == [(0, 0.0), (10, 0.0)]


def test_the_rules_a_text_declares_are_the_moves_its_pragmas_name() -> None:
    """One rule per ``#pragma read`` that moves one member of one class: the member on
    file with the type spelled or without it, the target as its own member, and the class
    by its bare name where a namespace qualifies it."""
    text = (
        '#pragma read sourceClass="Flow" targetClass="Flow" version="[2]" '
        'source="float charged" target="sumCharged" code="{ sumCharged = onfile.charged; }"\n'
        '#pragma read sourceClass="Flow" targetClass="Flow" source="neutral" '
        'target="sumNeutral"\n'
        '#pragma read sourceClass="LHCb::Track" targetClass="LHCb::Track" version="[2]" '
        'source="long fLeft" target="fRef" code="{ fRef.SetLeft(onfile.fLeft.GetValue()); }"\n'
    )
    rules = rename_rules(text)
    assert rules[:2] == [
        {"targetClass": "Flow", "source": "charged", "target": "sumCharged"},
        {"targetClass": "Flow", "source": "neutral", "target": "sumNeutral"},
    ]
    assert len(rules) == 3 and rules[2]["sourceClass"] == "LHCb::Track" and "code" in rules[2]


def test_a_pragma_guarded_by_the_dictionary_pass_is_read_off_the_text_all_the_same() -> None:
    """The ``#ifdef __ROOTCLING__`` that guards a rule is the compiler's guard: rootcling
    defines the macro and reads the rule, and so does the one pass a build here shares."""
    text = '#ifdef __ROOTCLING__\n#pragma read sourceClass="Flow" targetClass="Flow" version="[2]" source="float charged" target="sumCharged" code="{ sumCharged = onfile.charged; }"\n#endif\n'
    assert rename_rules(text) == [{"targetClass": "Flow", "source": "charged",
                                   "target": "sumCharged"}]  # fmt: skip


def test_a_rule_that_does_more_than_move_one_member_keeps_full_rule_not_rename() -> None:
    """Arithmetic, a call, a source of several members, a member of a member, or a move
    between two classes is kept as a general schema rule (with ``sourceClass``) rather than
    a compact same-class rename entry."""
    for text in (
        '#pragma read sourceClass="ClassA" targetClass="ClassA" version="[2]" '
        'source="int m_unit" target="m_unit" code="{ m_unit = 10*onfile.m_unit; }"\n',
        '#pragma read sourceClass="LHCb::Track" targetClass="LHCb::Track" version="[2]" '
        'source="LHCb::RefLeft fLeft" target="fRef" '
        'code="{ fRef.SetLeft(onfile.fLeft.GetValue()); }"\n',
        '#pragma read sourceClass="Track" targetClass="Track" version="[2]" '
        'source="int a; int b;" target="both" code="{ both = onfile.a; }"\n',
        '#pragma read sourceClass="ClassA" targetClass="ClassA" version="[2]" '
        'source="int m_unit; ClassAIns m_d;" target="m_d.m_punit" '
        'code="{ newObj->SetMdPUnit(10*onfile.m_unit); }"\n',
        '#pragma read sourceClass="OldModel" targetClass="NewModel" version="[2]" '
        'source="float charged" target="sumCharged" '
        'code="{ sumCharged = onfile.charged; }"\n',
        '#pragma read sourceClass="Flow" targetClass="Flow" version="[2]" '
        'source="float charged" code="{ sumCharged = onfile.charged; }"\n',
        '#pragma read sourceClass="Flow" targetClass="Flow" version="[2]" '
        'target="sumCharged" code="{ sumCharged = onfile.charged; }"\n',
        '#pragma read sourceClass="Flow" targetClass="Flow" version="[2]" '
        'source="float charged" target="sumCharged" code="sumCharged = onfile.charged;"\n',
    ):
        found = rename_rules(text)
        assert len(found) == 1 and "sourceClass" in found[0], text
