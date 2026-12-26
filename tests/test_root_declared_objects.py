"""Objects of the classes a macro declares, written as ROOT writes them and read back.

``declared_objects.C`` declares classes of every kind of member ROOT's I/O
streams - numbers and packed floats, fixed and counted arrays, strings, the
standard containers, objects by value and by pointer, bases - and writes one
object of each. ROOT 6.40.04 ran it through ACLiC to make
``declared-objects-6.40.root``; here xrdroot translates and runs the same
macro, and each key's bytes are ROOT's. ROOT's file is then read back into the
translated classes, member by member.
"""

from __future__ import annotations

import datetime
import pathlib
import re
import struct
from types import SimpleNamespace
from typing import ClassVar

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.buffer import BYTE_COUNT_MASK, Buffer
from xrdroot.cppstd.bitset import Bitset
from xrdroot.cppstd.stdlib import complex_type
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.file import open_root
from xrdroot.interp import flat_reader
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime import Cell
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.pyroot.core import schemarules
from xrdroot.pyroot.core.declared import (
    _member_maker,
    _root_member,
    catalogue_for,
    catalogue_of,
    converted,
    find_class,
    made_from,
    payload_of,
    plain_value,
    requested_object,
    root_row,
)
from xrdroot.pyroot.core.files import TOther
from xrdroot.rdobjects import flat_reader_for
from xrdroot.streamers import read_infos
from xrdroot.wclasses import checksum
from xrdroot.wdeclared import (
    CARRIED_LAYOUTS,
    NO_DIMS,
    Catalogue,
    Declaration,
    Field,
    normalised,
    parse_type,
)
from xrdroot.wdobjects import (
    Instance,
    flat_record,
    write_instance,
    write_members,
    write_value,
    written_flat,
)
from xrdroot.winfo import INFOS, Element
from xrdroot.writer import WBuffer

DATA = pathlib.Path(__file__).parent / "data"
SOURCE = (DATA / "declared_objects.C").read_text()
ORACLE = DATA / "declared-objects-6.40.root"
#: Where ``derived``'s map of strings says which pair it holds: ROOT's in-memory checksum of
#: ``pair<int,string>``, which cling works out from libc++'s own declaration of the pair, where
#: xrdroot gives the checksum of the pair's streamer description - the one ROOT also writes
#: into the file, so ROOT reads either.
PAIR_CHECKSUM = slice(164, 168)


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    declared = dict(DECLARED)
    yield from fresh(tmp_path)
    DECLARED.clear()
    DECLARED.update(declared)


def _payloads(path):
    with open_root(path) as found:
        return {key.name: key.payload(found._source) for key in found.all_keys()}


def _streamers(path):
    with open_root(path) as found:
        return found._source.streamers()


def test_each_object_is_written_byte_for_byte_as_root_writes_it():
    run_source(SOURCE, "declared_objects.C", ("mine.root",))
    mine, roots = _payloads("mine.root"), _payloads(ORACLE)
    assert mine["plain"] == roots["plain"]
    assert mine["a"] == roots["a"]
    ours, theirs = bytearray(mine["derived"]), bytearray(roots["derived"])
    assert theirs[PAIR_CHECKSUM].hex() == "0b5fb752" and ours[PAIR_CHECKSUM].hex() == "24ed66ba"
    ours[PAIR_CHECKSUM] = theirs[PAIR_CHECKSUM]
    assert ours == theirs


def test_the_file_describes_each_class_reached_with_roots_checksum():
    run_source(SOURCE, "declared_objects.C", ("mine.root",))
    infos = _streamers("mine.root")
    assert {"Plain", "Inner", "Derived", "Base1", "ns::Deep", "Versioned", "Obj", "Named",
            "TNamed", "pair<int,double>", "pair<int,string>"} <= set(infos)  # fmt: skip
    assert list(infos["Plain"])[:3] == ["b", "c", "s"] and "trans" not in infos["Plain"]
    assert infos["Plain"]["var"].count == "n" and infos["Plain"]["d32r"].title == "[0,20,10]"


def test_the_layout_each_declared_class_has_in_memory_is_published_for_a_reader_of_a_file():
    """A file written by another vintage of a class is read with the layout in memory, and the
    only account of that layout is the one made here; ROOT's own classes are not published,
    since a reader of a file uses the file's layout for those, as ROOT does."""
    from xrdroot import interp

    interp.DECLARED.clear()
    try:
        run_source(SOURCE, "declared_objects.C", ("mine.root",))
        published = dict(interp.DECLARED)
    finally:
        interp.DECLARED.clear()
    assert {"Plain", "Inner", "Derived", "Versioned"} <= set(published)
    assert "TNamed" not in published and "TObject" not in published
    # What is published is the class as the program declared it: the file this run wrote
    # describes exactly that, so the two layouts are the same one.
    members = [element[1] for element in published["Plain"][2]]
    assert members == list(_streamers("mine.root")["Plain"])


def _read_back(name):
    run_source(SOURCE, "declared_objects.C", call=False)
    return ROOT.TFile(str(ORACLE)).Get(name)


def test_roots_file_reads_back_into_the_classes_the_macro_declares():
    plain = _read_back("plain")
    expect(
        (type(plain).__name__, "Plain"),
        ((plain.b, plain.c, plain.ll, plain.uc, plain.f16r), (True, 50, 6, 7, 4.4921875)),
        ((list(plain.arr), list(plain.var)), ([1, 2, 3], [7.0, 8.0])),
        ((plain.str, str(plain.tstr), type(plain.tstr).__name__), ("hello", "tee", "TString")),
        ((list(plain.vi), list(plain.vs), plain.mid[3]), ([10, 11], ["ab"], 4.5)),
        ((plain.inner.fI, plain.vinner[0].fD, plain.pinner.fD), (1, 2.0, 2.0)),
    )


def test_containers_objects_and_pointers_read_back_into_their_declared_kinds():
    derived = _read_back("derived")
    expect(
        ((derived.b1, derived.deep.x, derived.arr2[1][2]), (1, 5, 5)),
        ([list(v) for v in derived.vvf], [[1.5], [2.5, 3.5]]),
        ((derived.vpinner[0].fI, derived.vpinner[1]), (1, None)),
        ((derived.vver[0].v, derived.mis[2], sorted(derived.si)), (7, "two", [4, 5])),
        ((list(derived.ld), [bool(b) for b in derived.vb]), ([0.25], [True, False])),
        ((derived.obj.o, derived.pobj.o, derived.pnull, derived.ver.v), (9, 9, None, 7)),
    )
    named = _read_back("a")
    expect(
        ((named.GetName(), named.GetTitle(), named.fN, named.ClassName()), ("a", "b", 3, "Named"))
    )


EVOLVED = r"""
class Extra { public: int x = 8; };
class Evolved : public Extra {   // a base added since: left as the constructor made it
public:
   float i = 0;        // an int on file, a float now
   unsigned char s = 0;
   bool d = false;
   int added = 42;     // not on file: left as the constructor made it
   Double32_t f = 0;
};
"""

WRITTEN = r"""
class Evolved {
public:
   int i = -7;
   short s = -1;
   double d = 2.5;
   int dropped = 3;    // on file, gone now
   float f = 1.25;
};
void evolved(const char *name) {
   TFile f(name, "RECREATE");
   Evolved e;
   f.WriteObject(&e, "e");
}
"""


def test_a_member_whose_type_changed_is_converted_as_cpp_converts_it():
    run_source(WRITTEN, "evolved.C", ("evolved.root",))
    DECLARED.pop("Evolved")
    run_source(EVOLVED, "now.C", call=False)
    e = ROOT.TFile("evolved.root").Get("e")
    assert (e.i, e.s, e.d, e.added, e.f, e.x) == (-7.0, 255, True, 42, 1.25, 8)
    assert isinstance(e.i, float) and not hasattr(e, "dropped")


def test_a_record_of_a_class_no_one_declared_is_not_made_into_one():
    assert made_from("NoSuchClass", {"x": 1}) is None
    assert find_class("NoSuchClass") is None


def test_a_record_no_wrapper_covers_is_read_into_the_class_the_pointer_names(monkeypatch):
    """``00/test3`` asks a file for its ``obj`` key as an ``Axis`` where the key holds an
    ``ACache``, and what makes that a read rather than a refusal is the ``#pragma read`` rules
    of the model the session declares - applied to the members of a record this namespace has
    no wrapper for, which is what a class of an older model is."""
    monkeypatch.setattr(schemarules, "RULES", dict(schemarules.RULES))
    run_source("class Now { public: int count; int doubled; };", "now.h", call=False)
    schemarules.register_rule(
        'sourceClass="Then" targetClass="Now" source="int count" '
        'code="{ doubled = onfile.count*2; }"'
    )
    found = requested_object(TOther("Then", {"count": 6}), "Now *")
    assert type(found) is find_class("Now")
    assert (found.count, found.doubled) == (6, 12)


def test_a_record_no_wrapper_covers_and_nothing_converts_is_handed_back_as_it_was_read():
    """A key whose class nothing declares and whose pointer names nothing this session
    declares either is the object the read already dressed, not a refusal: ROOT's
    ``GetObject`` sets the pointer to what it found."""
    held = TOther("NoSuchClass", None)
    assert requested_object(held, "AlsoNotDeclared *") is held


def test_a_std_array_is_written_as_roots_own_array_class_and_read_back(tmp_path):
    """``TFileTests.cxx``'s ROOT-10581: a ``std::array<TObject*,2>`` key is ROOT's own
    ``array<TObject*,2>`` record, byte for byte, and ``GetObject`` reads it back as the array
    of objects the pointer named."""
    path = tmp_path / "array.root"
    arr = ROOT.std.array["TObject*", 2]()
    arr[0] = ROOT.TObject()
    arr[0].SetUniqueID(123)
    arr[1] = ROOT.TObject()
    arr[1].SetUniqueID(456)
    f = ROOT.TFile(str(path), "RECREATE")
    assert f.WriteObject(arr, "array") == 1
    f.Close()
    with open_root(path) as found:
        key = found._keys[0]
        assert (key.classname, key.name, key.title) == ("array<TObject*,2>", "array", "")
        assert key.payload(found._source).hex() == (
            "400000320000171c877a40000016ffffffff544f626a6563740000010000007b0000000040"
            "00000e800000430001000001c800000000"
        )
        infos = dict(read_infos(found._source))
        assert infos["array<TObject*,2>"][0] == 0x171C877A
        assert infos["array<TObject*,2>"][2][0][0] == "TStreamerObjectPointer"
    ff = ROOT.TFile(str(path), "READ")
    cell = Cell(None, "array<TObject,2>")
    ff.GetObject("array", cell)
    assert [one.GetUniqueID() for one in cell.value] == [123, 456]
    ff.Close()


def test_a_std_array_of_numbers_round_trips_through_a_file(tmp_path):
    """The same ``array<T,N>`` declaration writes numbers exactly as ROOT's does and reads
    them back into the number array the pointer named."""
    path = tmp_path / "numbers.root"
    f = ROOT.TFile(str(path), "RECREATE")
    assert f.WriteObject(ROOT.std.array["int", 3]([1, 2, 3]), "num") == 1
    f.Close()
    with open_root(path) as found:
        assert found._keys[0].classname == "array<int,3>"
        assert found._keys[0].payload(found._source).hex() == (
            "40000012000066437186000000010000000200000003"
        )
    ff = ROOT.TFile(str(path), "READ")
    cell = Cell(None, "array<int,3>")
    ff.GetObject("num", cell)
    assert list(cell.value) == [1, 2, 3]
    ff.Close()


def test_a_std_array_asked_for_as_the_wrong_class_still_reads_its_elements():
    """``GetObject``'s requested class may differ from the key's own, and an array record
    whose class is not an array at all is read with the type the pointer asked for."""
    held = requested_object({"__elems_": [1, 2, 3]}, "array<int,3>")
    assert list(held) == [1, 2, 3]
    other = TOther("NotArray", {"__elems_": [1, 2]})
    again = requested_object(other, "array<int,2>")
    assert list(again) == [1, 2]
    missing = TOther("array<int,3>", None)
    assert requested_object(missing, "array<int,3>") is missing


def test_a_std_array_payload_can_name_the_file_it_is_written_into():
    """A ``std::array`` payload uses the writer it is handed when one is given, as a
    declared class's does for the references among its members."""
    arr = ROOT.std.array["TObject*", 1]()
    arr[0] = ROOT.TObject()
    arr[0].SetUniqueID(7)
    assert payload_of(arr, object()) is not None
    assert payload_of(arr) is not None


def test_a_member_that_is_one_number_is_made_as_its_types_reading_makes_one():
    """The reading a bulk read takes for a member that is one number gives back what
    ``converted`` gives back - for what a file gives and for every other shape a value comes
    in, including where it stands aside for an array of them."""
    for typename in ("int", "short", "char", "unsigned char", "long long", "unsigned int"):
        found = parse_type(typename)
        made = _member_maker(found)
        for value in (0, 1, -1, 127, 128, 255, 256, -128, -129, 2**31 - 1, 2**31, 2**40, 5.7):
            assert made(value, 0) == converted(value, found, 0), (typename, value)
    made = _member_maker(parse_type("int"))
    assert made(None, 0) is None
    assert made(7, 0) == 7
    assert made(np.int64(7), 0) == converted(np.int64(7), parse_type("int"), 0)
    assert made([1, 2], None).tolist() == [1, 2]  # a record whose member is a row
    held = np.zeros(2, dtype=np.int64)
    assert made([5, 6], held) is held and held.tolist() == [5, 6]


def test_a_member_of_a_float_or_a_bool_is_converted_as_converted_converts_it():
    """A type whose reading is a conversion, not a mask, keeps the conversion."""
    for typename in ("double", "float", "bool"):
        found = parse_type(typename)
        made = _member_maker(found)
        for value in (1, 1.5, -2.5, 0, True):
            assert made(value, None) == converted(value, found, None), (typename, value)
        assert made(None, None) is None
        assert made([1, 2], None).tolist() == converted([1, 2], found, None).tolist()


def test_a_member_that_is_text_or_an_array_is_not_taken_for_one_number():
    """A ``char`` may be the string it holds, and ``int v[3]`` is three numbers: those keep
    the reading they had."""
    text = _member_maker(parse_type("char"))
    assert text("abc", None) == converted("abc", parse_type("char"), None) == "abc"
    array = _member_maker(parse_type("int"), (3,))
    assert array([1, 2, 3], None).tolist() == [1, 2, 3]
    assert payload_of(3) is None


CONTAINERS = r"""
#include <list>
#include <map>
#include <deque>
class Holder {
public:
   std::list<std::pair<int,double> > lp;
   std::multimap<int,double> mm;
   std::deque<short> dq;
   std::unordered_map<int,int> um;
   std::pair<int,float> p;
};
void containers(const char *name) {
   Holder h;
   h.lp.push_back(std::make_pair(1, 2.0));
   h.mm.insert(std::make_pair(2, 4.0));
   h.mm.insert(std::make_pair(2, 5.0));
   h.dq.push_back(3);
   h.dq.push_front(1);
   h.um[1] = 2;
   h.p = std::make_pair(5, 0.5f);
   TFile f(name, "RECREATE");
   f.WriteObject(&h, "h");
}
"""


def test_lists_multimaps_deques_and_pairs_go_out_and_come_back():
    run_source(CONTAINERS, "containers.C", ("containers.root",))
    h = ROOT.TFile("containers.root").Get("h")
    assert [(p.first, p.second) for p in h.lp] == [(1, 2.0)]
    assert h.mm.items() == [(2, 4.0), (2, 5.0)] and h.mm.count(2) == 2
    assert list(h.dq) == [1, 3] and dict(h.um.items()) == {1: 2}
    assert (h.p.first, h.p.second) == (5, 0.5)
    infos = _streamers("containers.root")
    assert infos["Holder"]["mm"].typename == "multimap<int,double>"


def test_a_type_is_named_as_a_streamer_names_it():
    assert normalised("std::vector<std::vector<Int_t> >") == "vector<vector<int> >"
    assert normalised("const std::map<long long, std::string>&") == "map<Long64_t,string>"
    assert parse_type("ns::A**").stars == 2


def test_what_this_writer_cannot_lay_out_is_refused_by_name():
    def catalogue(*fields, bases=()):
        return Catalogue({"C": Declaration("C", 1, True, bases, fields)})

    with pytest.raises(UnsupportedFeatureError, match="C::x is a long double"):
        catalogue(Field("x", "long double", "", ())).info("C")
    with pytest.raises(UnsupportedFeatureError, match="derives from Unknown"):
        catalogue(bases=("Unknown",)).info("C")
    with pytest.raises(UnsupportedFeatureError, match="Thing is not a class"):
        catalogue(Field("v", "std::vector<Thing>", "", ())).info("C")
    with pytest.raises(UnsupportedFeatureError, match="Thing is not a class"):
        catalogue(Field("v", "std::vector<Thing*>", "", ())).info("C")
    with pytest.raises(UnsupportedFeatureError, match="C::a is a int whose array length"):
        catalogue(Field("a", "int", "", (None,))).info("C")


def test_a_counted_array_shorter_than_its_count_is_an_error():
    counter, counted = Field("n", "int", "", ()), Field("v", "float*", "[n]", ())
    fields = (counter, counted, Field("a", "int", "", (2,)))
    decl = Declaration("C", 2, False, (), fields)
    catalogue = Catalogue({"C": decl})
    with pytest.raises(ValueError, match="v holds 1 values where n says 2"):
        write_instance(WBuffer(), Instance("C", {"n": 2, "v": [1.0], "a": [1, 2]}), catalogue)
    with pytest.raises(ValueError, match="a holds 1 values where 2 were declared"):
        write_instance(WBuffer(), Instance("C", {"n": 0, "v": None, "a": [1]}), catalogue)
    buf = WBuffer()
    write_instance(buf, Instance("C", {"n": 0, "v": None, "a": np.array([1, 2])}), catalogue)
    assert bytes(buf.data).hex() == "4000000f0002000000000000000001" + "00000002"


