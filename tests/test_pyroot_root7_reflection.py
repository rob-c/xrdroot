"""ROOT 7's graphics classes are emulated in Python but still answer C++ reflection queries."""

from __future__ import annotations

from xrdroot.pyroot.core.declared import find_class
from xrdroot.pyroot.core.reflection import TClass


def test_rbox_exposes_the_public_members_roots_header_declares():
    box = TClass.GetClass("ROOT::Experimental::RBox")
    assert box is not None
    border = box.GetDataMember("border")
    assert border is not None
    assert border.GetTrueTypeName() == "ROOT::Experimental::RAttrBorder"
    assert border.GetOffsetCint() == 304  # ROOT 6.40.04's clang layout on LP64


def test_a_root7_name_with_no_layout_in_the_graphics_package_is_not_declared():
    assert find_class("ROOT::Experimental::NoSuchClass") is None
