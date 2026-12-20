"""A whole-object branch's method: ``genEvent.Weight()``, which no file can describe.

A ROOT file carries a class's members, not its method bodies, so a formula that calls one can
only be read where the session declared the class the branch streams. These are the two halves
of that seam: ``xrdroot.formula.objects`` offering the name and reading it as a column, and
``xrdroot.pyroot.core.declared`` answering how to ask one entry's object - which is the layer
that has the declaration, and the only one that can.
"""

from __future__ import annotations

import numpy as np
import pytest

from xrdroot.errors import UnsupportedFeatureError
from xrdroot.formula import objects as objects_layer
from xrdroot.formula.objects import Answered, Whole, learned, register_class_methods
from xrdroot.pycint.execute import run_source
from xrdroot.pyroot.core.declared import object_methods


@pytest.fixture(scope="module", autouse=True)
def _declared():
    """The classes are declared once, as a session declares a header once: declaring a name the
    process already holds is not what a session does, and a second declaration leaves the first
    class in the session's registry."""
    run_source(EVENT, "event.C")


@pytest.fixture(autouse=True)
def _restored():
    """A test that registers its own answers leaves the declaration's own behind."""
    registered = objects_layer.CLASS_METHODS
    yield
    objects_layer.register_class_methods(registered)


#: A class of the shape a collision test writes whole: its method is in its base, as
#: ``DAS::GenEvent``'s ``Weight()`` is in ``DAS::AbstractEvent``.
EVENT = r"""
#include <vector>
namespace DAS {
struct Weight { int v{1}; int i{0}; operator int() const { return v; } };
struct AbstractEvent {
   std::vector<DAS::Weight> weights;
   inline int Weight() const { return weights.front(); }
   double Count() const { return weights.size(); }
   bool Good() const { return true; }
   int Indexed(int n) const { return n; }
   static int Made() { return 1; }
   std::vector<DAS::Weight> All() const { return weights; }
};
struct GenEvent : public AbstractEvent {
};
}
"""

#: One entry's record as a reader hands it over: a class's own members, and - for a derived
#: class - its base's members under the base's own name, which is how ROOT writes them.
FLAT = {"weights": [{"v": 3, "i": 3}, {"v": 9, "i": 9}]}
RECORD = {"AbstractEvent": FLAT}


def test_a_declared_class_answers_the_methods_that_take_no_argument():
    """``Weight()`` takes nothing, so a formula may call it on the object the branch holds;
    one that takes a number is that member's subscript instead, and a static method is the
    class's rather than the object's, so neither is offered as a column."""
    found = object_methods("DAS::AbstractEvent")
    assert sorted(found) == ["All", "Count", "Good", "Weight"]
    assert [found[name].kind for name in sorted(found)] == ["O", "d", "b", "i"]
    assert found["Weight"].ask(FLAT) == 3
    assert found["Count"].ask(FLAT) == 2.0
    assert found["Good"].ask(FLAT) is True
    assert [int(item) for item in found["All"].ask(FLAT)] == [3, 9]


def test_a_class_the_session_did_not_declare_answers_no_method_at_all():
    """A file says what a class holds and nothing of what it does, so a class this session
    never declared - or one it holds no methods of - offers no name."""
    assert object_methods("DAS::NotDeclared") == {}
    assert object_methods("DAS::Weight") == {}


def test_a_method_is_read_off_every_entry_as_a_column():
    """An expression over a batch reads a method once per entry, as it reads a member, and the
    column it gets is what a histogram of it is filled from."""
    found = learned({"genEvent": [RECORD, RECORD]}, (), {"genEvent": "DAS::GenEvent"})
    assert "genEvent.Weight" in found and "Weight" in found
    assert found.read("genEvent.Weight", [RECORD, RECORD]).tolist() == [3, 3]
    assert found.read("Weight", [RECORD, RECORD]).tolist() == [3, 3]
    assert found.kinds["genEvent.Weight"] == "i" and found.whole_number("genEvent.Weight")


def test_a_member_of_the_tree_of_the_same_name_is_read_before_the_method():
    """ROOT reads a branch before it looks inside an object, so a tree that has a column called
    ``Weight`` answers that column and the class's method of the same name is not offered."""
    found = learned({"genEvent": [RECORD, RECORD]}, ("Weight",), {"genEvent": "DAS::GenEvent"})
    assert "genEvent.Weight" in found and "Weight" not in found


def test_a_branch_whose_class_is_not_one_this_session_declared_offers_its_members_alone():
    """A file read by a session that declared nothing hands out the members the file
    describes, and no method: nothing in the process knows one to call."""
    found = learned({"genEvent": [RECORD]}, (), {"genEvent": "DAS::NotDeclared"})
    assert "genEvent.Weight" not in found
    assert "genEvent.AbstractEvent.weights.v" in found


def test_a_record_that_is_not_a_mapping_cannot_be_made_into_the_object_a_method_needs():
    """The object a method is called on is made from one entry's record, and a value that is
    not a record of members is refused in a sentence that says what to do instead."""
    asked = object_methods("DAS::AbstractEvent")["Weight"]
    with pytest.raises(UnsupportedFeatureError, match="is not a mapping of its members"):
        asked.ask(["not", "a", "record"])


def test_the_layer_that_declares_a_class_is_what_says_how_to_ask_it():
    """The formula layer knows no class of its own: a session that declares nothing offers
    members alone, and one that registers the declaration's answers offers those too."""
    assert objects_layer.CLASS_METHODS("anything") == {}
    register_class_methods(lambda classname: {"Weight": Answered(lambda record: 7, "i")})
    found = learned({"genEvent": [{"x": np.int32(1)}]}, (), {"genEvent": "Whatever"})
    assert found.read("genEvent.Weight", [{"x": np.int32(1)}]).tolist() == [7]
    assert "3 members" not in repr(found) and "members of" in repr(found)


def test_a_method_is_a_name_of_the_whole_branch_that_only_its_class_can_answer():
    """A method is a name the branch offers - a formula and a selection resolve it against the
    whole as they resolve a member - and the way it is read is the declaration's, which is what
    ``methods`` says; a whole object nothing declared answers no such name at all."""
    found = learned({"genEvent": [RECORD]}, (), {"genEvent": "DAS::GenEvent"})
    assert "genEvent.Weight" in list(found) and "genEvent.Weight" in found.methods
    assert found.paths["genEvent.Weight"] == ("genEvent", ())
    assert found.owner(["genEvent", "Weight"]) is not None
    plain = Whole()
    assert "genEvent.Weight" not in plain and list(plain) == []