def test_a_run_of_numbers_is_written_by_one_struct_and_falls_back_where_it_must():
    """A class of numbers writes its numbers one after another, so the writer writes the run
    with one ``struct`` - and, where the ``struct`` refuses a value, writes the members one at
    a time, so a float into an ``int`` member is the truncation NumPy makes and not an error."""
    fields = tuple(Field(name, "int", "", ()) for name in ("a", "b", "c"))
    catalogue = Catalogue({"C": Declaration("C", 2, False, (), fields)})
    buf = WBuffer()
    write_instance(buf, Instance("C", {"a": 1, "b": 2, "c": 3}), catalogue)
    assert bytes(buf.data).hex() == "4000000e0002" + "000000010000000200000003"
    refused = WBuffer()
    write_instance(refused, Instance("C", {"a": 1.9, "b": 2, "c": 3}), catalogue)
    assert bytes(refused.data).hex() == "4000000e0002" + "000000010000000200000003"


def test_a_run_of_plain_numbers_is_written_from_the_values_at_hand():
    """A class whose members are all numbers is one struct over the object's own values."""
    fields = tuple(Field(name, "int", "", ()) for name in ("a", "b"))
    catalogue = Catalogue({"C": Declaration("C", 2, False, (), fields)})
    buf = WBuffer()
    assert written_flat(buf, "C", catalogue, [1, 2]) is True
    assert bytes(buf.data).hex() == "4000000a0002" + "0000000100000002"


def test_a_run_of_numbers_stands_aside_for_a_value_or_a_class_it_cannot_write():
    """A class nothing describes, a class that is more than numbers, a value the struct
    refuses, and a row that is not one value per member: the writer's own steps write them."""
    fields = tuple(Field(name, "int", "", ()) for name in ("a", "b"))
    catalogue = Catalogue({"C": Declaration("C", 2, False, (), fields)})
    assert flat_record(Catalogue({}), "NoSuchClass") is None
    strings = Catalogue({"C": Declaration("C", 2, False, (), (Field("s", "TString", "", ()),))})
    assert flat_record(strings, "C") is None
    assert written_flat(WBuffer(), "C", catalogue, [1.9, 2]) is False  # the struct refuses it
    assert written_flat(WBuffer(), "C", catalogue, [1]) is False  # not one value per member


def test_a_foreign_class_of_numbers_carries_its_checksum_after_a_zero_version():
    fields = tuple(Field(name, "int", "", ()) for name in ("a", "b"))
    foreign = Catalogue({"C": Declaration("C", 1, True, (), fields)})
    written = WBuffer()
    assert written_flat(written, "C", foreign, [3, 4]) is True
    assert bytes(written.data)[4:6] == b"\x00\x00"  # version zero, the checksum after it


def _record(version: int, body: bytes) -> bytes:
    """A record as ROOT writes one: its byte count, its version, then the body."""
    return struct.pack(">IH", BYTE_COUNT_MASK | (2 + len(body)), version) + body


def test_a_class_of_numbers_is_read_as_one_struct_of_its_members():
    """The reader a bulk loop takes for a class of numbers gives every member's value in the
    order their names are - and stands aside for a class that is more than that."""
    fields = tuple(Field(name, "int", "", ()) for name in ("a", "b", "c"))
    catalogue = Catalogue({"C": Declaration("C", 2, False, (), fields)})
    read, labels = flat_reader_for("C", catalogue)
    assert labels == ("a", "b", "c")
    assert read(Buffer(_record(2, struct.pack(">iii", 7, 8, 9)))) == (7, 8, 9)
    arrays = Catalogue({"C": Declaration("C", 2, False, (), (Field("v", "int", "", (3,)),))})
    assert flat_reader_for("C", arrays) is None  # a fixed array is a row, not one number
    assert flat_reader_for("vector<int>", catalogue) is None  # a container is not one either
    # a class the file's streamer information does not describe is no one struct either
    assert flat_reader("C", SimpleNamespace(streamers=dict)) is None


def test_a_foreign_class_of_numbers_reads_past_the_checksum_its_version_holds():
    """A class without ``ClassDef`` carries its checksum where a version would go, which a
    read of one struct steps over as the members' own steps do."""
    fields = tuple(Field(name, "int", "", ()) for name in ("a", "b"))
    catalogue = Catalogue({"C": Declaration("C", 0, True, (), fields)})
    read, _labels = flat_reader_for("C", catalogue)
    body = struct.pack(">I", 1234) + struct.pack(">ii", 1, 2)
    assert read(Buffer(_record(0, body))) == (1, 2)


def test_a_flat_read_stands_aside_for_a_class_or_a_file_it_cannot_fill(monkeypatch):
    """A class the catalogue does not describe, a class that is more than numbers, and a file
    whose members are not the ones the class declares: the reader's own steps take them."""
    from xrdroot.pyroot.core import buffers

    class _Nothing:
        def declared(self, name: str) -> None:
            return None

    assert buffers._read_flat(Buffer(b""), "X", _Nothing(), object()) is None
    fields = tuple(Field(name, "int", "", ()) for name in ("a", "b"))
    catalogue = Catalogue({"C": Declaration("C", 2, False, (), fields)})
    strings = Catalogue({"C": Declaration("C", 2, False, (), (Field("s", "TString", "", ()),))})
    assert buffers._read_flat(Buffer(b""), "C", strings, object()) is None
    monkeypatch.setattr(
        buffers, "flat_reader_for", lambda name, held: (lambda buf: (1, 2), ("z", "y"))
    )
    assert buffers._read_flat(Buffer(b""), "C", catalogue, SimpleNamespace()) is None


def test_a_container_of_containers_of_objects_is_written():
    decl = Declaration("C", 1, True, (), (Field("v", "std::vector<std::vector<Inner> >", "", ()),))
    inner = Declaration("Inner", 1, True, (), (Field("x", "int", "", ()),))
    catalogue = Catalogue({"C": decl, "Inner": inner})
    buf = WBuffer()
    write_instance(buf, Instance("C", {"v": [[Instance("Inner", {"x": 1})]]}), catalogue)
    assert bytes(buf.data)


MIXED = r"""
#include "TAttLine.h"
#include "TNamed.h"
class Part { public: int p = 1; };
class Whole : public Part { public: Part part; float w = 2; };
class NoDefault {
public:
   NoDefault(int a) : x(a) {}
   int x;
};
class Lined : public TAttLine {
public:
   Part *always; //-> never null
   std::vector<Whole> wholes;
   TNamed named;
   NoDefault *nd;
   Lined() : always(new Part()), nd(new NoDefault(4)) {
      SetLineColor(3);
      wholes.push_back(Whole());
   }
};
void mixed(const char *name) {
   TFile f(name, "RECREATE");
   Lined l;
   l.named.SetName("inside");
   f.WriteObjectAny(&l, "Lined", "l");
}
"""


def test_roots_bases_objects_and_pointers_never_null_are_written_in_place():
    run_source(MIXED, "mixed.C", ("mixed.root",))
    infos = _streamers("mixed.root")
    assert infos["Lined"]["always"].stype == 68 and infos["Lined"]["named"].stype == 67  # kTNamed
    lined = ROOT.TFile("mixed.root").Get("l")
    assert lined.GetLineColor() == 3 and lined.always.p == 1 and lined.nd.x == 4
    assert (lined.wholes[0].p, lined.wholes[0].part.p, lined.wholes[0].w) == (1, 1, 2.0)
    assert lined.named.GetName() == "inside"


HELD = r"""
#include "TH1F.h"
class Held {
public:
   TH1F *h;   //->
   Held() : h(new TH1F("h", "inside", 10, 0, 1)) { h->SetBinContent(1, 3); }
};
void held(const char *name) {
   TFile f(name, "RECREATE");
   Held one;
   f.WriteObjectAny(&one, "Held", "one");
}
"""


def test_a_member_that_is_a_pointer_to_roots_class_is_that_class_again():
    # What the file holds for the member is the histogram's members, since the class is the
    # member's own type; a macro's pointer is the TH1F ROOT would give it, not the members.
    run_source(HELD, "held.C", ("held.root",))
    back = ROOT.TFile("held.root").Get("one")
    assert type(back.h).__name__ == "TH1F"
    assert (back.h.GetName(), back.h.GetBinContent(1)) == ("h", 3.0)


def test_a_class_of_roots_that_nothing_derives_from_is_a_base_by_its_own_description():
    decl = Declaration("C", 1, True, ("TObjString",), (Field("c", "char", "", ()),))
    catalogue = Catalogue({"C": decl})
    assert catalogue.info("C")[2][0][:4] == ("TStreamerBase", "TObjString", "", 0)
    buf = WBuffer()
    write_instance(buf, Instance("C", {"TObjString": {"fString": "s"}, "c": "A"}), catalogue)
    assert bytes(buf.data).endswith(b"\x01s\x41")
    assert Catalogue({}).tobject("TNamed") and not Catalogue({}).tobject("TAttLine")


def test_an_enumeration_is_an_int_by_its_own_name():
    decl = Declaration("C", 1, True, (), (Field("k", "EKind", "", ()),))
    elements = Catalogue({"C": decl}, frozenset({"EKind"})).info("C")[2]
    assert elements[0][3] == 3 and elements[0][8] == "EKind"


#: The class a program's class reaches as a *member* rather than as a base - a ``TDatime``
#: held by value, which ``roottest/root/io/bigevent``'s ``Event`` carries - exactly as ROOT
#: 6.40.04's own ``TClass::GetStreamerInfo`` describes it:
#:
#:   root -l -b -q -e 'auto *c = TClass::GetClass("TDatime"); printf("%#x v%d\\n",
#:     (unsigned)c->GetCheckSum(), c->GetStreamerInfo()->GetClassVersion());
#:     c->GetStreamerInfo()->GetElements()->ls();'
MEMBERS_OF_ROOTS = {
    "TDatime": (
        0xB44671EE,
        1,
        (
            (
                "TStreamerBasicType",
                "fDatime",
                "Date (relative to 1995) + time",
                13,
                4,
                0,
                0,
                NO_DIMS,
                "unsigned int",
                (),
            ),
        ),
    ),
}


def test_a_class_a_member_is_described_as_roots_streamer_info_describes_it():
    for name, described in MEMBERS_OF_ROOTS.items():
        assert INFOS[name] == described
    assert Catalogue({}).known("TDatime")


#: The arrays ROOT builds its own classes on, as the file ROOT wrote describes them - and as
#: ROOT 6.40.04's ``TClass::GetStreamerInfo`` describes an interpreted class that holds one,
#: which is why these numbers come from ``g4-like.root`` rather than from a running ROOT: an
#: interpreted ``Event``'s ``fArrayF`` is a ``TStreamerObjectAny`` of type 62, its ``fArrayI``
#: a ``TStreamerObjectAnyPointer`` of type 69, and its ``Track``'s ``fInts`` a
#: ``TStreamerObjectAny`` again. The counter ``fN`` of the base spells its type ``Int_t`` in
#: the file and ``int`` in memory, so the two disagree on the checksum, and only the file's
#: word is the one a reader of a file is handed.
ARRAYS_OF_ROOTS = ("TArray", "TArrayF", "TArrayI", "TArrayD")


def test_the_arrays_root_builds_its_classes_on_are_described_as_a_file_root_wrote_does():
    with open_root(DATA / "g4-like.root") as found:
        donor = dict(read_infos(found._source))
    for name in ARRAYS_OF_ROOTS:
        assert CARRIED_LAYOUTS[name] == donor[name], name
    sum_, version, elements = CARRIED_LAYOUTS["TArrayF"]
    assert (sum_, version, [element[0] for element in elements]) == (
        0x4700FA2E,
        1,
        ["TStreamerBase", "TStreamerBasicPointer"],
    )
    # The counter is the base's member, so the counted ``fArray`` names the class it lives in.
    assert elements[1][9] == (1, "fN", "TArray")


def test_a_member_that_is_one_of_the_array_classes_is_an_object_naming_it():
    fields = (Field("fArrayF", "TArrayF", "an array of floats", ()),
              Field("fArrayI", "TArrayI*", "a pointer to one", ()),
              Field("fArrayD", "TArrayD", "an array of doubles", ()))  # fmt: skip
    catalogue = Catalogue({"C": Declaration("C", 1, True, (), fields)})
    elements = catalogue.info("C")[2]
    assert [(element[0], element[3], element[8]) for element in elements] == [
        ("TStreamerObjectAny", 62, "TArrayF"),
        ("TStreamerObjectAnyPointer", 69, "TArrayI*"),
        ("TStreamerObjectAny", 62, "TArrayD"),
    ]
    # The file has to say what those classes look like - ROOT's own checksums and versions,
    # carried beside the program's classes in its streamer record - and no one else is told
    # of them, which is why they are carried rather than listed in ``INFOS``: a file that
    # only holds a histogram names no TArray at all.
    assert sorted(catalogue.entries()) == ["C", "TArrayD", "TArrayF", "TArrayI"]
    assert catalogue.entries()["TArrayI"] == CARRIED_LAYOUTS["TArrayI"]
    assert catalogue.used == {} and "TArrayI" not in INFOS


def test_a_member_of_one_of_roots_classes_is_an_object_any():
    fields = (
        Field("fDatime", "TDatime", "date and time", ()),
        Field("fDatimeP", "TDatime*", "-> a pointer to one", ()),
    )
    elements = Catalogue({"C": Declaration("C", 1, True, (), fields)}).info("C")[2]
    assert [element[:4] for element in elements] == [
        ("TStreamerObjectAny", "fDatime", "date and time", 62),
        ("TStreamerObjectAnyPointer", "fDatimeP", "-> a pointer to one", 68),
    ]
    assert [element[8] for element in elements] == ["TDatime", "TDatime*"]


def test_a_value_that_is_no_object_where_one_should_be_is_refused():
    decl = Declaration("C", 1, True, (), (Field("i", "Inner", "", ()),))
    inner = Declaration("Inner", 1, True, (), (Field("x", "int", "", ()),))
    with pytest.raises(UnsupportedFeatureError, match="a int stands where an object"):
        write_instance(WBuffer(), Instance("C", {"i": 3}), Catalogue({"C": decl, "Inner": inner}))


def test_a_clones_array_member_of_no_split_shape_is_kept_as_it_was_read():
    """A ``TClonesArray`` member comes back either as the objects it held or as the columns of a
    collection a tree split; a stream of any other shape is kept as read, as every pointer to a
    class this reader cannot make is."""
    from xrdroot.pyroot.core.declared import converted

    assert converted("nothing", parse_type("TClonesArray*"), None) == "nothing"


def test_a_pointer_read_to_a_class_no_one_declared_is_kept_as_read():
    from xrdroot.pyroot.core.declared import converted

    assert converted({"x": 1}, parse_type("Unknown*"), None) == {"x": 1}
    assert converted({"x": 1}, parse_type("Unknown"), None) == {"x": 1}
    assert converted(3, parse_type("Unknown"), None) == 3
    assert converted([1, 2], parse_type("int"), None).tolist() == [1, 2]
    assert converted(-1.5, parse_type("short"), 0) == -1


def test_a_container_standing_where_a_plain_list_does_takes_the_items_read():
    """The bigevent roottest's ``UShortVector`` derives from ``std::vector<UShort_t>``, so the
    elements arrive with a plain Python list where they go - and a list's ``insert`` takes a
    place and an item, where a C++ container's takes the item alone."""
    from xrdroot.pyroot.core.declared import converted

    made = converted([1, 2], parse_type("std::vector<unsigned short>"), [])
    assert list(made) == [1, 2]


def test_a_record_of_a_class_the_kit_makes_whole_is_given_to_the_object_read_into():
    # ROOT finishes a read in the object it was handed, so a TBufferFile round trip hands back
    # the object ``Streamer(buffer)`` was called on; where there is no such object, or it is
    # not of the record's class, the one made from the members is what comes back.
    from xrdroot.pyroot.core.declared import converted

    row = {"fName": "n", "fTitle": "t"}
    made = converted(row, parse_type("TNamed"), None)
    assert (made.GetName(), made.GetTitle()) == ("n", "t")
    assert converted(row, parse_type("TNamed"), ROOT.TNamed("old", "one")).GetTitle() == "t"
    assert converted(row, parse_type("TNamed"), ROOT.TObject()).GetName() == "n"


def _bitset(width: int, value: int) -> Bitset:
    """A ``std::bitset`` of ``width`` bits, as a translated macro holds one."""
    return Bitset(width, value)


def test_a_bitset_is_laid_out_as_the_container_of_its_bits_it_is():
    """ROOT calls a ``std::bitset<N>`` a ``TStreamerSTL`` of ``kSTLbitset`` holding a ``bool``
    per bit, in the room of the words its bits take."""
    decl = Declaration("C", 1, True, (), (Field("foo", "std::bitset<16>", "", ()),))
    assert Catalogue({"C": decl}).info("C")[2] == (
        ("TStreamerSTL", "foo", "", 300, 8, 0, 0, (0, 0, 0, 0, 0), "bitset<16>", (8, 18)),
    )


def test_a_bitset_member_is_written_as_its_count_and_then_a_byte_a_bit():
    """``0xfa2`` in a ``bitset<16>``: sixteen, then sixteen bytes, the lowest bit first."""
    decl = Declaration("C", 1, True, (), (Field("foo", "std::bitset<16>", "", ()),))
    made = Catalogue({"C": decl})
    buf = WBuffer()
    write_members(buf, Instance("C", {"foo": _bitset(16, 0xFA2)}), made)
    bits = [(0xFA2 >> at) & 1 for at in range(16)]
    assert bytes(buf.data) == b"\x40\x00\x00\x16\x00\x0a\x00\x00\x00\x10" + bytes(bits)


def test_a_bitset_standing_alone_and_an_array_of_them_are_written_one_bit_a_byte():
    """A bitset handed over by itself - ``WriteObjectAny`` - is the container it is, and an
    array of them is one record holding each one's count and bits in turn."""
    decl = Declaration("C", 1, True, (), (Field("b", "std::bitset<2>", "", (3,)),))
    made = Catalogue({"C": decl})
    alone = WBuffer()
    write_value(alone, "std::bitset<3>", _bitset(3, 0b101), made)
    assert bytes(alone.data) == b"\x40\x00\x00\x09\x00\x0a\x00\x00\x00\x03\x01\x00\x01"
    array = WBuffer()
    write_members(array, Instance("C", {"b": [_bitset(2, 0b01), None, _bitset(2, 0b10)]}), made)
    bits_each = b"\x00\x00\x00\x02"
    assert bytes(array.data).endswith(bits_each + b"\x01\x00"
                                        + bits_each + b"\x00\x00"
                                        + bits_each + b"\x00\x01")  # fmt: skip


