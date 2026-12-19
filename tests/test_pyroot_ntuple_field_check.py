"""``RFieldBase::Check``: every reason a type name cannot be an RNTuple field, all at once.

ROOT builds the field a type name declares with a create that hands back an invalid
field rather than throwing, so that one question - is this type storable - answers with
every reason it is not. ``tree/ntuple``'s ``rfield_basics`` asks it about a class no
dictionary describes, an array with no length, a ``long double``, and a class whose
members RNTuple has no field for.
"""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pycint.library.build import build_dictionary
from xrdroot.pyroot.ntuple.model import RCheckResult, RFieldBase


@pytest.fixture(autouse=True)
def _session(tmp_path):
    yield from fresh(tmp_path)


def _reported(name: str, type_name: str) -> list[tuple[str, str, str]]:
    return [(found.fFieldName, found.fTypeName, found.fErrMsg)
            for found in RFieldBase.Check(name, type_name)]  # fmt: skip


def test_a_check_of_a_type_rntuple_can_store_reports_nothing() -> None:
    assert RFieldBase.Check("f", "float") == []
    assert RFieldBase.Check("f", "std::vector<std::int32_t>") == []
    assert RFieldBase.Check("f", "TLorentzVector") == []


def test_a_check_reports_a_type_name_it_was_not_given() -> None:
    assert _reported("f", "") == [("f", "", "no type name specified for field 'f'")]


def test_a_check_reports_an_array_whose_template_list_has_no_length() -> None:
    """``std::array<>`` names no item and no length: ROOT says which list is wrong."""
    assert _reported("f", "std::array<>") == [
        ("f", "std::array<>",
         "the template list for std::array must have exactly two elements")]  # fmt: skip


def test_a_check_reports_a_class_no_dictionary_describes_as_an_unknown_type() -> None:
    """A class only the client's own translation declares - ``rfield_basics``' ``NoDict``
    - has no dictionary, so ROOT does not know the name rather than failing to store it."""
    ROOT.gInterpreter.Declare("class NoDictionaryHere {};")
    assert _reported("f", "NoDictionaryHere") == [
        ("f", "NoDictionaryHere", "unknown type: NoDictionaryHere")]  # fmt: skip


def test_a_check_reports_a_name_that_is_no_class_and_no_standard_type() -> None:
    """``flaot`` is a misspelt number, so no field is of it: ROOT says the type is
    unknown, where a standard type it knows and cannot store is said differently."""
    assert _reported("f", "flaot") == [("f", "flaot", "unknown type: flaot")]


def test_a_check_reports_a_name_that_is_no_number_and_no_class() -> None:
    """``long double``'s width is the platform's, so ROOT writes no field of one and
    says the type is unknown."""
    assert _reported("f", "long double") == [("f", "long double", "unknown type: long double")]


def test_a_check_reports_a_class_that_holds_no_member_a_field_can_hold(tmp_path) -> None:
    """A record is a field of its members, so a class whose member has no field is
    reported member by member - the class itself is one ROOT knows."""
    header = tmp_path / "UnsupportedField.hxx"
    header.write_text(
        "#include <chrono>\n"
        "#include <random>\n"
        "struct UnsupportedMember {\n"
        "   float a;\n"
        "   std::chrono::time_point<std::chrono::system_clock> timestamp;\n"
        "   std::random_device rd;\n"
        "   float z;\n"
        "};\n"
    )
    link = tmp_path / "UnsupportedFieldLinkDef.h"
    link.write_text("#pragma link C++ class UnsupportedMember+;\n")
    library = build_dictionary("UnsupportedMember", [header], linkdef=link)
    assert ROOT.gSystem.Load(str(library)) == 0
    assert _reported("f", "UnsupportedMember") == [
        ("f.timestamp", "std::chrono::time_point<std::chrono::system_clock>",
         "std::chrono::time_point<std::chrono::system_clock> is not supported"),
        ("f.rd", "std::random_device", "std::random_device is not supported"),
    ]


def test_a_check_result_names_the_field_the_type_and_the_reason() -> None:
    found = RCheckResult("f.a", "std::random_device", "std::random_device is not supported")
    assert (found.fFieldName, found.fTypeName) == ("f.a", "std::random_device")
    assert "f.a" in repr(found) and found.fErrMsg.endswith("is not supported")


def test_a_field_cannot_be_cloned_under_a_name_of_its_own_subfields() -> None:
    """ROOT makes a clone the way it makes a field, so the new name is held to the rules:
    a name with a dot in it would read as a subfield of another field."""
    field = RFieldBase.Create("x", "float").Unwrap()
    with pytest.raises(RuntimeError, match=r"name 'x\.y' cannot contain character '\.'"):
        field.Clone("x.y")
    assert field.Clone("y").GetQualifiedFieldName() == "y"
