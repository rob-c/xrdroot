"""The reference readers ``known`` keeps for undescribed classes, and ``scan``'s blanks.

``known.py`` has a reader per class whose layout ROOT writes itself and never describes -
``TObject``,
``TProcessID``, ``TRef`` and ``TRefArray``. A file that holds one of those and does not carry the
class description is read by these, and the last two of them had never run. They take a
:class:`~xrdroot.buffer.Buffer` and give back the members as ROOT's ``Streamer`` wrote them, so the
test is a **crafted record**: the bytes below are exactly what ``TRef::Streamer`` and
``TRefArray::Streamer`` write, field by field, and the assertion is the row that comes back.

The record's shape, from ROOT's own ``Streamer`` methods:

* a byte-count word with ``kByteCountMask`` in it, then the version - what ``Buffer.header`` reads;
* ``TObject``: ``fUniqueID`` (u32) and ``fBits`` (u32), and when ``kIsReferenced`` is set in the
  bits, the ``ProcessID`` number as a u16 - the ``pidf`` member ``read_tobject`` adds;
* ``TRef``: that ``TObject``, then the process as a **string** when ``kHasUUID`` is set and as a u16
  otherwise - the ``fPID`` member;
* ``TRefArray``: the header, the ``TObject``, the name as a ``TString``, ``fSize`` and
  ``fLowerBound`` as i32s, the process as a u16, and one u32 identifier per slot.

``scan.py``'s last statements are the blank: a column whose expression did not compile keeps its
place in the table as a :class:`~xrdroot.scan._Blank`, which answers one row per entry and no value
at all - ``PrintValue`` prints nothing for it - and ``_compiled`` puts it there when the caller gave
an ``on_error`` to report the refusal to, instead of raising.
"""

from __future__ import annotations

import struct
from typing import Any, ClassVar

import pytest

from xrdroot.buffer import BYTE_COUNT_MASK, IS_REFERENCED, Buffer
from xrdroot.formula.errors import FormulaError
from xrdroot.known import HAS_UUID, read_tobject, read_tref, read_trefarray
from xrdroot.scan import _Blank, _compiled

#: ``TObject`` as ``Buffer`` unpacks it: the version, ``fUniqueID`` and ``fBits`` - a u32, not a
#: u16, because ``TObject::Streamer`` writes its bit word as one.
TOBJECT = struct.Struct(">HII")


def _record(body: bytes, version: int = 1) -> bytes:
    """A record as ``Buffer.header`` reads one: a masked byte count, then the version."""
    count = len(body) + 6
    return struct.pack(">IH", count | BYTE_COUNT_MASK, version) + body


def test_a_tobject_of_an_object_no_reference_names_has_no_process() -> None:
    """``kIsReferenced`` clear: two words and no third, so the row holds only those two."""
    payload = TOBJECT.pack(1, 0x2A, 0)
    row = read_tobject(None)(Buffer(payload))
    assert row == {"fUniqueID": 42, "fBits": 0}


def test_a_tobject_a_reference_names_carries_the_process_number_it_was_given() -> None:
    """With ``kIsReferenced`` set the reader adds ``pidf``, which the file wrote as a u16."""
    payload = TOBJECT.pack(1, 7, IS_REFERENCED) + struct.pack(">H", 3)
    row = read_tobject(None)(Buffer(payload))
    assert row == {"fUniqueID": 7, "fBits": IS_REFERENCED, "pidf": 3}


def test_a_tref_without_a_uuid_names_its_process_by_number() -> None:
    """``fPID`` is the u16 ``ProcessID`` when ``kHasUUID`` is clear, as ``TRef`` writes it."""
    body = TOBJECT.pack(1, 11, 0) + struct.pack(">H", 5)
    row = read_tref(None)(Buffer(body))
    assert row == {"TObject": {"fUniqueID": 11, "fBits": 0}, "fPID": 5}