def test_a_bitset_read_is_the_bitset_the_member_holds():
    """A macro compares one bitset with another, so the member is one and not the row of
    numbers the bits are on file - the stream's bits, or a bitset read already."""
    from xrdroot.pyroot.core.declared import converted

    found = parse_type("std::bitset<4>")
    read = converted(np.array([1, 0, 1, 1]), found, None)
    assert (read.size(), read.to_ulong()) == (4, 0b1101)
    assert converted(_bitset(4, 0b1101), found, None) == read


def test_a_tclonesarray_member_reads_back_as_the_objects_its_class_names():
    # A TClonesArray names its one class at the front of the array and holds its objects'
    # members; a macro's pointer to it is an array of that class's objects again.
    from xrdroot.buffer import Clones
    from xrdroot.pycint.execute import run_source as run
    from xrdroot.pyroot.core.collections import TClonesArray
    from xrdroot.pyroot.core.declared import converted

    run("class Dot { public: double fX; };\nint nothing() { return 0; }", "dots.C", ())
    held = Clones([{"fX": 1.5}, {"fX": -2.0}], "Dot")
    back = converted(held, parse_type("TClonesArray*"), None)
    assert isinstance(back, TClonesArray)
    assert [type(dot).__name__ for dot in back] == ["Dot", "Dot"]
    assert [dot.fX for dot in back] == [1.5, -2.0]
    # A list read for a class nothing knows is left as it was read.
    assert converted([1, 2], parse_type("Unknown*"), None) == [1, 2]


def test_a_pointer_to_numbers_is_as_long_as_the_entry_says():
    # `double *fV; //[fN]` is an array whose length the stream writes per entry; ROOT hands
    # the member a new one, so an entry with more values than the one before it is not cut
    # down to the length the constructor left.
    from xrdroot.pyroot.core.declared import converted

    held = np.zeros(2)
    five = converted([0.5, 1.5, 2.5, 3.5, 4.5], parse_type("double*"), held)
    assert isinstance(five, np.ndarray) and len(five) == 5
    assert (five[0], five[-1]) == (0.5, 4.5)
    assert len(converted([1.0], parse_type("double*"), five)) == 1
    assert converted("text", parse_type("char*"), None) == "text"
    assert converted(2.5, parse_type("double*"), None) == 2.5
    assert converted(-1.5, parse_type("Short_t*"), None) == -1


def test_one_of_roots_classes_read_a_member_at_a_time_is_made_again():
    # A TRefArray read as its members is the array again, which a macro's destructor calls
    # Delete on - what the kit registers for a class it makes from a record's members.
    from xrdroot.buffer import Named
    from xrdroot.pyroot.core.declared import converted

    row = Named({"fSize": 2, "fLowerBound": 0, "fLast": 0}, "TRefArray")
    back = converted(row, parse_type("TRefArray*"), None)
    assert type(back).__name__ == "TRefArray" and hasattr(back, "Delete")
    assert back.GetEntries() == 0


def test_a_root_member_is_read_by_its_getter_with_or_without_the_get_prefix():
    # ROOT names a getter after the member without its ``f`` - ``GetLast`` for ``fLast`` - but
    # not always with a ``Get``: ``TObjArray::fLowerBound`` is read by ``LowerBound``, so a
    # member written by the layout alone is the number it holds rather than None.
    arr = ROOT.TObjArray()
    arr.SetName("items")
    assert _root_member(arr, "fLast") == -1
    assert _root_member(arr, "fLowerBound") == 0


def test_a_root_member_with_no_getter_at_all_is_the_attribute_itself():
    # A class of ROOT's the kit keeps by name - a drawing class's ``fLineColor`` - has no
    # getter to ask, and the member is what the object holds.
    class Kept:
        fLineColor = 4

    assert _root_member(Kept(), "fLineColor") == 4
    assert _root_member(Kept(), "fLineStyle") is None


def test_one_of_roots_collections_is_written_by_the_members_its_layout_names():
    # A ``TObjArray`` among a declared class's members has no record of its own here, so it
    # is written by what its streamer info names - its name, its size, its lower bound and
    # the index of its last filled slot. An array's ``fSize`` is the slots it has room for,
    # which ROOT's is made with sixteen of.
    arr = ROOT.TObjArray()
    arr.SetName("items")
    arr.Add(ROOT.TNamed("one", ""))
    row = root_row(arr, "TObjArray")
    held = row["TSeqCollection"]["TCollection"]
    assert (held["fName"], held["fSize"]) == ("items", 16)
    assert (row["fLowerBound"], row["fLast"]) == (0, 0)


def test_a_clones_array_member_names_the_array_and_not_the_class_it_holds():
    # The tag in front of an object says what the object is; a TClonesArray says inside
    # which class its elements are, so the tag is the array's - ROOT reads an object of the
    # wrong class otherwise, and gives up on the record with a byte-count error.
    from xrdroot.wdobjects import Clones as Written

    bag = Declaration("Bag", 1, True, (), (Field("t", "TClonesArray*", "", ()),))
    blip = Declaration("Blip", 1, True, (), (Field("x", "double", "", ()),))
    catalogue = Catalogue({"Bag": bag, "Blip": blip})
    buf = WBuffer()
    held = Written("Blip", "", [Instance("Blip", {"x": 1.5})])
    write_instance(buf, Instance("Bag", {"t": held}), catalogue)
    data = bytes(buf.data)
    assert b"TClonesArray\x00" in data
    assert b"Blip\x00" not in data  # the class is named once, inside the array, as "Blip;0"


def test_a_char_array_member_is_the_string_it_holds():
    # `char fType[20]` is text, which a macro compares with strcmp and searches with strstr -
    # ROOT streams it as the characters, not as twenty numbers.
    from xrdroot.pyroot.core.declared import converted

    held = np.zeros(20, "int8")
    held[:5] = np.frombuffer(b"type0", "int8")
    assert converted(held, parse_type("char"), None) == "type0"
    assert converted(b"type1\x00junk", parse_type("char"), None) == "type1"  # up to the NUL
    assert converted(b"ab", parse_type("char"), None) == "ab"  # no NUL at all
    assert converted(b"\xff", parse_type("char"), None) == "\udcff"  # not UTF-8: carried through
    assert converted(65, parse_type("char"), 0) == 65  # a plain char is still a number
    assert converted(np.zeros(3, "int32"), parse_type("char"), None).tolist() == [0, 0, 0]


def test_a_tbits_member_of_a_whole_object_is_the_bits_it_holds():
    # A TBits held by value comes back as the bits, which a macro walks with FirstSetBit and
    # asks with TestBitNumber - the members a file holds are not its storage.
    from xrdroot.buffer import Named
    from xrdroot.pyroot.core.declared import converted

    raw = np.zeros(2, np.uint8)
    raw[0] = 0b00010100  # bits 2 and 4
    row = Named({"fNbits": 12, "fNbytes": 2, "fAllBits": raw}, "TBits")
    bits = converted(row, parse_type("TBits"), None)
    assert type(bits).__name__ == "TBits" and bits.GetNbits() == 12
    assert [at for at in range(12) if bits.TestBitNumber(at)] == [2, 4]


def test_a_root_class_held_by_value_with_no_factory_is_filled_where_it_stands():
    # A class of ROOT's the kit has no maker for is given its members in the object the
    # member already holds, which is how ROOT reads into the object it was handed.
    from xrdroot.pyroot.core.declared import converted

    held = ROOT.TAttLine()
    back = converted({"fLineColor": 4}, parse_type("TAttLine"), held)
    assert back is held and back.GetLineColor() == 4
    assert converted({"fLineColor": 4}, parse_type("TAttLine"), None) == {"fLineColor": 4}


def test_roots_members_without_a_setter_are_left_as_they_are():
    from xrdroot.pyroot.core.declared import fill_root

    named = ROOT.TNamed("n", "t")
    fill_root(named, {"TObject": {"fUniqueID": 4}, "fTitle": "u", "fNoSetter": 1})
    assert (named.GetName(), named.GetTitle(), named.GetUniqueID()) == ("n", "u", 4)


ARRAYED = r"""
#include "TObjArray.h"
class Holder {
public:
   int n = 0;
   TObjArray *items = nullptr;
};
"""


def _arrayed(*slots):
    """The bytes of a ``Holder`` as ROOT writes one - its number, and then the
    ``TObjArray::Streamer`` form of its array: the record's version, its ``TObject``, its
    name, its size and lower bound, and one tagged object per slot, a hole as the zero of a
    null pointer."""
    out = WBuffer()
    record = out.start(1)
    out.i32(3)
    tag = out.tag("TObjArray")
    array = out.start(3)
    out.tobject()
    out.string("items")
    out.i32(len(slots))
    out.i32(0)
    for slot in slots:
        if slot is not None:
            held = out.tag("TNamed")
            out.named(slot, "for file")
            out.end(held)
        else:
            out.u32(0)
    out.end(array)
    out.end(tag)
    out.end(record)
    return bytes(out.data)


def _read_holder(payload):
    """A ``Holder`` read back from ``payload`` as a buffer's object is: by the reader for its
    class, its record converted to the class as the program declares it now."""
    from xrdroot.buffer import Buffer
    from xrdroot.pyroot.core.declared import catalogue_for, converted, new_value
    from xrdroot.rdobjects import reader_for

    run_source(ARRAYED, "arrayed.C", call=False)
    row = reader_for("Holder", catalogue_for("Holder"))(Buffer(payload))
    return converted(row, parse_type("Holder"), new_value("Holder"))


def _root_named(name):
    """One ``TNamed`` as a collection's reader hands it back: its members, and its class."""
    from xrdroot.buffer import Named

    return Named({"TObject": {"fUniqueID": 0, "fBits": 0}, "fName": name, "fTitle": "t"},
                 "TNamed")  # fmt: skip


def test_a_tobjarray_read_back_is_the_namespaces_array_not_the_list_it_read_as():
    holder = _read_holder(_arrayed("objectone", "objecttwo"))
    assert type(holder.items).__name__ == "TObjArray"
    assert [item.GetName() for item in holder.items] == ["objectone", "objecttwo"]
    assert [(item.GetTitle(), item.ClassName()) for item in holder.items] == [
        ("for file", "TNamed"),
        ("for file", "TNamed"),
    ]


def test_an_array_read_into_an_object_already_there_keeps_its_name_and_its_slots():
    from xrdroot.pyroot.core.declared import converted

    current = ROOT.TObjArray()
    current.SetName("persist")
    current.Add(ROOT.TNamed("stale", "before the read"))
    made = converted([_root_named("one"), None, _root_named("two")], parse_type("TObjArray*"),
                     current)  # fmt: skip
    assert made is current and made.GetName() == "persist"
    assert [item.GetName() for item in made if item is not None] == ["one", "two"]
    assert (made.GetEntriesFast(), made.At(1)) == (3, None)  # a slot never filled stays a hole


def test_an_array_made_where_the_member_was_null_is_named_from_the_bytes():
    holder = _read_holder(_arrayed("objectone"))
    assert holder.items.GetName() == "items"
    assert [item.GetName() for item in holder.items] == ["objectone"]


def test_an_array_read_back_into_an_object_already_there_takes_the_name_on_file():
    from xrdroot.buffer import Written
    from xrdroot.pyroot.core.declared import converted

    current = ROOT.TObjArray()
    current.SetName("persist")
    made = converted(Written([_root_named("one")], "all"), parse_type("TObjArray*"), current)
    assert made is current and made.GetName() == "all"  # ROOT reads the name into the object


def test_a_list_read_back_is_the_namespaces_list_in_the_order_it_was_written():
    from xrdroot.pyroot.core.declared import converted

    made = converted([_root_named("one"), _root_named("two")], parse_type("TList"), None)
    assert (type(made).__name__, [item.GetName() for item in made]) == (
        "TList",
        ["one", "two"],
    )


def test_a_collection_with_an_entry_of_a_declared_class_is_made_into_one():
    from xrdroot.buffer import Named
    from xrdroot.pyroot.core.declared import converted

    run_source(ARRAYED, "arrayed.C", call=False)
    made = converted([Named({"n": 3}, "Holder")], parse_type("TObjArray*"), None)
    assert (type(made[0]).__name__, made[0].n) == ("Holder", 3)


def test_a_collection_whose_class_this_kit_lacks_reads_as_the_list_it_was(monkeypatch):
    from xrdroot.pyroot.core import declared

    assert type(declared.converted([1], parse_type("TObjArray*"), None)).__name__ == "TObjArray"
    monkeypatch.setattr(declared, "_collection_class", lambda named: None)
    assert declared.converted([1], parse_type("TObjArray*"), None) == [1]


def test_an_entry_of_no_class_and_one_of_no_name_are_kept_as_they_were_read():
    from xrdroot.buffer import Named
    from xrdroot.pyroot.core.declared import converted

    kept = converted(["TNamed"], parse_type("TList"), None)  # a name stepped over, not an object
    assert (type(kept).__name__, list(kept)) == ("TList", ["TNamed"])
    record = converted([{"fName": "x"}], parse_type("TList"), None)  # a record naming no class
    assert list(record) == [{"fName": "x"}]
    unknown = converted([Named({"fName": "x"}, "TNoSuchClass")], parse_type("TList"), None)
    assert list(unknown) == [{"fName": "x"}]


def test_a_collection_this_kit_has_no_class_for_reads_as_the_list_it_was():
    from xrdroot.pyroot.core.declared import converted

    assert converted([1, 2], parse_type("TBtree"), None) == [1, 2]
    assert converted({"fName": "x"}, parse_type("TObjArray*"), None) == {"fName": "x"}


LINKED = r"""
class Node {
public:
   int v = 0;
   Node *next = nullptr;
};
void linked(const char *name) {
   Node first;
   first.v = 1;
   first.next = new Node();
   first.next->v = 2;
   TFile f(name, "RECREATE");
   f.WriteObject(&first, "n");
}
"""


def test_a_class_that_points_at_its_own_kind_is_written_and_read_link_by_link():
    run_source(LINKED, "linked.C", ("linked.root",))
    first = ROOT.TFile("linked.root").Get("n")
    assert (first.v, first.next.v, first.next.next) == (1, 2, None)


TREE = r"""
#include <vector>
#include <string>
class Track { public: float pt = 1; Track() {} Track(float p) : pt(p) {} };
class Event : public TObject {
public:
   int n = 0;
   std::string tag;
   std::vector<Track> tracks;
   ClassDefOverride(Event, 3);
};
class Flat { public: double x = 0; };
void tree(const char *name) {
   {
      TFile f(name, "RECREATE");
      TTree t("T", "events");
      Event *e = new Event;
      Flat flat;
      t.Branch("event", &e);
      t.Branch("flat", &flat, 32000, 0);
      for (int i = 0; i < 3; ++i) {
         e->n = i;
         e->tag = Form("evt%d", i);
         e->tracks.clear();
         for (int j = 0; j < i; ++j) e->tracks.push_back(Track(j + 0.5));
         flat.x = i / 2.0;
         t.Fill();
      }
      t.Write();
   }
   TFile f(name);
   TTree *t = (TTree *)f.Get("T");
   Event *e = nullptr;
   Flat *flat = nullptr;
   t->SetBranchAddress("event", &e);
   t->SetBranchAddress("flat", &flat);
   for (int i = 0; i < t->GetEntries(); ++i) {
      t->GetEntry(i);
      printf("%d %s %d %g %g\n", e->n, e->tag.c_str(), (int)e->tracks.size(),
             e->tracks.size() ? e->tracks.back().pt : -1.0, flat->x);
   }
}
"""


def test_a_branch_of_a_class_this_writer_does_not_split_is_written_whole(capfd):
    run_source(TREE, "tree.C", ("tree.root",))
    assert capfd.readouterr().out.splitlines() == [
        "0 evt0 0 -1 0",
        "1 evt1 1 0.5 0.5",
        "2 evt2 2 1.5 1",
    ]
    with open_root("tree.root") as f:
        infos = f._source.streamers()
    assert {"Event", "Track", "Flat"} <= set(infos)


DECLARED_CONTAINERS = r"""
#include <vector>
#include "TFile.h"
#include "TTree.h"
class Filled { public: int a = 12; double b = 32.23; Filled() {} };
class Held { public: int x = 3; virtual ~Held() {} };
class Item : public Held {
public:
   double c = 65.22;
   Filled d;
   int e = 8;
   Item() {}
};
class Extra : public Item { public: int f = 34; Extra() {} };
void containers(const char *name) {
   {
      TFile f(name, "RECREATE");
      TTree t("T", "containers of a macro's classes");
      std::vector<Item> *v = new std::vector<Item>;
      std::vector<Item*> *p = new std::vector<Item*>;
      t.Branch("v", &v);
      t.Branch("vns", &v, 32000, 0);
      t.Branch("p", &p);
      Item one; one.c = 1.5; one.e = 7;
      v->push_back(one);
      v->push_back(Item());
      p->push_back(new Extra());
      p->push_back(new Item());
      p->push_back(nullptr);
      t.Fill();
      t.Write();
   }
   TFile f(name);
   TTree *t = (TTree *)f.Get("T");
   std::vector<Item> *rv = nullptr;
   std::vector<Item> *rvns = nullptr;
   std::vector<Item*> *rp = nullptr;
   t->SetBranchAddress("v", &rv);
   t->SetBranchAddress("vns", &rvns);
   t->SetBranchAddress("p", &rp);
   t->GetEntry(0);
   printf("v %d %g %d %d\n", (int)rv->size(), rv->at(0).c, rv->at(0).e, rv->at(0).d.a);
   printf("vns %g %d %d\n", rvns->at(1).c, rvns->at(1).e, rvns->at(1).d.a);
   printf("p %d %g %d\n", (int)rp->size(), rp->at(0)->c, rp->at(1)->e);
}
"""


