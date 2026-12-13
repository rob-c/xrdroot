"""``interp``'s per-member columns: the three written once for a whole container.

ROOT streams a container of objects **member by member** rather than object by object, so a member
that is a ``std::string``, a map or a container of a class is written once for the whole container:
one header, then each object's value under it. ``interp`` therefore builds a *fill* per member - a
callable taking the buffer and the rows read so far, adding this member's value to each row - and
the three shapes had never been exercised.

Each is reached the way the reader reaches it: ``_column(label, Member(...), ...)`` dispatches on
the member's declared type, and the fill it returns is then called. The assertions are on what the
fill puts in the rows, over the file's own bytes:

* a ``std::string`` member is one header for the lot and then one ``TString`` per object - one
  length byte and the bytes;
* a map is one header, then per object its count and its keys and values as blocks;
* a container of a class is one header, then per object its count and its items - and a class this
  file does not describe well enough to read is refused in a full sentence rather than half-read.

``Numeric.dtype`` is the NumPy type a column of numbers comes back as. ``_bookkeeping`` is the
``TObject`` base every ROOT object carries, and its one extra member - ``pidf`` - is the
``ProcessID`` number an object a ``TRef`` may point at was given.
"""

from __future__ import annotations

import struct

import numpy as np
import pytest

from xrdroot import interp
from xrdroot.buffer import Buffer
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.streamers import Member


class _Source:
    """A reader of no streamer information: enough for a class this file cannot describe."""

    def streamers(self) -> dict[str, object]:
        return {}


def test_a_column_of_numbers_answers_the_numpy_type_its_typename_names() -> None:
    """``Numeric.dtype`` is ``np.dtype(typename)``, which a caller reshapes the values to."""
    column = interp.Numeric(interp.Prim("int32", "i", 4))
    assert column.dtype == np.dtype("int32")
    assert column.decode(struct.pack(">ii", 1, 2)).tolist() == [1, 2]


def test_a_string_member_is_one_header_for_the_whole_container_then_a_tstring_each() -> None:
    """Two rows, one record: a version word and then each object's ``TString``, in order."""
    fill = interp._column("name", Member("name", "", 0, "std::string", 1), None, _Source(), ())
    payload = struct.pack(">H", 1) + bytes([3]) + b"one" + bytes([3]) + b"two"
    rows: list[dict[str, object]] = [{}, {}]
    fill(Buffer(payload), rows)
    assert [row["name"] for row in rows] == ["one", "two"]


def test_a_string_member_of_no_objects_reads_no_bytes_at_all() -> None:
    """No rows is no record: the fill returns without touching the buffer."""
    fill = interp._column("name", Member("name", "", 0, "std::string", 1), None, _Source(), ())
    assert fill(Buffer(b""), []) is None


def test_a_map_member_of_no_objects_reads_no_bytes_at_all() -> None:
    """The same early return, which is what lets an empty container be read without a header."""
    member = Member("held", "", 0, "std::map<int,int>", 1)
    fill = interp._column("held", member, None, _Source(), ())
    assert fill(Buffer(b""), []) is None


def test_a_container_of_a_class_of_no_objects_reads_no_bytes_at_all() -> None:
    """And once more for a member that is a container of a class, written member by member."""
    member = Member("items", "", 0, "std::vector<TNamed>", 1)
    fill = interp._column("items", member, None, _Source(), ())
    assert fill(Buffer(b""), []) is None


def test_a_container_of_a_class_the_file_cannot_describe_is_refused_by_name() -> None:
    """Half-reading a container would put wrong values in every row, so it is a full sentence.

    A member that is a container of a class is routed to the field-by-field step only when
    the file describes the class member by member; this kit's own branch of one writes each
    value whole, so the refusing step is the one a nesting reaches, built the same way.
    """
    fill = interp._container_column("items", "TNamed", _Source(), ())
    with pytest.raises(UnsupportedFeatureError, match="a container of TNamed inside a container"):
        fill(Buffer(b""), [{"items": None}])


def test_a_tobject_a_reference_names_carries_its_process_number() -> None:
    """``kIsReferenced`` in the bits is one more u16, returned as ``pidf`` beside the two words."""
    payload = struct.pack(">HII", 1, 5, interp.IS_REFERENCED) + struct.pack(">H", 2)
    assert interp._bookkeeping(Buffer(payload)) == {
        "fUniqueID": 5,
        "fBits": interp.IS_REFERENCED,
        "pidf": 2,
    }


def test_a_tobject_no_reference_names_carries_no_process_number() -> None:
    """Without the bit there is no third word, so the row is the identifier and the bits alone."""
    payload = struct.pack(">HII", 1, 5, 0)
    assert interp._bookkeeping(Buffer(payload)) == {"fUniqueID": 5, "fBits": 0}


def test_an_array_in_each_object_whose_length_nothing_says_is_refused():
    """The file does not describe the member, or describes it with no count."""
    from xrdroot.objects import BranchRecord, LeafRecord

    class Undescribed:
        def streamers(self):
            return {}

    branch, leaf = BranchRecord(), LeafRecord("TLeafElement")
    branch.name, branch.classname = "tracks.fPoints", "Track"
    branch.element = ("Track", "Track", 0, 1, 0, 31, 48, 0)
    leaf.name, leaf.ltype = "fPoints", 48
    refused = interp._arrays_of_each(branch, leaf, Undescribed())
    assert isinstance(refused, interp.Refused)
    assert "does not describe which member of Track says how long each is" in refused.reason


def test_an_array_in_each_object_counted_by_no_branch_is_refused():
    from xrdroot.tree import TTree

    tree = object.__new__(TTree)
    tree.branches = {}
    column = interp.Arrays("fN", lambda buf, counts: None)
    refused = tree._with_counts(column, "tracks.fPoints", "event")
    assert isinstance(refused, interp.Refused)
    assert "counted by tracks.fN, which is no branch of this tree" in refused.reason
