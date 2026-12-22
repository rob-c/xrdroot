"""What a set, a map or a vector of a class holds, read as the object C++ would hold.

A file's row gives a collection's items as the values of their own fields - a record's
members, a pair's key and its value - and what a view hands out is the container C++ has:
a set of the elements, a map of each key and the value kept under it, and a vector of the
class's objects. A multimap keeps a key more than once, so its items are inserted rather
than assigned under a key.
"""

from __future__ import annotations

from typing import Any

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.ntuple.fields import RFieldPtr, field_type


@pytest.fixture(autouse=True)
def _session(tmp_path: Any) -> Any:
    yield from fresh(tmp_path)


#: A class of two members, whose values a row of a record's field gives by name.
WITH_MEMBER = """
struct SimpleMember {
   float a;
   std::vector<float> v;
};
"""


def test_a_set_of_numbers_holds_the_elements_the_row_gave() -> None:
    held = field_type("std::set<float>").value([1.0, 2.0, 2.0])
    assert sorted(held) == [1.0, 2.0]
    assert held.size() == 2


def test_a_multiset_holds_an_element_as_often_as_the_row_gave_it() -> None:
    """A ``std::multiset`` keeps every copy: the file's row holds the element twice, and
    the container does too."""
    held = field_type("std::multiset<float>").value([1.0, 1.0, 2.0])
    assert held.count(1.0) == 2
    assert len(list(held)) == 3


def test_a_map_holds_each_key_with_the_value_written_under_it() -> None:
    held = field_type("std::map<std::int32_t,std::string>").value([(1, "one"), (2, "two")])
    assert held[1] == "one"
    assert held[2] == "two"


def test_a_multimap_holds_a_key_as_often_as_the_row_gave_it() -> None:
    """``std::multimap`` has no ``operator[]`` - a key may be there more than once - so its
    items are inserted, each with its own value."""
    held = field_type("std::multimap<std::int32_t,std::string>").value([(1, "a"), (1, "b")])
    assert [value for _key, value in held.items()] == ["a", "b"]
    assert held.count(1) == 2


def test_a_maps_value_that_is_a_record_is_the_object_of_its_class() -> None:
    """A row gives a record's members by name; what the map keeps under the key is the
    object C++, whose members a macro reaches as ``value.a``."""
    ROOT.gInterpreter.Declare(WITH_MEMBER)
    held = field_type("std::map<std::int32_t,SimpleMember>").value([(1, {"a": 2.0, "v": [3.0]})])
    member = held[1]
    assert member.a == 2.0
    assert list(member.v) == [3.0]


def test_a_vector_of_a_class_holds_the_objects_of_its_items() -> None:
    ROOT.gInterpreter.Declare(WITH_MEMBER)
    rows = [{"a": 1.0, "v": []}, {"a": 2.0, "v": [3.0]}]
    held = field_type("std::vector<SimpleMember>").value(rows)
    assert [one.a for one in held] == [1.0, 2.0]
    assert list(held[1].v) == [3.0]


def test_a_set_of_a_class_holds_an_object_for_each_element() -> None:
    ROOT.gInterpreter.Declare(WITH_MEMBER)
    held = field_type("std::set<SimpleMember>").value([{"a": 1.0, "v": []}])
    assert [one.a for one in held] == [1.0]


#: A class template whose argument is an integer, which a dictionary registers by its
#: argument list rather than as a class of its own.
BY_NUMBER = """
template <int I>
class ByNumber {
public:
   std::string fText;
   int fNumber;
};
"""


def test_a_record_of_a_templates_instance_keeps_the_members_it_declares() -> None:
    """``EdmHash<1>`` in ``ntuple_type_name``: an instance whose argument is an integer is
    made by the interpreter when its name is asked for, and its declaration is where its
    members are - a dictionary registers the template, not every instance of it."""
    ROOT.gInterpreter.Declare(BY_NUMBER)
    kind = field_type("ByNumber<3>")
    assert [name for name, _member in kind.members or ()] == ["fText", "fNumber"]
    assert kind.cxx == "ByNumber<3>"


def test_a_pointer_to_a_string_assigns_the_text_the_string_holds() -> None:
    """``(*(*p))->assign("abc")``: a ``std::unique_ptr<std::unique_ptr<std::string>>``'s
    innermost pointer is the string the entry holds, and ``assign`` writes its characters."""
    holder = RFieldPtr(field_type("std::string"))
    holder.assign("abc")
    assert holder.value == "abc"
    assert holder.c_str() == "abc"


def test_a_pointer_to_a_number_has_no_string_to_assign() -> None:
    with pytest.raises(AttributeError, match="is a std::string"):
        RFieldPtr(field_type("std::int32_t")).assign("abc")