def test_a_branch_of_a_container_of_a_declared_class_round_trips_both_split_levels(capfd):
    """A ``std::vector`` of a macro's own class is branched whole - the class's version and
    checksum, then every member of every object in turn - and read back into the container
    the pointer was declared for, each item the object its members say, both split levels
    the one shape; the file describes the class the items are of, as ROOT's does."""
    run_source(DECLARED_CONTAINERS, "containers.C", ("containers.root",))
    assert capfd.readouterr().out.splitlines() == [
        "v 2 1.5 7 12",
        "vns 65.22 8 12",
        "p 3 65.22 8",
    ]
    with open_root("containers.root") as f:
        infos = f._source.streamers()
    assert {"Item", "Held", "Filled"} <= set(infos)


BRANCHED_TWICE = r"""
#include <vector>
#include "TFile.h"
#include "TTree.h"
class Filled { public: int a = 12; double b = 32.23; Filled() {} };
class Item { public: double c = 65.22; Filled d; int e = 8; Item() {} };
void twice(const char *name) {
   {
      TFile f(name, "RECREATE");
      TTree t("T", "a container branched twice under one name");
      std::vector<Item> *v = new std::vector<Item>;
      t.Branch("v", &v);
      t.Branch("v", &v);
      Item one; one.c = 1.5; one.e = 7;
      v->push_back(one);
      v->push_back(Item());
      t.Fill();
      t.Write();
   }
   TFile f(name);
   TTree *t = (TTree *)f.Get("T");
   std::vector<Item> *rv = nullptr;
   t->SetBranchAddress("v", &rv);
   t->GetEntry(0);
   printf("v %d %g %d %d\n", (int)rv->size(), rv->at(0).c, rv->at(0).e, rv->at(0).d.a);
}
"""


def test_a_container_of_a_declared_class_branched_a_second_time_is_filled(capfd):
    """Branching one name twice binds the address the reading side would have, and the
    object a branch walks is the container that address wraps rather than the address: a
    ``Fill`` still walks the ``std::vector`` the program gave it, which is what
    ``roottest``'s ``datamodelevolution`` writes ``TestVectorA`` twice to ask. ROOT keeps the
    second ``Branch`` of a name as the first one, and so does this.

    The writer read the address itself before, and ``TypeError: 'Vector' object is not
    iterable`` is what a macro that fills such a branch got.
    """
    run_source(BRANCHED_TWICE, "twice.C", ("twice.root",))
    assert capfd.readouterr().out.splitlines() == ["v 2 1.5 7 12"]


def test_a_pointer_in_a_container_of_a_declared_class_round_trips_as_its_own_class():
    """A container of pointers holds objects of the class it declares and of classes
    derived from it - the file describes every one of them - and each item read back is
    made the class the stream named it, a null pointer the nothing it was written as."""
    run_source(DECLARED_CONTAINERS, "containers.C", ("containers.root",))
    vector = ROOT.std.vector["Item*"]
    with ROOT.TFile.Open("containers.root") as opened:
        tree = opened.Get("T")
        held = vector()
        tree.SetBranchAddress("p", held)
        tree.GetEntry(0)
        back = [type(one).__name__ for one in held.data()]
    assert back == ["Extra", "Item", "NoneType"]
    with open_root("containers.root") as f:
        infos = f._source.streamers()
    assert {"Item", "Held", "Filled", "Extra"} <= set(infos)


VECTOR_POINTER = r"""
#include <vector>
#include "TObject.h"
#include "TTree.h"
#include "TFile.h"
class Track : public TObject {
   double fEnergy;
public:
   Track(double energy = -99.99) : fEnergy(energy) {}
   ClassDefOverride(Track, 1);
};
class TopLevel {
   vector<Track> fTracks;
   vector<Track> *fTracksPtr;
public:
   TopLevel() : fTracksPtr(0) {}
   virtual ~TopLevel() { delete fTracksPtr; }
   void AddTrack(int seed) {
      if (fTracksPtr == 0) fTracksPtr = new vector<Track>;
      Track t(seed);
      fTracks.push_back(t);
      fTracksPtr->push_back(t);
   }
};
class TopLevelCl {
   vector<Track> fTracks;
   vector<Track> *fTracksPtr;
public:
   TopLevelCl() : fTracksPtr(0) {}
   virtual ~TopLevelCl() { delete fTracksPtr; }
   void AddTrack(int seed) {
      if (fTracksPtr == 0) fTracksPtr = new vector<Track>;
      Track t(seed);
      fTracks.push_back(t);
      fTracksPtr->push_back(t);
   }
   ClassDef(TopLevelCl, 2);
};
void writevector() {
   TFile *f = new TFile("vectorfile.root", "RECREATE");
   TTree *t = new TTree("tree", "test tree");
   TopLevel *obj = new TopLevel;
   TopLevelCl *objcl = new TopLevelCl;
   t->Branch("Top", "TopLevel", &obj, 32000, 0);
   t->Branch("TopSplit99.", "TopLevel", &obj, 32000, 99);
   t->Branch("TopCl", "TopLevelCl", &objcl, 32000, 0);
   t->Branch("TopClSplit99.", "TopLevelCl", &objcl, 32000, 99);
   obj->AddTrack(33);
   obj->AddTrack(77);
   objcl->AddTrack(11);
   objcl->AddTrack(66);
   t->Fill();
   f->Write();
   f->Close();
}
"""


def test_a_pointer_to_a_vector_of_objects_is_written_as_the_container_it_points_at():
    """ROOT streams a ``vector<T>*`` member as the vector it points at, so the roottest's
    ``WriteVector`` writes ``fTracksPtr`` exactly as it writes ``fTracks``, split or whole.

    The value the translator hands over is the container's contents, and the member's type
    says ``vector<Track> *``, so the stars must not send it down the object path: it was
    refused as a Track standing where an object of a class should be written.
    """
    run_source(VECTOR_POINTER, "writevector.C")
    tree = ROOT.TFile("vectorfile.root").Get("tree")
    assert [branch.GetName() for branch in tree.GetListOfBranches()] == [
        "Top",
        "TopSplit99.",
        "TopCl",
        "TopClSplit99.",
    ]
    with open_root("vectorfile.root") as f:
        infos = f._source.streamers()
    assert {"TopLevel", "TopLevelCl", "Track"} <= set(infos)


POINTERS = r"""
#include <utility>
#include <vector>
#include "TObject.h"
class Track : public TObject {
public:
   int fX;
   Track(int x = 1) : fX(x) {}
   ClassDef(Track, 1);
};
class Holder : public TObject {
public:
   std::vector<Track> *fV;
   std::pair<Track, int> *fPair;
   Holder() : fV(new std::vector<Track>(2, Track(1))),
              fPair(new std::pair<Track, int>(Track(3), 7)) {}
   ClassDef(Holder, 1);
};
void pointers() {}
"""


def test_a_pointer_to_a_container_is_plain_data_and_a_pointer_to_a_pair_is_an_object():
    """``_plain``'s contract is objects as instances and containers as lists; a pointer adds
    nothing to it, since ROOT streams a pointer as the thing it points at.

    A bare ``pair<A,B>`` is the one exception: the declaration describes it as a class of its
    own, written through its members, so a pair's pointer stays on the object path - the
    container path knows only the pair a *map* holds.
    """
    run_source(POINTERS, "pointers.C")
    holder = find_class("Holder")
    assert holder is not None
    catalogue = catalogue_for("Holder")
    made = holder()
    held = plain_value(made.fV, "vector<Track>*", catalogue)
    assert [item.classname for item in held] == ["Track", "Track"]
    pair = plain_value(made.fPair, "pair<Track,int>*", catalogue)
    assert isinstance(pair, Instance)
    assert (pair.classname, pair.members["second"]) == ("pair<Track,int>", 7)


ZERO = r"""
struct MyS0 { static constexpr short Class_Version() { return 0; } int x = 4; };
struct MyS1 { static constexpr short Class_Version() { return 1; } };
void zero() {
   MyS0 s0;
   MyS1 s1;
   TMemFile f("mem19371.root", "RECREATE");
   f.WriteObject(&s0, "s0");
   f.WriteObject(&s1, "s1");
   printf("%d %d %d %d\n", f.Get<MyS0>("s0")->x, f.Get<MyS1>("s1") != nullptr,
          f.GetKey("s0")->GetObjlen(), f.GetKey("s1")->GetObjlen());
}
"""


def test_a_class_with_a_version_and_no_classdef_is_foreign_and_reads_back_while_written(capfd):
    run_source(ZERO, "zero.C")
    assert capfd.readouterr().out == "4 1 14 10\n"


RESIZED = r"""
#include <vector>
class Slot { public: int v = 6; };
class Slots { public: std::vector<Slot> slots; Slots() { slots.resize(2); } };
void resized(const char *name) {
   Slots s;
   TFile f(name, "RECREATE");
   f.WriteObject(&s, "s");
}
"""


def test_the_slots_resize_made_are_written_as_default_made_objects():
    run_source(RESIZED, "resized.C", ("resized.root",))
    back = ROOT.TFile("resized.root").Get("s")
    assert [slot.v for slot in back.slots] == [6, 6]
    from xrdroot.pyroot.core.declared import _present, catalogue_of, find_class

    catalogue = catalogue_of(find_class("Slots"))
    assert _present(None, parse_type("Slot"), catalogue).v == 6  # a slot not made yet


EVENT = r"""
#include "TClonesArray.h"
#include "TRef.h"
#include "TBits.h"
#include "TH1F.h"
#include <vector>
class Hit : public TObject {
public:
   float fE = 0;
   Hit() {}
   Hit(float e) : fE(e) {}
   Hit(const Hit &other) : TObject(other), fE(other.fE + 100) {}
   ClassDefOverride(Hit, 2);
};
class Evt : public TObject {
public:
   char fType[8];
   char *fName;
   int fN = 0;
   Double32_t *fValues; //[fN][0,10,16]
   std::vector<Double32_t> fMore;
   TClonesArray *fHits; //->
   TRef fLast;
   TBits fBits;
   TH1F *fH;
   Evt() : fName(nullptr), fValues(0), fHits(new TClonesArray("Hit", 10)), fH(0) {}
   void Build(int n) {
      strcpy(fType, "kind");
      fName = (char *)"evt";
      fN = n;
      fValues = new Double32_t[n];
      for (int i = 0; i < n; ++i) { fValues[i] = i; new ((*fHits)[i]) Hit(i + 0.5); }
      if (fValues) fMore.push_back(2.5);
      Hit *first = (Hit *)fHits->At(0);
      fLast = first;
      fBits.SetBitNumber(3);
      fH = new TH1F("h", "h", 4, 0, 4);
      fH->Fill(1);
   }
   ClassDefOverride(Evt, 1);
};
void event(const char *name) {
   TFile f(name, "RECREATE");
   TTree t("T", "events");
   Evt *e = new Evt;
   t.Branch("event", &e, 32000, 0);
   e->Build(3);
   t.Fill();
   t.Write();
}
"""


def test_an_event_of_objects_references_and_histograms_goes_whole_into_a_tree():
    run_source(EVENT, "event.C", ("event.root",))
    with open_root("event.root") as f:
        entry = f.tree("T")["event"].array(0, 1)[0]
    expect(
        # sixteen bits over [0, 10], as ROOT 6.40 reads this same macro's entry back
        (
            (entry["fName"], entry["fN"], list(entry["fValues"])),
            ("evt", 3, [0.0, 1.00006103515625, 1.999969482421875]),
        ),
        (bytes(entry["fType"][:4]), b"kind"),
        ((len(entry["fHits"]), entry["fHits"][2]["fE"]), (3, 2.5)),
        (list(entry["fMore"]), [2.5]),
    )


def test_an_overload_taking_an_object_is_not_chosen_for_a_number(capfd):
    run_source(
        "class P { public: float x; P(float v) : x(v) {} P(const P &o) : x(o.x + 1) {} };\n"
        'void pick() { P a(2.5); P b(a); printf("%g %g\\n", a.x, b.x); }',
        "pick.C",
    )
    assert capfd.readouterr().out == "2.5 3.5\n"


def test_roots_objects_among_members_are_handed_to_the_writer_as_it_takes_them():
    from xrdroot.pyroot.core.declared import _clones, _root_object
    from xrdroot.wdobjects import Clones

    catalogue = Catalogue({})
    line = _root_object(ROOT.TLine(0, 0, 1, 1), "TLine", catalogue)
    assert (line.classname, line.members["fX2"]) == ("TLine", 1.0)
    assert _root_object(ROOT.TObject(), "TNoSuch", catalogue) is not None
    named = ROOT.TClonesArray("TNamed")
    assert _clones(named, catalogue) == Clones("TNamed", "TNameds", [], bypass=True)
    assert _clones(named, catalogue).classname == "TNamed"
    decl = Declaration("Slot", 1, True, (), (Field("v", "int", "", ()),))
    buf = WBuffer()
    write_instance(buf, Instance("Slot", {"v": 1}), Catalogue({"Slot": decl}))
    assert _clones(ROOT.TClonesArray("Slot"), Catalogue({"Slot": decl})).name == "Slots"
    never_declared = _clones(ROOT.TClonesArray("NoSuchClass"), Catalogue({}))
    assert (never_declared.classname, never_declared.items) == ("NoSuchClass", [])
    holder = Declaration("H", 1, True, (), (Field("c", "TClonesArray*", "->", ()),))
    write_instance(
        WBuffer(), Instance("H", {"c": Clones("Slot", "Slots", [None])}),
        Catalogue({"H": holder, "Slot": decl}),
    )  # fmt: skip


def test_an_overload_taking_a_string_class_takes_a_c_string():
    out = run_source(
        "int pick(double x) { return 3; }\nint pick(const TString &s) { return 1; }\n"
        'int pick(int n[2]) { return 2; }\nint which() { return pick("abc") * 10 + pick(1.5); }',
        "which.C",
    )
    assert out == 13


def test_a_std_array_member_is_the_fixed_array_root_lays_out():
    """ROOT 6.40 writes ``std::array<int,4>`` as the ``int a[4]`` it is - a
    ``TStreamerBasicType`` whose type carries the array offset, its size four values' worth
    and four as the length - which is what a member of one is read back by."""

    def catalogue(*fields, bases=()):
        return Catalogue({"C": Declaration("C", 1, True, bases, fields)})

    info = catalogue(
        Field("a0", "std::array<int,4>", "", ()), Field("a1", "std::array<float,2>", "", ())
    ).info("C")
    assert info[2] == (
        ("TStreamerBasicType", "a0", "", 23, 16, 4, 1, (4, 0, 0, 0, 0), "int", ()),
        ("TStreamerBasicType", "a1", "", 25, 8, 2, 1, (2, 0, 0, 0, 0), "float", ()),
    )
    # An array of objects is not a basic type's array, and is refused rather than guessed.
    with pytest.raises(UnsupportedFeatureError, match=r"C::v is a std::array<Thing,2>, which"):
        catalogue(Field("v", "std::array<Thing,2>", "", ())).info("C")
    # ... and so is a length that is no number anything can count at compile time.
    with pytest.raises(UnsupportedFeatureError, match=r"C::v is a std::array<int,n>, which"):
        catalogue(Field("v", "std::array<int,n>", "", ())).info("C")


def test_the_length_of_a_std_array_must_be_a_comment_free_whole_number():
    """``std::array<int,n>`` of a length nothing can count is refused, and so is one written
    with stars or another template's arguments."""
    from xrdroot.wdeclared import _whole, parse_type

    assert _whole(parse_type("4")) == 4
    assert _whole(parse_type("std::vector<int>")) is None
    assert _whole(parse_type("T*")) is None
    assert _whole(parse_type("n")) is None  # a name, not a number


def test_a_fixed_array_is_taken_apart_into_what_it_holds_and_its_lengths():
    """``std::array`` of ``std::array`` is one fixed array of the innermost type, as many
    dimensions as the nesting asks for, outermost first - and anything else is no fixed
    array at all, so that another member rule may take it."""
    from xrdroot.wdeclared import _array_shape, parse_type

    assert _array_shape(parse_type("std::array<std::array<int,4>,3>")) == (
        parse_type("int"), (3, 4))  # fmt: skip
    assert _array_shape(parse_type("std::array<int,4>")) == (parse_type("int"), (4,))
    for nothing in (
        "int",
        "std::array<int,4>*",
        "std::array<int*>",
        "std::array<std::array<int*>,3>,3",
        "std::array<int,0>",
        "std::array<std::array<int>,3>",
        "std::array<std::array<int,3>,n>",
        "std::array<T*,3>",
    ):
        assert _array_shape(parse_type(nothing)) is None, nothing


def test_a_std_array_of_a_std_array_is_the_two_dimensional_array_root_lays_out():
    """ROOT 6.40 resolves ``std::array<std::array<int,3>,3>`` to the element it gives
    ``int a[3][3]``: one ``int`` element, nine values' worth of room, a length of nine, two
    dimensions outermost first - the oracle's answer for the stdarray roottest's ``a2``,
    which prints ``Is Basic: 23`` and two maximum indices of three, as its ``a3`` does."""

    def catalogue(*fields):
        return Catalogue({"C": Declaration("C", 1, True, (), fields)})

    info = catalogue(Field("a2", "std::array<std::array<int,3>,3>", "", ()),
                     Field("a3", "int", "", (3, 3)),
                     Field("a8", "std::array<std::array<float,3>,3>", "", ()),
                     Field("b", "std::array<std::array<int,4>,3>", "", ()),
                     Field("c", "std::array<std::array<std::array<int,2>,4>,3>", "", ()),
                     ).info("C")  # fmt: skip
    assert info[2] == (
        ("TStreamerBasicType", "a2", "", 23, 36, 9, 2, (3, 3, 0, 0, 0), "int", ()),
        ("TStreamerBasicType", "a3", "", 23, 36, 9, 2, (3, 3, 0, 0, 0), "int", ()),
        ("TStreamerBasicType", "a8", "", 25, 36, 9, 2, (3, 3, 0, 0, 0), "float", ()),
        ("TStreamerBasicType", "b", "", 23, 48, 12, 2, (3, 4, 0, 0, 0), "int", ()),
        ("TStreamerBasicType", "c", "", 23, 96, 24, 3, (3, 4, 2, 0, 0), "int", ()),
    )


