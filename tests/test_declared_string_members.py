"""String members of a class declared in C++, set from Python, as cppyy keeps them."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.core.stringmembers import MemberString


@pytest.fixture(scope="module")
def declared():
    ROOT.gInterpreter.Declare(
        "struct Strung { std::string s; TString t; int i; std::vector<std::string> v;"
        ' Strung() : s("a"), t("b"), i(3) {} std::string g() { return s + "!"; } };'
    )
    return ROOT.Strung


def test_a_std_string_member_is_one_however_it_is_set(declared):
    """``tool.mMinimizerType = "Minuit2"`` and then ``.c_str()``, by a Python subclass too."""

    class Derived(declared):
        pass

    for made in (declared(), Derived()):
        assert made.s == "a" and made.s.c_str() == "a"
        made.s = "zz"
        assert (made.s.c_str(), made.s.data(), made.s.size(), made.s.length()) == ("zz", "zz", 2, 2)
        assert made.g() == "zz!" and not made.s.empty()


def test_a_tstring_member_becomes_a_tstring(declared):
    made = declared()
    made.t = "yy"
    assert made.t.Data() == "yy" and isinstance(made.t, ROOT.TString)


def test_a_member_of_another_type_and_one_not_yet_set_are_left_alone(declared):
    made = declared()
    made.i = 4
    assert made.i == 4 and len(made.v) == 0
    del made.__dict__["s"]
    with pytest.raises(AttributeError, match=r"^s$"):
        made.s  # noqa: B018
    assert declared.s is declared.__dict__["s"] and MemberString().empty()
