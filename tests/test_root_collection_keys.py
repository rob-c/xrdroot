"""A standard container standing on its own in a file: ROOT writes it as a key, not as a branch.

``WriteObject(&v, "vecint")`` of a ``std::vector<int>`` puts the key ``vecint`` in the file with
an **empty title**, the class ``vector<int>``, and the bytes

```
00 00 00 03 | 00 00 00 00 00 00 00 0a 00 00 00 14
count = 3   | the three items
```

- a count and then the items, with **no byte count and no version**, which an *entry* of a branch
of the same container carries (`interp._whole_container`'s shape). A ``std::set`` is written in
its sorted order, a ``std::map``'s item is a key and then its value, a ``std::string`` is a
one-byte length and then its characters, and an empty container is the four bytes of a zero.

The numbers above and in ``collection-keys-6.40.root`` were measured on ROOT 6.40.04; the test
that writes such a key checks this kit's bytes against them, and the 6.40 oracle reads the file
this kit writes back as the same containers.
"""

from __future__ import annotations

import pathlib

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.file import open_root
from xrdroot.interp import Refused, whole_object

DATA = pathlib.Path(__file__).parent / "data"
FILE = "collection-keys-6.40.root"


@pytest.fixture()
def keys():
    """ROOT's own file, open for the length of one test."""
    with open_root(str(DATA / FILE)) as root:
        yield root


def test_a_container_key_reads_as_the_container_its_class_names(keys):
    assert list(keys["vd"]) == [1.5, 2.5]
    assert list(keys["vi"]) == [7]
    assert list(keys["di"]) == [3]


def test_a_container_of_no_items_is_the_empty_container_it_was_written_as(keys):
    assert list(keys["empty"]) == []


def test_a_container_key_reads_as_its_own_class_rather_than_a_box_of_members(keys):
    from xrdroot.cppstd.containers import class_for

    held = keys["li"]

    assert isinstance(held, class_for("list<int>") or ())
    assert list(held) == [-1, -2]


def test_a_set_key_is_written_in_its_sorted_order_and_read_back_so(keys):
    assert list(keys["si"]) == [2, 4]  # inserted 4 then 2, and both ROOT and this kit sort


def test_a_map_key_holds_a_key_and_then_its_value_for_every_item(keys):
    assert [(one.first, one.second) for one in keys["ms"]] == [("k", 9)]


def test_a_vector_written_by_this_kit_is_roots_own_bytes(tmp_path):
    path = tmp_path / "vecint.root"
    held = ROOT.std.vector("int")()
    for one in (0, 10, 20):
        held.push_back(one)
    handle = ROOT.TFile(str(path), "RECREATE")
    assert handle.WriteObject(held, "vecint") == 1
    handle.Close()

    with open_root(str(path)) as root:
        key = root._keys[0]
        raw = path.read_bytes()[key.seek_key + key.keylen : key.seek_key + key.nbytes]
        assert (key.name, key.title, key.classname) == ("vecint", "", "vector<int>")
        assert raw.hex(" ") == "00 00 00 03 00 00 00 00 00 00 00 0a 00 00 00 14"
        assert list(root["vecint"]) == [0, 10, 20]


def test_a_map_written_by_this_kit_is_roots_own_bytes(tmp_path):
    path = tmp_path / "ms.root"
    held = ROOT.std.map("string", "int")()
    held["k"] = 9
    handle = ROOT.TFile(str(path), "RECREATE")
    assert handle.WriteObject(held, "ms") == 1
    handle.Close()

    with open_root(str(path)) as root:
        key = root._keys[0]
        raw = path.read_bytes()[key.seek_key + key.keylen : key.seek_key + key.nbytes]
        assert (key.name, key.classname) == ("ms", "map<string,int>")
        assert raw.hex(" ") == "00 00 00 01 01 6b 00 00 00 09"
        assert [(one.first, one.second) for one in root["ms"]] == [("k", 9)]


def test_a_container_of_a_class_is_no_key_this_reader_decodes(keys):
    """ROOT itself refuses one without a dictionary of the whole collection, so nothing of its
    layout is in a file - and the refusal says which class is missing, as every refusal does."""
    refused = whole_object("vector<Thing>", keys._source)

    assert isinstance(refused, Refused)
    assert "streamer information does not describe its layout" in refused.reason


def test_a_container_whose_items_are_no_numbers_is_refused_by_name_when_it_is_written(tmp_path):
    """ROOT writes such a collection with its own dictionary and each item's streamer, so the
    key's bytes are not a count and the items: the writer says which collection it cannot write
    rather than asking it for a title it has not got."""
    held = ROOT.std.vector("TNamed")()
    held.push_back(ROOT.TNamed("one", "a name"))
    handle = ROOT.TFile(str(tmp_path / "named.root"), "RECREATE")

    with pytest.raises(UnsupportedFeatureError, match="holds a vector<TNamed>, whose items are"):
        handle.WriteObject(held, "names")
    handle.Close()


def test_a_string_item_is_read_one_at_a_time_and_a_count_past_the_bytes_is_refused():
    """Two arms of the key's reader that no file reaches: a string item has no fixed width, so it
    is read one at a time, and a count larger than the bytes left is a refusal rather than a loop
    over a number the bytes never held."""
    from xrdroot.buffer import Buffer
    from xrdroot.cppstd.containers import string
    from xrdroot.errors import FormatError
    from xrdroot.interp import _key_container, _whole_run

    held = _key_container("vector<string>")
    assert held is not None
    assert list(held(Buffer(b"\x00\x00\x00\x02\x01a\x02bc"))) == ["a", "bc"]

    mine = Buffer(b"\x00\x00\x00\x05\x00\x00\x00\x01")
    assert mine.u32() == 5
    with pytest.raises(FormatError, match="which do not fit in the"):
        _whole_run(mine, 5, __import__("numpy").dtype("int32"), lambda buf: buf.i32())

    # A string item is no fixed width, so it takes the one-at-a-time path and asks for no bytes.
    one = Buffer(b"\x02ab")
    assert _whole_run(one, 1, string, lambda buf: buf.take(buf.u8()).decode()) == ["ab"]