def test_a_std_array_of_a_std_array_writes_its_values_row_by_row_as_its_plain_array_does():
    """The values of a nested array go as the flattened nine ints it holds, in the order
    ``std::array`` holds them - the very bytes its plain ``int a[3][3]`` twin writes, which
    is what a reader of the superposed layout expects."""
    made = Catalogue({"C": Declaration("C", 1, True, (), (
        Field("a2", "std::array<std::array<int,3>,3>", "", ()),
        Field("a3", "int", "", (3, 3))))})  # fmt: skip
    rows = [[1, 2, 3], [1, 2, 3], [1, 2, 3]]
    buf = WBuffer()
    write_members(buf, Instance("C", {"a2": rows, "a3": rows}), made)
    nine = b"".join(value.to_bytes(4, "big") for row in rows for value in row)
    assert bytes(buf.data) == nine + nine  # the nested member's nine ints, then the plain's


def test_a_std_array_nested_deeper_than_root_records_is_refused_by_name():
    """ROOT's ``TStreamerElement`` records five array dimensions; a member nested deeper is
    refused rather than written with a shape a reader cannot recover."""
    deep = "std::array<" * 6 + "int,2" + ">,2" * 5 + ">"
    made = Catalogue({"C": Declaration("C", 1, True, (), (Field("v", deep, "", ()),))})
    with pytest.raises(UnsupportedFeatureError, match=r"C::v is a std::array.*nested 6 arrays"):
        made.info("C")


def test_a_std_array_of_a_std_array_of_objects_is_one_element_of_two_dimensions():
    """An array of objects nested in another is still one element - the object's type with
    the array offset on it, every value's worth of room, two dimensions outermost first."""

    def catalogue(*fields):
        return Catalogue(
            {
                "C": Declaration("C", 1, True, (), fields),
                "A": Declaration("A", 1, True, (), (Field("x", "int", "", ()),)),
            }
        )

    info = catalogue(Field("v", "std::array<std::array<A,3>,3>", "", ()),
                     Field("w", "std::array<A,9>", "", ())).info("C")  # fmt: skip
    assert info[2] == (
        ("TStreamerObjectAny", "v", "", 82, 72, 9, 2, (3, 3, 0, 0, 0), "A", ()),
        ("TStreamerObjectAny", "w", "", 82, 72, 9, 1, (9, 0, 0, 0, 0), "A", ()),
    )


def test_an_array_of_objects_whose_value_is_not_there_is_no_element_at_all():
    """A member of an array of objects that holds nothing writes nothing, which is what an
    empty array of them is."""
    from xrdroot.pyroot.core.declared import _plain_member

    fields = (Field("v", "std::array<A,2>", "", ()),)
    made = Catalogue(
        {
            "C": Declaration("C", 1, True, (), fields),
            "A": Declaration("A", 1, True, (), (Field("x", "int", "", ()),)),
        }
    )
    field = made.declared("C").fields[0]
    assert _plain_member(None, field, made) == []


def test_an_array_of_objects_is_written_one_record_after_another():
    """``std::array<A,2>`` and ``A a[2]`` are the same layout - ``kOffsetL + kObject``, two
    values' worth of room, two as the length - and the values go in one record each."""

    def catalogue(*fields, bases=()):
        return Catalogue(
            {
                "C": Declaration("C", 1, True, bases, fields),
                "A": Declaration("A", 1, True, (), (Field("x", "int", "", ()),)),
            }
        )

    info = catalogue(Field("v", "std::array<A,2>", "", ()), Field("w", "A", "", (2,))).info("C")
    assert info[2] == (
        ("TStreamerObjectAny", "v", "", 82, 16, 2, 1, (2, 0, 0, 0, 0), "A", ()),
        ("TStreamerObjectAny", "w", "", 82, 16, 2, 1, (2, 0, 0, 0, 0), "A", ()),
    )


def test_an_array_of_objects_writes_one_record_per_element_and_refuses_one_it_cannot():
    """The values of an array of objects go in one record each, and one whose class nothing
    describes is refused rather than laid out by guesswork."""

    def catalogue(*fields, bases=()):
        return Catalogue(
            {
                "C": Declaration("C", 1, True, bases, fields),
                "A": Declaration("A", 1, True, (), (Field("x", "int", "", ()),)),
            }
        )

    with pytest.raises(UnsupportedFeatureError, match="C::v is a std::array<Unknown,2>"):
        catalogue(Field("v", "std::array<Unknown,2>", "", ())).info("C")
    # The writer's own path: one record per element, in place, each its member's bytes.
    made = catalogue(Field("v", "std::array<A,2>", "", ()))
    buf = WBuffer()
    write_members(buf, Instance("C", {"v": [Instance("A", {"x": 1}),
                                            Instance("A", {"x": 2})]}), made)  # fmt: skip
    data = bytes(buf.data)
    assert len(data) == 28  # two records of one member each, 14 bytes apiece
    assert data.endswith(b"\x00\x00\x00\x02") and b"\x00\x00\x00\x01" in data


#: ROOT 6.40.04's bytes for ``class V : public TObject { std::vector<double> fVectorD[4];
#: std::vector<int> fVint[2]; }`` - written by the oracle through ACLiC with 1.5 in ``[0]``,
#: 2.5 and 3.5 in ``[3]``, and 7 in the second int vector. The array of containers is one
#: record holding every element's count and values in turn, not a record apiece.
ARRAY_OF_CONTAINERS_BYTES = (
    "4000004c0001"
    "00010000000000000000"
    "4000002a000a000000013ff80000000000000000000000000000000000024004000000000000"
    "400c000000000000"
    "4000000e000a000000000000000100000007"
)


def test_an_array_of_containers_is_roots_stl_element_with_the_array_offset():
    """ROOT 6.40 describes ``vector<double> f[4]`` as one ``TStreamerSTL`` whose type carries
    the array offset, room for four containers and four as the length - the oracle's answer
    for the bigevent roottest's ``Event::fVectorD``, which prints ``type=320 stl=1 ctype=8``,
    a size of 96, a length of 4, one dimension and a maximum index of 4 - and a
    two-dimensional one as one element of six, two dimensions outermost first."""

    def catalogue(*fields):
        return Catalogue({"C": Declaration("C", 1, True, (), fields)})

    info = catalogue(Field("fVectorD", "vector<double>", "array of STL vectors of doubles", (4,)),
                     Field("v", "vector<int>", "", (2, 3)),
                     Field("one", "vector<int>", "", ())).info("C")  # fmt: skip
    assert info[2] == (
        (
            "TStreamerSTL",
            "fVectorD",
            "array of STL vectors of doubles",
            320,
            96,
            4,
            1,
            (4, 0, 0, 0, 0),
            "vector<double>",
            (1, 8),
        ),
        ("TStreamerSTL", "v", "", 320, 144, 6, 2, (2, 3, 0, 0, 0), "vector<int>", (1, 3)),
        ("TStreamerSTL", "one", "", 300, 24, 0, 0, NO_DIMS, "vector<int>", (1, 3)),
    )


def test_an_array_of_containers_writes_every_element_into_its_one_record():
    """The values of such an array go as one record's worth: the version a container carries,
    then each element's count and what it holds, in the order the array holds them - ROOT's
    own bytes for a class of an array of doubles' vectors and an array of ints'."""
    made = Catalogue({"V": Declaration("V", 1, False, ("TObject",), (
        Field("fVectorD", "vector<double>", "array of STL vectors of doubles", (4,)),
        Field("fVint", "vector<int>", "", (2,))))})  # fmt: skip
    buf = WBuffer()
    write_instance(buf, Instance("V", {"TObject": {}, "fVectorD": [[1.5], [], [], [2.5, 3.5]],
                                        "fVint": [[], [7]]}), made)  # fmt: skip
    assert bytes(buf.data).hex() == ARRAY_OF_CONTAINERS_BYTES


def test_an_array_of_containers_of_objects_is_one_record_of_columns():
    """The oracle's bytes for ``std::vector<TNamed> *f[2]`` with a ``TNamed`` in the first
    element and nothing in the second: one record round the whole array - the container's
    version with its member-wise bit, ``TNamed``'s own version the once the array needs it,
    then each element's count and its objects' members as columns. A class of ``int`` stands
    in for ``TNamed`` here, so its version is 3 and its one column a number."""
    made = Catalogue({
        "E": Declaration("E", 3, True, (), (Field("a", "int", "", ()),)),
        "C": Declaration("C", 1, True, (), (Field("v", "vector<E>", "", (2,)),))})  # fmt: skip
    buf = WBuffer()
    write_members(buf, Instance("C", {"v": [[{"a": 1}], []]}), made)
    assert bytes(buf.data).hex() == ("40000010" "400a" "0003"
                                     "00000001" "00000001" "00000000")  # fmt: skip


def test_an_array_of_containers_of_objects_takes_the_class_version_once():
    """A ``std::complex`` has no version of its own but a checksum, and an array of its
    containers writes that pair once for the array rather than once per element."""
    made = Catalogue(
        {"C": Declaration("C", 1, True, (), (Field("v", "vector<complex<double> >", "", (2,)),))}
    )
    buf = WBuffer()
    write_members(buf, Instance("C", {"v": [[{"_real": 1.5, "_imag": 2.5}], []]}), made)
    assert bytes(buf.data).hex() == (
        "40000020" "400a" "0000db2371a1" "00000001"
        "3ff8000000000000" "4004000000000000" "00000000")  # fmt: skip


#: ROOT 6.40.04's bytes for ``class P : public TObject { std::vector<int> *fVint;
#: std::string *fS; std::vector<int> *fA[2]; }``, streamed by the oracle through ACLiC with every
#: pointer null and then with ``fVint`` {1,2}, ``fS`` "hi" and ``fA[1]`` {7}. A pointer to a
#: container is written as the container itself - an empty one where the pointer is null, an
#: empty string for a ``std::string`` - and an array of pointers as the one record round all
#: of its elements, each whose count follows the one before.
POINTER_TO_CONTAINER_BYTES = {
    "null": "4000002b00010001000000000000000040000006000a0000000040000003000a"
            "004000000a000a0000000000000000",
    "set": "400000390001000100000000000000004000000e000a000000020000000100000002"
           "40000005000a0268694000000e000a000000000000000100000007",
}  # fmt: skip


def _a_class_of_pointers_to_containers():
    return Catalogue({"P": Declaration("P", 1, False, ("TObject",), (
        Field("fVint", "vector<int>*", "", ()),
        Field("fS", "string*", "", ()),
        Field("fA", "vector<int>*", "", (2,))))})  # fmt: skip


def test_a_pointer_to_a_container_is_roots_stl_pointer_element():
    """ROOT describes ``vector<T> *f`` as ``kSTLp``, 71, its container number offset by
    ``kOffsetP`` - ``stl=41`` for a vector, 365 for the ``kSTLstring`` a pointer to a string is
    - and the room a pointer takes; an array of such pointers as ``kSTLp + kOffsetL``, 91,
    with its length and maximum index. The oracle says so for the bigevent roottest's
    ``fVectorTobject``, ``fVectorTnamed``, ``fListString``, ``fMapTAxisp``, ``fSetTAxisp``
    and ``fMultiSetTAxisp``."""
    elements = _a_class_of_pointers_to_containers().info("P")[2]
    assert elements[1:] == (
        ("TStreamerSTL", "fVint", "", 71, 8, 0, 0, NO_DIMS, "vector<int>*", (41, 3)),
        ("TStreamerSTL", "fS", "", 71, 8, 0, 0, NO_DIMS, "string*", (365, 365)),
        ("TStreamerSTL", "fA", "", 91, 16, 2, 1, (2, 0, 0, 0, 0), "vector<int>*", (41, 3)),
    )


def test_a_pointer_to_a_container_is_written_as_the_container_root_writes():
    """ROOT streams a pointer to a container exactly as the container it points at, so a null
    pointer is the empty container - a count of nothing, or a string of no characters - and
    nothing marks the pointer itself."""
    made = _a_class_of_pointers_to_containers()
    cases = {
        "null": {"fVint": None, "fS": None, "fA": [None, None]},
        "set": {"fVint": [1, 2], "fS": "hi", "fA": [[], [7]]},
    }
    for case, members in cases.items():
        buf = WBuffer()
        write_instance(buf, Instance("P", {"TObject": {}, **members}), made)
        assert bytes(buf.data).hex() == POINTER_TO_CONTAINER_BYTES[case], case


def test_a_container_of_pointers_to_strings_holds_pointers_to_objects():
    """``list<string *>`` is ``kObjectp``, 63, as any container of pointers is - ROOT needs no
    class of the kit for the thing pointed at, so the bigevent roottest's ``fListStringp`` is
    laid out rather than refused."""
    made = Catalogue(
        {
            "C": Declaration(
                "C",
                1,
                True,
                (),
                (Field("fListStringp", "list<string *>", "STL list of pointers to strings", ()),),
            )
        }
    )
    assert made.info("C")[2] == (
        (
            "TStreamerSTL",
            "fListStringp",
            "STL list of pointers to strings",
            300,
            24,
            0,
            0,
            NO_DIMS,
            "list<string*>",
            (2, 63),
        ),
    )


def test_a_counted_array_of_strings_is_roots_streamer_loop_holding_the_counter():
    """``TString *f //[n]`` is ``kStreamLoop``, 501 - not ``kSTLp`` - with room for a pointer
    and the counter's version, name and class as its extra fields. The oracle says so of
    ``class Probe : public TObject { Int_t fN; TString *fS; //[fN] }``, the layout the bigevent
    roottest's ``Event::fTstringp`` is described by."""
    made = _a_class_holding_counted_strings()
    assert made.info("Probe")[2][1:] == (
        ("TStreamerBasicType", "fN", "how many strings", 6, 4, 0, 0, NO_DIMS, "int", ()),
        (
            "TStreamerLoop",
            "fS",
            "[fN] the strings",
            501,
            8,
            0,
            0,
            NO_DIMS,
            "TString*",
            (1, "fN", "Probe"),
        ),
    )


def _a_class_holding_counted_strings() -> Catalogue:
    return Catalogue({"Probe": Declaration("Probe", 1, False, ("TObject",), (
        Field("fN", "Int_t", "how many strings", ()),
        Field("fS", "TString*", "[fN] the strings", ())))})  # fmt: skip


def test_a_counted_array_of_strings_is_written_as_one_record_of_them():
    """ROOT streams a ``TString *f //[n]`` as the record it streams a container in - its count
    word and version - holding the counter's strings one after another, a ``TString`` each, and
    nothing marking the pointer itself: a count of nothing is that record alone. The bytes are
    the oracle's, for the same class holding ``a``, ``bb``, ``ccc`` and then nothing."""
    made = _a_class_holding_counted_strings()
    cases = {
        "three": (
            {"fN": 3, "fS": ["a", "bb", "ccc"]},
            "4000001f000100010000000000000000000000034000000b000a016102626203636363",
        ),
        "none": ({"fN": 0, "fS": None}, "400000160001000100000000000000000000000040000002000a"),
    }
    for case, (members, expected) in cases.items():
        buf = WBuffer()
        write_instance(buf, Instance("Probe", {"TObject": {}, **members}), made)
        assert bytes(buf.data).hex() == expected, case


def test_a_counted_array_of_strings_holding_fewer_than_the_count_is_refused():
    """The count is what ROOT reads by, so a value of fewer strings than the counter says is a
    row this writer cannot lay out rather than a shorter record."""
    made = _a_class_holding_counted_strings()
    buf = WBuffer()
    with pytest.raises(ValueError, match=r"fS holds 1 strings where fN says 3"):
        write_instance(buf, Instance("Probe", {"TObject": {}, "fN": 3, "fS": ["a"]}), made)


def test_a_counted_pointer_to_a_class_is_roots_streamer_loop_however_many_stars():
    """``TAxis *f //[n]`` and ``TAxis **f //[n]`` are both ``kStreamLoop`` - not the pointer
    to one object a member without a count is - with room for a pointer and the counter's
    version, name and class as their extra fields, the stars kept in the type name. The
    oracle says so of ``class Probe : public TObject { Int_t fN; TAxis *fP; //[fN]
    TAxis **fQ; //[fN] }``, which is how the bigevent roottest's ``Event::fPaxis`` and
    ``Event::fQaxis`` are described."""
    made = _a_class_holding_counted_objects()
    assert made.info("Probe")[2][1:] == (
        ("TStreamerBasicType", "fN", "how many", 6, 4, 0, 0, NO_DIMS, "int", ()),
        ("TStreamerLoop", "fP", "[fN] the objects", 501, 8, 0, 0, NO_DIMS, "Point*",
         (1, "fN", "Probe")),
        ("TStreamerLoop", "fQ", "[fN] pointers to the objects", 501, 8, 0, 0, NO_DIMS,
         "Point**", (1, "fN", "Probe")))  # fmt: skip


def _a_class_holding_counted_objects() -> Catalogue:
    """A class of a program's own holding both kinds of counted object pointer, which is the
    bigevent roottest's ``Event`` cut down to the two members this writer learns here."""
    return Catalogue({
        "Point": Declaration("Point", 1, False, (), (Field("fX", "Int_t", "x", ()),)),
        "Probe": Declaration("Probe", 1, False, ("TObject",), (
            Field("fN", "Int_t", "how many", ()),
            Field("fP", "Point*", "[fN] the objects", ()),
            Field("fQ", "Point**", "[fN] pointers to the objects", ()))),
    })  # fmt: skip


def test_only_a_pointer_a_count_says_how_many_of_is_a_streamer_loop():
    """The counted loop is the counted loop alone: an uncounted pointer is the one object it
    points at, an array of pointers is still the array the array rules make, and a pointer to
    a class nothing knows, or one star too many, is refused by name rather than guessed at."""

    def elements(*fields: Field) -> tuple[Element, ...]:
        return Catalogue({"C": Declaration("C", 1, False, (), fields)}).info("C")[2]

    assert elements(Field("p", "TAxis*", "-> never null", ()))[0][0] == "TStreamerObjectPointer"
    # An array of pointers keeps the pointer - type 64, kObjectP, with no array offset - and
    # the elements it holds as its length, as the oracle describes `TAxis *fVaxis[3]`.
    arrayed = elements(Field("p", "TAxis*", "[3] three of them", (3,)))[0]
    assert arrayed[:4] == ("TStreamerObjectPointer", "p", "[3] three of them", 64)
    assert arrayed[4:9] == (24, 3, 1, (3, 0, 0, 0, 0), "TAxis*")
    with pytest.raises(UnsupportedFeatureError, match=r"C::p is a Thing\*\*, which"):
        elements(Field("p", "Thing**", "[n] two stars of nothing", ()))
    with pytest.raises(UnsupportedFeatureError, match=r"C::p is a TAxis\*\*\*, which"):
        elements(Field("p", "TAxis***", "[n] three stars", ()))


