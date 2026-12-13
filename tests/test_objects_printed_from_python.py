"""What Python's ``print`` shows of ROOT's objects: cling's view, as PyROOT 6.40.04 prints it."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT


@pytest.mark.parametrize(
    ("made", "expected"),
    [
        (lambda: ROOT.TNamed("n", "t"), "Name: n Title: t"),
        (lambda: ROOT.TObject(), "Name: TObject Title: Basic ROOT object"),
        (lambda: ROOT.TF1("f", "x"), "Name: f Title: x"),
        (lambda: ROOT.TObjString("os"), "os"),
        (lambda: ROOT.TDatime(20260102, 30405), "Fri Jan  2 03:04:05 2026"),
        (lambda: ROOT.TList(), "{}"),
    ],
)
def test_an_object_is_shown_by_its_name_and_title_or_its_own_text(made, expected):
    assert str(made()) == expected


def test_a_list_shows_where_its_objects_are():
    held, other = ROOT.TNamed("a", ""), ROOT.TNamed("b", "")
    listed = ROOT.TList()
    listed.Add(held)
    listed.Add(other)
    assert str(listed) == f"{{ @{hex(id(held))}, @{hex(id(other))} }}"


def test_an_objects_representation_is_still_its_class_and_address():
    named = ROOT.TNamed("n", "t")
    assert repr(named) == f"<cppyy.gbl.TNamed object at {hex(id(named))}>"