def test_a_tref_with_a_uuid_names_its_process_by_string() -> None:
    """With ``kHasUUID`` that member is a ``TString``: one length byte and the bytes."""
    hexed = b"a4f1c0de"
    body = TOBJECT.pack(1, 12, HAS_UUID) + struct.pack(">B", len(hexed)) + hexed
    row = read_tref(None)(Buffer(body))
    assert row == {"TObject": {"fUniqueID": 12, "fBits": HAS_UUID}, "fPID": "a4f1c0de"}


def test_a_trefarray_reads_its_name_size_bound_process_and_every_identifier() -> None:
    """The whole ``TRefArray::Streamer``: name, two i32s, the process, then one u32 per slot."""
    name = b"refs"
    body = (
        TOBJECT.pack(1, 3, 0)
        + struct.pack(">B", len(name))
        + name
        + struct.pack(">iiH", 2, 1, 0)  # fSize, fLowerBound, the process
        + struct.pack(">II", 101, 202)  # two identifiers
    )
    row = read_trefarray(None)(Buffer(_record(body)))
    assert row == {
        "TObject": {"fUniqueID": 3, "fBits": 0},
        "fName": "refs",
        "fLowerBound": 1,
        "fPID": 0,
        "fUIDs": [101, 202],
    }


def test_a_trefarray_of_no_slots_reads_an_empty_identifier_list() -> None:
    """``fSize`` of 0 is legal and is the array a file writes after ``DeleteArray``."""
    name = b"gone"
    body = (
        TOBJECT.pack(1, 9, 0)
        + struct.pack(">B", len(name))
        + name
        + struct.pack(">iiH", 0, 0, 0)
    )
    row = read_trefarray(None)(Buffer(_record(body)))
    assert row["fUIDs"] == []
    assert row["fName"] == "gone"


def test_a_blank_column_counts_one_row_per_entry_and_holds_no_value() -> None:
    """``_Blank`` is a column that did not compile, so ``PrintValue`` has nothing to print."""
    blank = _Blank()
    assert blank.count(0) == 1
    assert blank.at(0, 0) is None


class _Layout:
    """What a table asks of a layout: nothing, for the blanks alone."""

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"a table of blanks must not read {name!r} of its layout")


def test_a_table_keeps_a_blank_in_the_place_its_column_had() -> None:
    """``_with_blanks`` puts the blank where the failure was, so the columns keep their order."""
    from xrdroot.scan import Table

    table = Table(_Layout(), [None], None)
    made = table._with_blanks(["second"])
    assert isinstance(made[0], _Blank)
    assert made[1] == "second"


class _Leaf:
    """The leaf a branch carries, whose title declares the sizes of a fixed array."""

    title = "x/I"


class _Branch:
    """A branch as ``TreeNames`` reads one: a type, a length, and a leaf."""

    typename = "int"
    length = 1
    is_jagged = False
    leaf = _Leaf()


class _Source:
    """A reader of one integer branch, which is all ``_compiled`` needs to compile ``x``."""

    friends: ClassVar[dict[str, Any]] = {}

    def keys(self) -> list[str]:
        return ["x"]

    def __getitem__(self, name: str) -> Any:
        if name != "x":
            raise KeyError(name)
        return _Branch()


def test_a_column_that_does_not_compile_is_reported_and_left_blank() -> None:
    """With ``on_error`` the refusal is handed to the caller and the column becomes a ``None``."""
    reported: list[tuple[str, str]] = []

    def note(refused: FormulaError, name: str) -> None:
        reported.append((name, str(refused)))

    formulas, cut = _compiled(_Source(), ["x", "nonsense"], "", None, note)
    assert formulas[0] is not None
    assert formulas[1] is None
    assert cut is None
    assert [name for name, _ in reported] == ["nonsense"]
    #: ROOT's own refusal names the branches that do exist, which is how a typo is found
    assert "is not a branch, an alias or a name ROOT's formulas know" in reported[0][1]
    assert "there is 'x'" in reported[0][1]


def test_a_column_that_does_not_compile_raises_when_nobody_asked_to_hear_of_it() -> None:
    """``Scan`` passes ``on_error``; a caller that does not gets the refusal itself."""

    with pytest.raises(FormulaError):
        _compiled(_Source(), ["nonsense"], "", None, None)