#: ROOT 6.40.04's bytes for the ``Probe`` of `_a_class_holding_counted_objects` holding two
#: ``Point``s in ``fP`` - ``fX`` 11 and 22 - and in ``fQ`` one ``Point`` of ``fX`` 33 and then
#: nothing, so that both kinds of item and the null pointer are in one record.
COUNTED_OBJECTS_BYTES = (
    "4000004c" "0001" "00010000000000000000" "00000002"
    "40000016" "000a" "40000006" "0001" "0000000b" "40000006" "0001" "00000016"
    "4000001e" "000a" "40000014" "ffffffff" "506f696e7400" "40000006" "0001" "00000021"
    "00000000")  # fmt: skip


def test_a_counted_pointer_to_a_class_is_written_as_its_objects_in_one_record():
    """ROOT writes a ``kStreamLoop`` of objects as the record it writes a container in - its
    count word and version - holding one object after another: for ``Point *fP //[n]`` each
    the record of the object itself, in place, and for ``Point **fQ //[n]`` each a pointer
    that names its class, or four zero bytes where it is null. The bytes are the oracle's."""
    made = _a_class_holding_counted_objects()
    buf = WBuffer()
    members = {"fN": 2, "fP": [{"fX": 11}, {"fX": 22}],
               "fQ": [{"fX": 33}, None]}  # fmt: skip
    write_instance(buf, Instance("Probe", {"TObject": {}, **members}), made)
    assert bytes(buf.data).hex() == COUNTED_OBJECTS_BYTES


def test_a_counted_pointer_holding_fewer_objects_than_the_count_is_refused():
    """The count is what ROOT reads by, so a value of fewer objects than the counter says is
    a row this writer cannot lay out rather than a shorter record."""
    made = _a_class_holding_counted_objects()
    buf = WBuffer()
    with pytest.raises(ValueError, match=r"fP holds 1 objects where fN says 2"):
        write_instance(buf, Instance("Probe", {"TObject": {}, "fN": 2, "fP": [{"fX": 1}]}), made)


def _a_class_holding_an_array_of_pointers(comment: str) -> Catalogue:
    """``Point *f[2]`` - the array of pointers ROOT describes as the one pointer element with
    the two it holds as its length, and no array offset on its type."""
    return Catalogue({
        "Point": Declaration("Point", 1, False, (), (Field("fX", "Int_t", "x", ()),)),
        "Holder": Declaration("Holder", 1, False, ("TObject",), (
            Field("f", "Point*", comment, (2,)),)),
    })  # fmt: skip


def test_an_array_of_pointers_an_arrow_owns_is_written_one_record_after_another():
    """An array of ``Point *f[2]; //->`` is described as type 68, the pointer written in place
    as if held by value, so ROOT writes each element's record and the array's length says how
    many there are."""
    made = _a_class_holding_an_array_of_pointers("-> owned")
    _version, _sum, elements = made.info("Holder")[0:3]
    assert elements[1][:4] == ("TStreamerObjectAnyPointer", "f", "-> owned", 68)
    assert elements[1][4:9] == (16, 2, 1, (2, 0, 0, 0, 0), "Point*")
    buf = WBuffer()
    write_instance(buf, Instance("Holder", {"TObject": {}, "f": [{"fX": 11}, {"fX": 22}]}),
                   made)  # fmt: skip
    # Two ``Point`` records, the version word and the version, then ``fX``: no tag of a class
    # in front of either, since the layout already says the elements are points.
    assert bytes(buf.data).endswith(bytes.fromhex("4000000600010000000b40000006000100000016"))


def test_an_array_of_pointers_with_no_arrow_is_written_with_a_tag_each():
    """``Point *f[2]`` with no comment is type 69, the pointer ROOT writes as the tag naming
    the class it points at, or four zero bytes where it is the null one - one such pointer per
    element of the array, and a slot the object holds no pointer for written as the null."""
    made = _a_class_holding_an_array_of_pointers("")
    assert made.info("Holder")[2][1][3] == 69
    buf = WBuffer()
    write_instance(buf, Instance("Holder", {"TObject": {}, "f": [{"fX": 16}]}), made)
    assert bytes(buf.data).endswith(
        bytes.fromhex("40000014ffffffff506f696e74004000000600010000001000000000")
    )


def test_an_array_of_pointers_holding_more_pointers_than_it_has_room_for_is_refused():
    """The array in the layout is a number of pointers, so more than it says is a row this
    writer cannot lay out rather than a longer record."""
    made = _a_class_holding_an_array_of_pointers("")
    buf = WBuffer()
    with pytest.raises(ValueError, match=r"f holds 3 pointers where its array has room for 2"):
        write_instance(buf, Instance("Holder", {"TObject": {}, "f": [None, None, None]}), made)


def test_a_class_spelled_with_a_space_where_a_streamer_names_it_is_the_same_class():
    """A declaration spells a template instance as C++ writes it,
    ``template2<template1<int> >``, while a streamer names the very class
    ``template2<template1<int>>``: the catalogue answers to either spelling, so the bigevent
    roottest's ``Event::fTemplateMember`` - an empty class - is laid out, not refused."""
    spelled = "template2<template1<int> >"
    made = Catalogue({spelled: Declaration(spelled, 1, False, (), ())})
    assert made.known("template2<template1<int>>")
    assert made.info("template2<template1<int>>")[2] == ()
    assert set(made.entries()) == {spelled}


def test_a_member_of_a_template_instance_is_an_object_held_in_place_of_that_class():
    """The flip side of the spelling above, and what the writer asks of it: a class holding
    ``template2<template1<int> > fTemplateMember`` - the bigevent roottest's ``Event`` - is laid
    out as ROOT lays a class held by value out, ``kAny`` under the spelling a streamer uses, and
    the class the member is of is described in the file as well, so a reader can walk the
    member by it. The class reaches the catalogue only once something has reached the
    *translation's* class of that name; the catalogue then answers to either spelling.
    """
    spelled = "template2<template1<int> >"
    made = Catalogue({
        "Event": Declaration("Event", 1, False, (), (
            Field("fTemplateMember", spelled, "", ()),)),
        "template2<template1<int>>": Declaration("template2<template1<int>>", 1, True, (), ()),
    })  # fmt: skip
    assert made.info("Event")[2] == (
        ("TStreamerObjectAny", "fTemplateMember", "", 62, 8, 0, 0, NO_DIMS, spelled, ()),
    )
    assert set(made.entries()) == {"Event", "template2<template1<int>>"}


def test_an_instantiated_template_is_described_by_the_declaration_and_not_by_roots_table():
    """The bigevent roottest's ``Event::fTemplateMember`` is an instance of a template the
    program itself declares, so ROOT describes it out of that declaration and never out of
    its own table: its record is version 1 with no elements - both templates are empty - and
    an object of it is written as a class of no ``ClassDef`` is, version 0 and the checksum
    ``0xf1819316`` after it. An entry for the instance in :data:`~.winfo.INFOS` would take it
    away from the declaration instead - ``pyroot/core/declared._reach`` stops at a name the
    table holds - and its record would go out as version 1 with no checksum.
    """
    spelled = "template2<template1<int> >"
    assert spelled not in INFOS
    made = Catalogue({
        "Holder": Declaration("Holder", 1, False, (), (
            Field("fN", "Int_t", "", ()),
            Field("fTemplateMember", "template2< template1< int > >", "", ()),
            Field("fAfter", "Int_t", "", ()),)),
        spelled: Declaration(spelled, 1, True, (), ()),
    })  # fmt: skip
    assert made.info("Holder")[2][1] == (
        "TStreamerObjectAny",
        "fTemplateMember",
        "",
        62,
        8,
        0,
        0,
        NO_DIMS,
        spelled,
        (),
    )
    buf = WBuffer()
    write_instance(buf, Instance("Holder", {
        "fN": 5, "fTemplateMember": {}, "fAfter": 3}), made)  # fmt: skip
    # The record ROOT 6.40.04 writes for a ``Holder`` of the same three members: no tag in
    # front of the member - the layout already says a class is held there - and no bytes of
    # its own, an empty class being nothing but its version word and its checksum.
    assert bytes(buf.data) == bytes.fromhex("40000014000100000005400000060000f181931600000003")


TEMPLATE_MEMBER = r"""
template <class T> struct template1 {};
template <class T> struct template2 {};
class TemplateHolder {
public:
   int fN;
   template2< template1< int > > fTemplateMember;
   ClassDef(TemplateHolder, 1)
};
void template_member(const char *name) {
   TFile f(name, "RECREATE");
   TemplateHolder h;
   h.fN = 7;
   f.WriteObject(&h, "h");
}
"""


def test_a_template_instance_is_found_by_the_spelling_a_streamer_names_it_with():
    """The class a member of a template instance is of is reached by the spelling the
    declaration wrote, ``template2<template1<int> >``, and asked for by the one a streamer
    writes, ``template2<template1<int>>``: ``find_class`` answers to both, so the instance
    reaches the object's catalogue and the file describes it instead of refusing its member."""
    from xrdroot.pyroot.core.declared import catalogue_of

    run_source(TEMPLATE_MEMBER, "template_member.C", call=False)
    spaced = find_class("template2<template1<int> >")
    assert spaced is not None
    assert find_class("template2<template1<int>>") is spaced
    assert set(catalogue_of(find_class("TemplateHolder")).declarations) == {
        "TemplateHolder",
        "template1<int>",
        "template2<template1<int> >",
    }


def test_an_object_holding_a_template_instance_is_written_and_read_back_whole():
    """What the reach above is for, end to end: the bigevent roottest's ``Event`` held a
    ``template2<template1<int> >`` and was refused at that member before the two spellings
    were told to be one class; an empty instance has no members to lay out, so the object
    goes out and comes back as the class it was made as."""
    run_source(TEMPLATE_MEMBER, "template_member.C", ("template-member.root",))
    h = ROOT.TFile("template-member.root").Get("h")
    assert type(h).__name__ == "TemplateHolder" and h.fN == 7
    assert _streamers("template-member.root")["TemplateHolder"]["fTemplateMember"].typename == (
        "template2<template1<int> >"
    )


#: ROOT 6.40.04's ``TBufferFile::WriteObjectAny`` of a ``classWithComplex(1, 2, 3, 4)`` - a
#: ``std::complex<float> fcf`` and a ``std::complex<double> fcd`` - as the oracle writes it: the
#: record's byte count, the version a class of no ``ClassDef`` carries (0) and its checksum,
#: then each member as a record of its own, ``_real`` before ``_imag``.
COMPLEX_BYTES = (
    "400000320000ef61cc47"
    "4000000e00002e5c46083f80000040000000"
    "400000160000db2371a140080000000000004010000000000000"
)
#: The oracle's bytes for a class of every shape a complex comes in: the two of them by value,
#: ``std::complex<double> arr[3]``, a pointer that may be null and one declared ``//->`` never
#: to be, and a ``vector<complex<double> >``, which ROOT writes member-wise.
COMPLEX_SHAPES_BYTES = (
    "400000ce0000b0127892"
    "4000000e00002e5c46083f80000040000000"
    "400000160000db2371a140080000000000004010000000000000"
    "400000160000db2371a140240000000000004034000000000000"
    "400000160000db2371a140260000000000004035000000000000"
    "400000160000db2371a140280000000000004036000000000000"
    "00000000"
    "400000160000db2371a140140000000000004018000000000000"
    "4000002c400a0000db2371a100000002"
    "401c000000000000402200000000000040200000000000004024000000000000"
)


def test_a_complex_member_is_the_two_numbers_root_streams_in_place():
    """ROOT's dictionary describes ``std::complex<T>`` as the pair of ``T`` it is - ``_real``
    then ``_imag``, and no version, so its objects carry that description's checksum - and
    streams a member of one in place: twice a number's room, not the pointer a member of a
    class held by value takes."""
    decl = Declaration("classWithComplex", 1, True, (),
                       (Field("fcf", "std::complex<float>", "", ()),
                        Field("fcd", "std::complex<double>", "", ())))  # fmt: skip
    catalogue = Catalogue({"classWithComplex": decl})
    assert catalogue.info("classWithComplex")[2] == (
        ("TStreamerObjectAny", "fcf", "", 62, 8, 0, 0, (0, 0, 0, 0, 0), "complex<float>", ()),
        ("TStreamerObjectAny", "fcd", "", 62, 16, 0, 0, (0, 0, 0, 0, 0), "complex<double>", ()),
    )
    # ROOT's checksum of each complex' description, which a file carries as its class version is
    # 1 - and of the class holding them, which is what its objects name instead of a version.
    described = {name: (hex(sum_), version)
                 for name, (sum_, version, _elements) in catalogue.entries().items()}  # fmt: skip
    assert described == {"complex<float>": ("0x2e5c4608", 1),
                        "complex<double>": ("0xdb2371a1", 1),
                        "classWithComplex": ("0xef61cc47", 1)}  # fmt: skip
    buf = WBuffer()
    write_instance(buf, Instance("classWithComplex", {
        "fcf": complex_type("float")(1, 2), "fcd": complex_type("double")(3, 4),
    }), catalogue)  # fmt: skip
    assert bytes(buf.data).hex() == COMPLEX_BYTES


def test_a_complex_in_an_array_behind_a_pointer_or_in_a_vector_is_roots_layout():
    """Every other shape ROOT has of one: ``kOffsetL + kAny`` for an array - three values'
    room and three as the length - the pointer's two spellings, and the container of one, which
    is written member-wise as ROOT writes a container of objects."""
    decl = Declaration("Shapes", 1, True, (), (
        Field("fcf", "std::complex<float>", "", ()),
        Field("fcd", "std::complex<double>", "", ()),
        Field("arr", "std::complex<double>", "", (3,)),
        Field("pnull", "std::complex<float>*", "", ()),
        Field("palways", "std::complex<double>*", "-> never null", ()),
        Field("vc", "std::vector<std::complex<double> >", "", ()),
    ))  # fmt: skip
    catalogue = Catalogue({"Shapes": decl})
    sum_, _version, elements = catalogue.info("Shapes")
    assert sum_ == 0xB0127892
    assert elements[2:5] == (
        ("TStreamerObjectAny", "arr", "", 82, 48, 3, 1, (3, 0, 0, 0, 0), "complex<double>", ()),
        ("TStreamerObjectAnyPointer", "pnull", "", 69, 8, 0, 0, NO_DIMS, "complex<float>*", ()),
        (
            "TStreamerObjectAnyPointer",
            "palways",
            "-> never null",
            68,
            8,
            0,
            0,
            NO_DIMS,
            "complex<double>*",
            (),
        ),
    )
    assert elements[5][8:] == ("vector<complex<double> >", (1, 61))
    double = complex_type("double")
    buf = WBuffer()
    write_instance(buf, Instance("Shapes", {
        "fcf": complex_type("float")(1, 2), "fcd": double(3, 4),
        "arr": [double(10 + i, 20 + i) for i in range(3)],
        "pnull": None, "palways": double(5, 6), "vc": [double(7, 8), double(9, 10)],
    }), catalogue)  # fmt: skip
    assert bytes(buf.data).hex() == COMPLEX_SHAPES_BYTES


def test_a_vector_of_complex_is_described_whichever_member_comes_first():
    """A container of objects asks the catalogue for the layout of what it holds before the
    member's own rule is tried, so a ``vector<complex<T> >`` is described even when no member
    of the plain complex came first to describe it."""
    decl = Declaration("C", 1, True, (),
                       (Field("vc", "std::vector<std::complex<float> >", "", ()),))  # fmt: skip
    catalogue = Catalogue({"C": decl})
    assert catalogue.info("C")[2][0][8:] == ("vector<complex<float> >", (1, 61))
    assert catalogue.entries()["complex<float>"][:2] == (0x2E5C4608, 1)


def test_a_complex_named_on_its_own_is_written_as_root_writes_the_object():
    """``WriteObjectAny`` hands the writer a complex by its class name alone, with nothing
    holding one to describe it: the value writer describes it then, and writes the object
    ROOT does - its record, the version a class of no ``ClassDef`` carries and its checksum."""
    catalogue = Catalogue({})
    buf = WBuffer()
    write_value(buf, "complex<double>", complex_type("double")(3, 4), catalogue)
    assert bytes(buf.data).hex() == ("400000160000db2371a140080000000000004010000000000000")
    assert catalogue.entries()["complex<double>"][:2] == (0xDB2371A1, 1)


def test_a_complex_of_a_width_this_writer_has_no_number_for_is_refused():
    """A complex is two numbers of one width, so one of a type that is not a number this
    writer packs - or written without its width at all - is refused rather than guessed at."""

    def catalogue(*fields):
        return Catalogue({"C": Declaration("C", 1, True, (), fields)})

    for spelled in ("std::complex<long double>", "std::complex<float*>", "std::complex"):
        with pytest.raises(UnsupportedFeatureError, match=re.escape(f"C::c is a {spelled}, which")):
            catalogue(Field("c", spelled, "", ())).info("C")


DOXYGEN = r"""
class Documented {
public:
   Int_t fPlain; ///< A plain persistent member.
   Int_t fDoxygen; //!< A persistent member, documented in doxygen's way.
   Int_t fCachePlain; ///<! A transient member.
   Int_t fCacheDoxygen; //!<! A transient member, documented in doxygen's way.
   Int_t fBang; //! A member marked transient the plain way;

   ClassDef(Documented, 1);
};
"""


def test_a_doxygen_trailing_comment_documents_a_member_it_does_not_hide_it():
    """ROOT reads ``///<`` and ``//!<`` as doxygen's trailing marker - the comment is the text
    after it, and the member is persistent - where ``///<!`` and ``//!<!`` mark it transient
    and keep the ``!`` their comment starts with. Checked against ROOT 6.40.04, whose file
    lists ``fPlain`` and ``fDoxygen`` with those titles and no other member.
    """
    from xrdroot.pyroot.core.declared import catalogue_of, declaration_of

    run_source(DOXYGEN, "doxygen.cxx", call=False)
    cls = find_class("Documented")
    fields = {field.name: field.comment for field in declaration_of(cls).fields}
    elements = catalogue_of(cls).info("Documented")[2]
    expect(
        (fields, {"fPlain": "A plain persistent member.",
                  "fDoxygen": "A persistent member, documented in doxygen's way.",
                  "fCachePlain": "! A transient member.",
                  "fCacheDoxygen": "! A transient member, documented in doxygen's way.",
                  "fBang": "! A member marked transient the plain way;"}),
        ([element[1] for element in elements], ["fPlain", "fDoxygen"]),
        ([element[2] for element in elements],
         ["A plain persistent member.", "A persistent member, documented in doxygen's way."]),
    )  # fmt: skip


def test_a_class_a_pointer_member_points_at_is_described_with_it():
    """A ``Base *f`` member may point at a ``Derived``, and ROOT's streamer record names every
    class it wrote; so a class deriving from one already described is described too, one step
    at a time down a chain of bases."""
    from xrdroot.pycxx.runtime.namespace import DECLARED
    from xrdroot.pyroot.core.declared import declaration_of
    from xrdroot.pyroot.trees.objects import _describe_pointed_at

    run_source(
        """
        class Root1 { public: int a = 1; };
        class Middle1 : public Root1 { public: int b = 2; };
        class Leaf1 : public Middle1 { public: int c = 3; };
        """, "pointed.cxx", call=False)  # fmt: skip
    catalogue = Catalogue({"Root1": declaration_of(find_class("Root1"))})
    _describe_pointed_at(catalogue)
    assert {"Root1", "Middle1", "Leaf1"} <= set(catalogue.declarations)
    assert DECLARED  # the classes stay declared, nothing is unregistered


POINTED_AT = r"""
class BaseABC {
public:
   BaseABC(int i = -1): abc(i) {}
   virtual ~BaseABC() {}
   virtual int pv() = 0;
   int abc;
};
class Derived: public BaseABC {
public:
   ~Derived() override {}
   Derived(int i = -2): BaseABC(i + 1), derived(i) {}
   int pv() override { return abc + derived; }
   int derived;
};
class Holder {
public:
   Holder(): fABC(nullptr) {}
   ~Holder() { delete fABC; }
   void Set(int i) { delete fABC; fABC = new Derived(i); }
   BaseABC *fABC;
};
void pointed(const char *name) {
   {
      Holder h;
      TFile f(name, "RECREATE");
      TTree t("tree", "abc tree");
      t.Branch("h", &h);
      for (int e = 0; e < 3; ++e) { h.Set(e); t.Fill(); }
      t.Write();
   }
   TFile f(name);
   TTree *t = (TTree *)f.Get("tree");
   Holder *read = nullptr;
   t->SetBranchAddress("h", &read);
   for (int e = 0; e < 3; ++e) {
      t->GetEntry(e);
      Derived *d = (Derived *)read->fABC;
      printf("%d %d %d\n", e, d->abc, d->derived);
   }
}
"""


def test_a_pointer_member_reads_back_as_the_derived_class_the_stream_named(capfd):
    run_source(POINTED_AT, "pointed.C", ("pointed.root",))
    assert capfd.readouterr().out.splitlines() == ["0 1 0", "1 2 1", "2 3 2"]


PLANNED = r"""
#include <vector>
class Inner { public: int v; Inner() { v = 3; } };
class Outer {
public:
   int fN;
   double fX;
   int fArr[3];
   std::vector<int> fVec;
   Inner fInner;
   Outer() { fN = 7; fX = 1.5; fArr[0] = 1; fArr[1] = 2; fArr[2] = 3; fVec.push_back(4); }
};
"""


def test_a_class_is_described_once_however_often_an_object_of_it_is_written():
    """A description is a pure function of a class, so the record after record of one class -
    what a bulk ``TClass::Streamer`` loop writes - reads it again rather than deriving it."""
    from xrdroot.pyroot.core.declared import catalogue_for, catalogue_of, declaration_of

    run_source(PLANNED, "planned.C", call=False)
    cls = find_class("Outer")
    assert catalogue_of(cls) is catalogue_of(cls)
    assert catalogue_for("Outer") is catalogue_for("Outer")
    assert declaration_of(cls) is declaration_of(cls)


def test_a_class_declared_again_under_one_name_is_described_afresh():
    """A program that declares a class a second time with other members has another class: the
    description kept for the first is not handed out for the second."""
    from xrdroot.pyroot.core.declared import catalogue_for

    made = {"_cxx_layout_": ("Again", (), (("fA", "int", "", ()),))}
    other = {"_cxx_layout_": ("Again", (), (("fB", "double", "", ()),))}
    DECLARED["Again"] = type("Again", (), made)
    before = catalogue_for("Again")
    DECLARED["Again"] = type("Again", (), other)
    after = catalogue_for("Again")
    assert before is not after
    assert [element[1] for element in before.info("Again")[2]] == ["fA"]
    assert [element[1] for element in after.info("Again")[2]] == ["fB"]


def test_an_object_is_plain_data_by_the_plan_its_declaration_makes_once():
    """The members of an object come off it by a plan worked out once per class: a member that
    is a number is the value it is, and every other member is taken apart as before."""
    from xrdroot.pyroot.core.declared import (
        _attribute,
        _plain_member,
        _plan,
        catalogue_of,
        instance_of,
    )

    run_source(PLANNED, "planned.C", call=False)
    cls = find_class("Outer")
    catalogue = catalogue_of(cls)
    assert _plan(catalogue, "Outer") is _plan(catalogue, "Outer")
    outer = cls()
    plan = _plan(catalogue, "Outer")
    assert [(field.name, found is None) for field, _kept_in, found in plan.fields] == [
        ("fN", True),
        ("fX", True),
        ("fArr", False),
        ("fVec", False),
        ("fInner", False),
    ]
    taken = {field.name: _plain_member(getattr(outer, _attribute(field.name)), field, catalogue)
             for field, _kept_in, _found in plan.fields}  # fmt: skip
    assert dict(instance_of(outer, "Outer", catalogue).members) == taken
    assert taken["fN"] == 7 and taken["fInner"].members["v"] == 3


def test_a_class_is_read_by_one_reader_however_many_records_it_has():
    run_source(SOURCE, "declared_objects.C", call=False)
    from xrdroot.pyroot.core.declared import catalogue_for, catalogue_of
    from xrdroot.rdobjects import reader_for

    first = catalogue_for("Plain")
    assert reader_for("Plain", first) is reader_for("Plain", first)
    # A catalogue describes the classes one object reaches, so the same class may be described
    # by two of them - reached from another object, or from the class alone - and each lays out
    # a reader of its own.
    second = catalogue_of(find_class("Plain"))
    assert second is not first
    assert reader_for("Plain", first) is not reader_for("Plain", second)


def test_one_reader_reads_every_record_of_its_class_alike():
    from xrdroot.buffer import Buffer
    from xrdroot.pyroot.core.declared import catalogue_for
    from xrdroot.rdobjects import reader_for

    payload = _plain_payload()  # which declares the classes, as running the macro does
    read = reader_for("Plain", catalogue_for("Plain"))
    first, second = read(Buffer(payload)), read(Buffer(payload))
    assert sorted(first) == sorted(second)
    assert [(first["b"], first["c"], list(first["var"]))] == [
        (second["b"], second["c"], list(second["var"]))
    ] == [(True, 50, [7.0, 8.0])]  # fmt: skip


def _plain_payload():
    """``Plain`` as ROOT wrote it: a key's bytes are its record and its members."""
    run_source(SOURCE, "declared_objects.C", call=False)
    with open_root(ORACLE) as found:
        return {key.name: key.payload(found._source) for key in found.all_keys()}["plain"]


def test_a_layout_worked_out_before_a_class_was_described_is_worked_out_again():
    from xrdroot.rdobjects import DescribedSource
    from xrdroot.winfo import INFOS

    decl = Declaration("C", 1, True, (), (Field("v", "std::vector<int>", "", ()),))
    catalogue = Catalogue({"C": decl})
    source = DescribedSource(catalogue)
    # Nothing of the program's is described yet, and asking again works it out no further.
    assert len(source.streamers()) == len(source.streamers()) == len(INFOS)
    catalogue.info("C")
    laid_out = source.streamers()
    assert (len(laid_out), list(laid_out["C"])) == (len(INFOS) + 1, ["v"])


def test_a_container_standing_on_its_own_is_read_by_one_reader_of_its_items():
    from xrdroot.buffer import Buffer
    from xrdroot.rdobjects import reader_for

    catalogue = Catalogue({})
    out = WBuffer()
    write_value(out, "vector<int>", [1, 2, 3], catalogue)
    read = reader_for("vector<int>", catalogue)
    assert (read is reader_for("vector<int>", catalogue), list(read(Buffer(bytes(out.data))))) == (
        True,
        [1, 2, 3],
    )


def test_a_collection_member_comes_back_as_the_namespaces_collection():
    """A ``TObjArray*`` member is read as the plain list of what it held, and the object a
    macro's pointer holds is the namespace's ``TObjArray``, named from the same bytes."""
    from xrdroot.pyroot.core.declared import _pointed

    back = _pointed(["a", "b"], parse_type("TObjArray*"), None)
    assert (type(back).__name__, list(back)[:2]) == ("TObjArray", ["a", "b"])


def test_a_tbits_member_inside_a_clones_array_element_is_the_bits_it_holds():
    # roottest's treeformula/event fills a TBits per track out of the TClonesArray its Event
    # holds, and read nothing at all until the elements were made objects with their members
    # converted on the way in: hTrackTrigger and hFiltTrackTrigger were empty in the reference
    # while the draws beside them counted 88420 and 1471. The bits of an element are what
    # FirstSetBit and TestBitNumber walk, as they are for an event's own TBits.
    from xrdroot.buffer import Clones, Named
    from xrdroot.pyroot.core.collections import TClonesArray
    from xrdroot.pyroot.core.declared import converted

    run_source("class Bit { public: TBits fBits; };\nint nothing() { return 0; }", "bits.C", ())
    raw = np.zeros(2, np.uint8)
    raw[0] = 0b00010100  # bits 2 and 4
    held = Clones([{"fBits": Named({"fNbits": 12, "fNbytes": 2, "fAllBits": raw}, "TBits")}], "Bit")
    back = converted(held, parse_type("TClonesArray*"), None)
    assert isinstance(back, TClonesArray)
    bit = next(iter(back))
    assert type(bit).__name__ == "Bit" and bit.fBits.GetNbits() == 12
    assert [at for at in range(12) if bit.fBits.TestBitNumber(at)] == [2, 4]


WHOLE_TREE = r"""
class Part { public: double fX = 0; int fN = 0; ClassDef(Part, 1) };
class Whole {
public:
   Part fPart;
   double fY = 0;
   char fTag[8];
   TClonesArray *fParts;
   Whole() : fParts(new TClonesArray("Part", 4)) {}
   ClassDef(Whole, 1)
};
void front(const char *name) {
   TFile f(name, "RECREATE");
   TTree t("t", "whole");
   Whole one;
   t.Branch("w", &one, 32000, 0);
   for (int i = 0; i < 3; ++i) {
      one.fY = i * 1.5;
      one.fPart.fX = i;
      one.fPart.fN = i + 1;
      snprintf(one.fTag, 8, "tag%d", i);
      t.Fill();
   }
   t.Write();
   f.Close();
}
"""


def test_a_member_of_a_whole_object_is_a_name_a_scan_reads(capsys):
    # Scan("fY") of a branch of whole Wholes: ROOT's Scan reads a member of the object the
    # branch holds, which is no branch at all - the same names Draw's formulas resolve.
    run_source(WHOLE_TREE, "front.C", ("front.root",))
    back = ROOT.TFile("front.root").Get("t")
    assert back.Scan("fY", "", "goff") == 3
    assert back.Scan("fPart.fX", "", "goff") == 3
    assert back.Scan("fY:fPart.fX") == 3
    out = capsys.readouterr().out
    assert "*    Row   *        fY *  fPart.fX *" in out  # both are names ROOT's Scan reads
    assert out.count("\n*") >= 5  # a header, a rule, three rows and a closing rule


def test_show_prints_where_an_object_the_branch_holds_whole_is(capsys):
    # ROOT 6.40 running this macro prints `` w               = (Whole*)0x...`` and no member.
    run_source(WHOLE_TREE, "front.C", ("front.root",))
    back = ROOT.TFile("front.root").Get("t")
    back.Show(2)
    shown = capsys.readouterr().out.splitlines()
    assert shown[0] == "======> EVENT:2" and len(shown) == 2
    assert shown[1].startswith(" w               = (Whole*)0x")
    # The members are what the branch hands back all the same.
    with open_root("front.root") as f:
        entry = f.tree("t")["w"].array(2, 3)[0]
    assert (entry["fY"], entry["fPart"]["fX"], entry["fPart"]["fN"]) == (3.0, 2.0, 3)
    assert bytes(entry["fTag"][:4]) == b"tag2"


def test_show_prints_a_collection_of_objects_as_a_pointer_not_as_its_tree():
    # One member's line, as Show makes it: a TClonesArray is ``->`` where a number would be,
    # and a member nothing can print as a number is that too rather than a crash.
    from xrdroot.pyroot.trees.printing import _one_member

    class Leaf:
        name, text, vector, classname, typename = "w", False, False, "TLeafF", "float"

    assert _one_member(Leaf(), "fParts", [{"fX": 1.0}], 1) == " fParts          = ->"
    assert _one_member(Leaf(), "fStr", "text", 1) == " fStr            = text"
    assert _one_member(Leaf(), "fY", np.asarray([1.5]), 1) == " fY              = 1.5"
    assert _one_member(Leaf(), "fNone", None, 1) is None


#: A class deriving from a container of the standard library, as the bigevent roottest's
#: ``UShortVector`` does - the one member ROOT's own ``ClassDef`` gives it, and the base that
#: carries the values.
USHORT_BASED = r"""
class UShortVector: public vector<UShort_t> {
private:
   Int_t fNshorts;   //length of STL std::vector (duplicated info)
public:
   UShortVector() {}
   virtual ~UShortVector() {}
   ClassDef(UShortVector, 1)
};
"""


def test_a_base_that_is_a_container_is_spelled_with_what_it_holds():
    """A class deriving from ``vector<UShort_t>`` derives from a class the translator records
    as ``std::vector`` alone, with nothing to say what the vector holds; the base is what a
    file's description of the class has to lay out, so the declaration spells it whole - the
    name the class of ``cppstd`` the translation derives from gives itself."""
    from xrdroot.pyroot.core.declared import declaration_of

    run_source(USHORT_BASED, "ushort.cxx", call=False)
    cls = find_class("UShortVector")
    assert cls is not None
    assert declaration_of(cls).bases == ("vector<unsigned short>",)
    assert cls.__bases__[0].__cpp_name__ == "vector<unsigned short>"


def test_a_base_that_is_a_container_is_described_as_roots_streamer_info_describes_it():
    """ROOT 6.40.04, asked for ``UShortVector``'s streamer information, gives a version 1
    class with checksum 0x6ec7be1e and two elements - the container its base is, named
    ``vector<unsigned short>`` in 24 bytes, stltype 1 and ctype 12, then the member. Nothing
    in the file describes a ``vector``: the element is where the container's type is said, and
    it carries the name twice, as its own and as its type's, though the checksum counts it
    once. ROOT crashes on a file that leaves the second out, as this writer's once did."""
    from xrdroot.pyroot.core.declared import catalogue_of

    run_source(USHORT_BASED, "ushort.cxx", call=False)
    cls = find_class("UShortVector")
    assert cls is not None
    sum_, version, elements = catalogue_of(cls).info("UShortVector")
    expect((sum_, 0x6EC7BE1E), (version, 1), (elements, (
        ("TStreamerSTL", "vector<unsigned short>", "", 300, 24, 0, 0, NO_DIMS,
         "vector<unsigned short>", (1, 12)),
        ("TStreamerBasicType", "fNshorts",
         "length of STL std::vector (duplicated info)", 3, 4, 0, 0, NO_DIMS, "int", ()),
    )))  # fmt: skip


def test_a_container_base_is_written_in_front_of_the_members_its_class_declares():
    """The object's bytes are ROOT's: a 20-byte record of version 1, the base as a record of
    its own - version 10 - holding the count and the two shorts, then ``fNshorts``.
    ``~/.local/root-oracle``'s ROOT wrote ``40 00 00 14 00 01 40 00 00 0a 00 0a 00 00 00 02
    00 03 00 05`` for a ``UShortVector`` holding 3 and 5, the four bytes after it being an
    ``fNshorts`` its default constructor never set - the zero this translation starts every
    number at."""
    from xrdroot.pyroot.core.declared import declaration_of, instance_of

    run_source(USHORT_BASED, "ushort.cxx", call=False)
    cls = find_class("UShortVector")
    assert cls is not None
    catalogue = Catalogue({"UShortVector": declaration_of(cls)})
    held = cls()
    held.push_back(3)
    held.push_back(5)
    value = instance_of(held, "UShortVector", catalogue)
    # What the object holds is what its base holds: the member the base's element names.
    assert list(value.members["vector<unsigned short>"]) == [3, 5]
    assert ROOT_BYTES(value, catalogue) == bytes.fromhex(
        "4000001400014000000a000a000000020003000500000000"
    )


def ROOT_BYTES(value: Instance, catalogue: Catalogue) -> bytes:
    """An instance's bytes, as a file's key holds an object of it."""
    buf = WBuffer()
    write_instance(buf, value, catalogue)
    return bytes(buf.data)


DRAWN = r"""
#include "TLine.h"
class Drawn {
public:
   std::vector<TLine> lines;
   std::deque<TAttLine> parts;
   std::vector<TObject> objects;
};
void drawn() {}
"""


def test_a_drawing_class_and_an_attribute_class_are_plain_members_of_their_layouts():
    """ROOT's ``TLine`` is not a ``TObject`` in this namespace - the canvas keeps its members
    by name - and ``TAttLine``, a class ROOT derives from nothing, keeps its three in the
    group it belongs to; either is written by the members ROOT's layout names, read through
    the ``Get`` of each, where a container of them is written member by member."""
    run_source(DRAWN, "drawn.C")
    cls = find_class("Drawn")
    assert cls is not None
    made = cls()
    line = ROOT.TLine(0.25, 0.5, 1.5, 2.0)
    line.SetLineColor(4)
    made.lines.push_back(line)
    att = ROOT.TAttLine()
    att.SetLineColor(2)
    made.parts.push_back(att)
    catalogue = catalogue_for("Drawn")
    (held,) = plain_value(made.lines, "vector<TLine>", catalogue)
    assert (held["fX1"], held["fY1"], held["fX2"], held["fY2"]) == (0.25, 0.5, 1.5, 2.0)
    assert held["TAttLine"]["fLineColor"] == 4
    assert set(held) == {"TObject", "TAttLine", "TAttBBox2D", "fX1", "fY1", "fX2", "fY2"}
    (part,) = plain_value(made.parts, "deque<TAttLine>", catalogue)
    assert (part["fLineColor"], part["fLineStyle"]) == (2, 1)


def test_a_container_of_roots_core_objects_is_written_by_the_members_their_layout_names():
    """A ``TObject`` among a member's items reaches the writer as a record of the class, which
    is what the members its layout names are read off - the same shape a histogram's or a
    ``TRef``'s is, and no instance of a class of the program's at all."""
    run_source(DRAWN, "drawn.C")
    cls = find_class("Drawn")
    assert cls is not None
    made = cls()
    made.objects.push_back(ROOT.TObject())
    catalogue = catalogue_for("Drawn")
    (held,) = plain_value(made.objects, "vector<TObject>", catalogue)
    assert (type(held).__name__, held.classname) == ("Record", "TObject")
    buf = WBuffer()
    write_members(buf, Instance("Drawn", {"objects": [held]}), catalogue)
    # The two empty containers the class declares first, then - version 10 of a member-wise
    # container, ``TObject``'s version and the count - one column per member of a ``TObject``.
    assert (
        bytes(buf.data)[24:].hex()
        == "40000010" + "400a" + "0001" + "00000001" + "00000000" + "03000000"
    )


def test_an_array_of_tstrings_is_one_string_element_with_the_array_offset():
    """``TString f[2]`` is the one ``TStreamerString`` a single ``TString`` is, with the array
    offset on its type, room for the two strings and two as its length. The 6.40.04 oracle
    dumps ``class P : public TObject { TString f[2]; }`` as type 85, 48 bytes, a length of 2
    and one dimension, and checksums the class at 3007492621, which this layout does too -
    the twelve ``TString``s of the bigevent roottest's ``Event::fNames`` are described so."""
    made = _a_class_holding_an_array_of_tstrings()
    _version, _sum, elements = made.info("P")
    assert elements[1] == ("TStreamerString", "f", "", 85, 48, 2, 1, (2, 0, 0, 0, 0), "TString", ())
    assert checksum("P", elements) == 3007492621  # the oracle's for that class


def _a_class_holding_an_array_of_tstrings() -> Catalogue:
    return Catalogue(
        {"P": Declaration("P", 1, True, ("TObject",), (Field("f", "TString", "", (2,)),))}
    )


def test_an_array_of_tstrings_is_written_one_string_after_another():
    """ROOT writes the N strings of a ``TString f[N]`` in turn, in one record of
    ``TStreamerInfo``'s version, each with the length byte the one string is written with: its
    own ``TString s[2]`` is ``4000000a 000a 036f6e65 0374776f`` on file. A
    slot the object holds no string for is the empty string ROOT's own default-made
    ``TString`` is."""
    made = _a_class_holding_an_array_of_tstrings()
    for given, expected in (
        (("ab", "cd"), "40000008000a026162026364"),
        (("ab",), "40000006000a02616200"),
    ):
        buf = WBuffer()
        write_instance(buf, Instance("P", {"TObject": {}, "f": list(given)}), made)
        assert bytes(buf.data).endswith(bytes.fromhex(expected)), given


def test_an_array_of_tstrings_holding_more_strings_than_it_has_room_for_is_refused():
    """The array in the layout is a number of strings, so more than it says is a row this
    writer cannot lay out rather than a longer record."""
    made = _a_class_holding_an_array_of_tstrings()
    buf = WBuffer()
    with pytest.raises(ValueError, match=r"f holds 3 strings where its array has room for 2"):
        write_instance(buf, Instance("P", {"TObject": {}, "f": ["a", "b", "c"]}), made)


#: The classes the writers of a whole array of containers, of a counted array of ROOT's own
#: objects and of a ``TDatime`` are reached through - the shapes the bigevent roottest fills a
#: whole ``Event`` with, one member at a time.
SHAPES = """
class Inner {
public:
   Int_t n;
   Inner() : n(1) {}
   ClassDef(Inner, 1)
};

class Arrayed {
public:
   std::vector<int> *fV[2];
   std::vector<Inner> *fO[2];
   Arrayed();
   ClassDef(Arrayed, 1)
};

Arrayed::Arrayed() {
   for (int i = 0; i < 2; ++i) {
      fV[i] = new std::vector<int>();
      fO[i] = new std::vector<Inner>();
   }
   fV[0]->push_back(1);
   fV[0]->push_back(2);
   fO[0]->push_back(Inner());
}

class Counted {
public:
   Int_t fN;
   TAxis *fP;      //[fN]
   TDatime fD;
   Counted();
   ClassDef(Counted, 1)
};

Counted::Counted() : fN(2), fP(0) {
   fP = new TAxis[fN];
   for (int i = 0; i < fN; ++i) fP[i].Set(10, 0., 1.);
   fD.Set(2006, 1, 2, 15, 4, 5);
}
"""


def test_an_array_of_pointers_to_vectors_is_plain_data_one_vector_per_slot():
    """The array level stays where ROOT keeps it: ``std::vector<int> *f[2]`` is two vectors,
    each written as its own count and values inside the array's one record. Converting the
    member as the element's type would fold the two levels into one - which is how the
    bigevent roottest's six ``vector<TNamed> *`` reached the writer as six objects."""
    from xrdroot.pyroot.core.declared import catalogue_for, instance_of

    run_source(SHAPES, "shapes.C", call=False)
    made = instance_of(find_class("Arrayed")(), "Arrayed", catalogue_for("Arrayed"))
    assert made.members["fV"] == [[1, 2], []]
    assert [list(one) for one in made.members["fO"]] == [[Instance("Inner", {"n": 1})], []]


def test_a_member_of_an_axis_that_has_no_getter_is_taken_from_the_row_it_keeps():
    """``fBits2`` is ROOT's second bit status word of an axis, which no ``Get`` of ROOT's asks
    for: the axis here keeps it in the row the histogram writes, and ``fCanExtend``'s bit
    with it."""
    from xrdroot.pyroot.core.axes import CAN_EXTEND, TAxis
    from xrdroot.pyroot.core.declared import root_row

    axis = TAxis(10, 0.0, 1.0)
    assert root_row(axis, "TAxis")["fBits2"] == 0
    axis.SetCanExtend(True)
    assert root_row(axis, "TAxis")["fBits2"] == CAN_EXTEND


def test_a_counted_array_of_roots_own_objects_is_plain_data_one_object_per_slot():
    """``TAxis *fP //[fN]`` is a ``kStreamLoop`` of objects ROOT writes in place, so each slot
    is the members its layout names - which is what the writer lays out, where the axis object
    itself is one this writer does not put in a file."""
    from xrdroot.pyroot.core.declared import catalogue_for, instance_of

    run_source(SHAPES, "shapes.C", call=False)
    made = instance_of(find_class("Counted")(), "Counted", catalogue_for("Counted"))
    held = made.members["fP"]
    assert [row["fNbins"] for row in held] == [10, 10]
    assert [row["fXmax"] for row in held] == [1.0, 1.0]


def test_a_tdatime_member_is_the_moment_it_stands_for():
    """ROOT streams a ``TDatime`` as one packed word and no record - the one class of its kit
    small enough to have skipped the version header - so what the writer is handed is the
    moment reading one back gives."""
    import datetime

    from xrdroot.pyroot.core.declared import catalogue_for, instance_of

    run_source(SHAPES, "shapes.C", call=False)
    made = instance_of(find_class("Counted")(), "Counted", catalogue_for("Counted"))
    assert made.members["fD"] == datetime.datetime(2006, 1, 2, 15, 4, 5)


def test_a_tdatime_is_the_one_packed_word_root_writes_for_it():
    made = Catalogue(
        {"C": Declaration("C", 1, True, (), (Field("fD", "TDatime", "date and time", ()),))}
    )
    buf = WBuffer()
    write_members(buf, Instance("C", {"fD": datetime.datetime(2006, 1, 2, 15, 4, 5)}), made)
    assert bytes(buf.data).hex() == "2c44f105"  # what as_datetime unpacks


def test_a_tdatime_that_is_not_a_moment_is_refused():
    made = Catalogue(
        {"C": Declaration("C", 1, True, (), (Field("fD", "TDatime", "date and time", ()),))}
    )
    buf = WBuffer()
    with pytest.raises(UnsupportedFeatureError, match="a TDatime is written as the moment"):
        write_members(buf, Instance("C", {"fD": 20060102}), made)


def test_a_member_that_is_one_of_roots_classes_is_written_as_that_classs_row():
    """The bigevent roottest's ``TLorentzVector fLorentz`` holds a ``TVector3 fP``, which is a
    class of ROOT's itself: what the file holds is the members ``TVector3`` is written by, and
    the ``double fE`` beside it stays the number it is."""
    row = root_row(ROOT.TLorentzVector(1.0, 2.0, 3.0, 4.0), "TLorentzVector")
    assert row["fP"]["fX"] == 1.0
    assert row["fP"]["fY"] == 2.0
    assert row["fP"]["fZ"] == 3.0
    assert row["fP"]["TObject"] == {"fBits": 0, "fUniqueID": 0}
    assert row["fE"] == 4.0


def test_the_vector_a_four_vector_keeps_is_written_where_no_getter_hands_it_over():
    """``P()`` answers the momentum's *length*, and it is the name the member has without its
    ``f``: a method of the member's name is no way to reach the member, so the vector the
    class keeps its components in is what is written - and the length is not what the row of
    ``fP`` says."""
    four = ROOT.TLorentzVector(1.0, 2.0, 3.0, 4.0)
    assert four.P() == pytest.approx(3.7416573867739413)
    assert root_row(four, "TLorentzVector")["fP"]["fX"] == 1.0


#: A stand-in for a class of ROOT's that holds one object of another by value.
HELD_INFO = (0, 1, (("TStreamerObject", "fInner", "", 61, 0, 0, 0, NO_DIMS, "Kept", ()),))
#: The class of the object held: one number, as ROOT describes a plain member.
KEPT_INFO = (0, 1, (("TStreamerBasicType", "fX", "", 8, 8, 0, 0, NO_DIMS, "double", ()),))


class Kept:
    """An object of a stand-in class of ROOT's, held by another."""

    def __init__(self, x: float) -> None:
        self.fX = x


def test_a_held_object_whose_name_is_the_members_is_the_one_written(monkeypatch):
    """Two objects of the member's class are kept, and the member's own name - ``fInner``'s
    ``_inner``, whose case is all that tells them apart - says which is written."""
    monkeypatch.setitem(INFOS, "Held", HELD_INFO)
    monkeypatch.setitem(INFOS, "Kept", KEPT_INFO)

    class Holder:
        def __init__(self) -> None:
            self._other = Kept(1.0)
            self._inner = Kept(2.0)

        def GetInner(self) -> float:  # what a getter of the member's name answers instead
            return -1.0

    assert root_row(Holder(), "Held")["fInner"] == {"fX": 2.0}


def test_a_held_object_that_is_the_only_one_of_its_class_is_the_one_written(monkeypatch):
    monkeypatch.setitem(INFOS, "Held", HELD_INFO)
    monkeypatch.setitem(INFOS, "Kept", KEPT_INFO)

    class Holder:
        def __init__(self) -> None:
            self._kept = Kept(3.0)

        def GetInner(self) -> float:
            return -1.0

    assert root_row(Holder(), "Held")["fInner"] == {"fX": 3.0}


def test_a_holder_that_keeps_no_members_by_name_is_left_the_value_it_answered(monkeypatch):
    monkeypatch.setitem(INFOS, "Held", HELD_INFO)
    monkeypatch.setitem(INFOS, "Kept", KEPT_INFO)

    class Holder:
        __slots__ = ()

        def GetInner(self) -> float:
            return -1.0

    assert root_row(Holder(), "Held")["fInner"] == -1.0


def test_a_member_that_is_already_the_objects_own_row_is_left_as_it_is(monkeypatch):
    monkeypatch.setitem(INFOS, "Held", HELD_INFO)
    monkeypatch.setitem(INFOS, "Kept", KEPT_INFO)

    class Holder:
        def GetInner(self) -> dict[str, float]:
            return {"fX": 5.0}

    assert root_row(Holder(), "Held")["fInner"] == {"fX": 5.0}


def test_a_member_a_getter_already_answers_with_its_own_class_is_that_classs_row(monkeypatch):
    monkeypatch.setitem(INFOS, "Held", HELD_INFO)
    monkeypatch.setitem(INFOS, "Kept", KEPT_INFO)

    class Holder:
        def GetInner(self) -> Kept:
            return Kept(7.0)

    assert root_row(Holder(), "Held")["fInner"] == {"fX": 7.0}


def test_a_member_of_roots_that_is_a_string_or_a_collection_is_left_as_it_is(monkeypatch):
    """A ``TString`` has a layout of ROOT's like any class, and a collection streams its own
    entries: neither is a row of members the writer lays out."""
    elements = (
        ("TStreamerObject", "fS", "", 61, 0, 0, 0, NO_DIMS, "TString", ()),
        ("TStreamerObject", "fL", "", 61, 0, 0, 0, NO_DIMS, "TObjArray", ()),
        ("TStreamerBasicType", "fN", "", 8, 8, 0, 0, NO_DIMS, "double", ()),
    )
    monkeypatch.setitem(INFOS, "Held", (0, 1, elements))
    held = ROOT.TObjArray()

    class Holder:
        def GetS(self) -> str:
            return "text"

        def GetL(self) -> object:
            return held

        def GetN(self) -> float:
            return 0.5

    row = root_row(Holder(), "Held")
    assert (row["fS"], row["fN"]) == ("text", 0.5)
    assert row["fL"] is held


def test_a_kept_object_with_no_attribute_named_after_its_member_is_the_only_one_of_its_class():
    """``TLorentzVector`` keeps its ``TVector3`` in ``_p``, but a class may keep it under any
    name; the one value of that class is then the member, and none at all is no member."""
    from xrdroot.pyroot.core.declared import _kept_object

    class Vector:
        pass

    class Named:
        def __init__(self, held):
            self.somewhere = held

    vector = Vector()
    assert _kept_object(Named(vector), "fP", "Vector") is vector
    assert _kept_object(Named(1.0), "fP", "Vector") is None


def test_a_member_a_row_does_not_name_is_read_from_the_object_itself():
    """An object that keeps its members in a row answers from that row, and a member the row
    does not name falls back to the attribute of that name - or to nothing where it has none."""
    from xrdroot.pyroot.core.declared import _member_value

    class Drawn:
        _row: ClassVar[dict[str, int]] = {"fLineColor": 4}

    class Held:
        _row: ClassVar[dict[str, int]] = {}

        def __init__(self) -> None:
            self.fAbsent = 3.0

    assert _member_value(Drawn(), "fAbsent") is None  # neither the row nor the object has it
    assert _member_value(Held(), "fAbsent") == 3.0  # the row does not name it; the object does


def test_a_whole_tree_s_pointer_member_is_read_by_its_object_s_own_class() -> None:
    """A whole branch's record is read as plain data, and a pointer member whose object is a
    class the member's spelled type does not name - the `BaseABC *` holding a `Derived` -
    is read by the object's own class: the catalogue the branch's class reached describes
    the base alone, and the derived class's description is merged in when the member is
    read, so its own members are in the record."""
    run_source(POINTED_AT, "pointed.C", call=False)
    holder = DECLARED["Holder"]()
    holder.Set(4)
    tree = ROOT.TTree("t", "pointed")
    tree.Branch("whole", holder)
    tree.Fill()
    with ROOT.TFile.Open("pointed2.root", "RECREATE") as handle:
        tree.SetDirectory(handle)
        tree.Write()
    with ROOT.TFile.Open("pointed2.root") as opened:
        reader = ROOT.TTreeReader("t", opened)
        value = ROOT.TTreeReaderValue[DECLARED["Holder"]](reader, "whole")
        assert reader.Next()
        read = value.Get()
        assert read.fABC.abc == 5, "the base's member, read through the pointer"
        assert read.fABC.derived == 4, "the derived class's own member, merged in"


def test_a_class_only_a_transient_member_reaches_is_not_laid_out():
    """The classes a write reaches are the ones ``TStreamerInfo::Build`` lays out, and a member
    marked ``//!`` is never one of them.  Measured on the 6.40 oracle, whose run of a split
    ``LHCb::Track`` - holding a transient ``LHCb::Node`` by value and a transient container of
    them by pointer - warns of the matrix a persistent value member holds, never of the
    ``Node`` the transient members name, and whose file carries no ``LHCb::Node`` either."""
    run_source(
        "class Inner { public: int m_x = 3; };\n"
        "class TransientMember { public: Inner m_t; //! transi\n"
        "};\n"
        "class ValueMember { public: Inner m_v; };\n"
        "void holder() {}\n",
        "reached.C",
        (),
    )
    transient = catalogue_of(DECLARED["TransientMember"]).declarations
    by_value = catalogue_of(DECLARED["ValueMember"]).declarations
    assert "Inner" not in transient, "a transient member's class is not reached"
    assert "Inner" in by_value, "a persistent value member's class is reached"


def test_a_counted_array_is_unpacked_only_where_its_element_says_it_has_a_range():
    """ROOT reads a ``Double32_t *d; //[n][0,10,16]`` whose element lacks ``kHasRange`` as
    plain floats, which is how this kit's writer once left one; a fixed array it packed."""
    from xrdroot.interp import _range_text
    from xrdroot.streamers import Member

    title, shape = "[n][0,10,16]", ("double*", 0, "n", ())
    assert _range_text(Member("d", title, 49, *shape)) == title
    assert _range_text(Member("d", title, 49, *shape, False)) == ""
    assert _range_text(Member("d", "[0,10,16]", 29, "double", 3, "", (), False)) == "[0,10,16]"
