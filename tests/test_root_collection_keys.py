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
from xrdroot.file import open_root
from xrdroot.interp import Refused, whole_object

DATA = pathlib.Path(__file__).parent / "data"
FILE = "collection-keys-6.40.root"
#: A container *of a class* needs a compiled collection proxy before ROOT writes one at all, so
#: its keys live in a file built with a ``rootcling`` dictionary - see ``data/complex_key.h``.
COMPLEX_FILE = "complex-key-6.40.root"


@pytest.fixture()
def keys():
    """ROOT's own file, open for the length of one test."""
    with open_root(str(DATA / FILE)) as root:
        yield root


@pytest.fixture()
def complex_keys():
    """ROOT's own file of keys whose items are a class, open for the length of one test."""
    with open_root(str(DATA / COMPLEX_FILE)) as root:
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


def test_a_complex_container_key_reads_as_the_complexes_root_wrote(complex_keys):
    """ROOT's own file: each item of the container is its class's record, with the checksum.

    ``std::complex<double>`` is version 1, checksum 3676533153, two ``TStreamerBasicType``
    members ``_real`` and ``_imag``; the container counts them and adds no head of its own.
    """
    assert [(one.real(), one.imag()) for one in complex_keys["cd"]] == [(1, 2), (3, 4)]
    assert [(one.real(), one.imag()) for one in complex_keys["cf"]] == [(1.5, 2.5)]


def test_a_complex_container_written_by_this_kit_is_roots_own_bytes(tmp_path):
    """``[u32 count]`` and then each item's ``[u32 byte count][u16 0][u32 checksum]`` + numbers."""
    path = tmp_path / "cd.root"
    cx = ROOT.std.complex("double")
    held = ROOT.std.list(cx.__cpp_name__)()
    held.push_back(cx(1.0, 2.0))
    held.push_back(cx(3.0, 4.0))
    handle = ROOT.TFile(str(path), "RECREATE")
    assert handle.WriteObject(held, "cd") == 1
    handle.Close()

    with open_root(str(path)) as root:
        key = root._keys[0]
        raw = path.read_bytes()[key.seek_key + key.keylen : key.seek_key + key.nbytes]
        # This kit spells a nested template closed, ``list<complex<double>>``; ROOT's own file
        # says ``list<complex<double> >``. Both read, and the bytes below are ROOT's either way.
        assert (key.name, key.title, key.classname) == ("cd", "", "list<complex<double>>")
        assert raw.hex(" ") == (
            "00 00 00 02"
            " 40 00 00 16 00 00 db 23 71 a1 3f f0 00 00 00 00 00 00 40 00 00 00 00 00 00 00"
            " 40 00 00 16 00 00 db 23 71 a1 40 08 00 00 00 00 00 00 40 10 00 00 00 00 00 00"
        )
        assert [(one.real(), one.imag()) for one in root["cd"]] == [(1, 2), (3, 4)]


def test_a_container_of_a_class_this_kit_has_no_object_of_reads_as_its_members(tmp_path):
    """A ``std::vector<TNamed>`` key is written as ROOT writes one and read as the rows it holds.

    Round 187 refused this key by name. The bytes are no longer missing: a single value of a
    class is what ``_ValueObject`` writes, so the container is its count and then one record per
    item. What is still missing is an *object* per item, and the reader answers the members the
    record holds instead of inventing one.
    """
    held = ROOT.std.vector("TNamed")()
    held.push_back(ROOT.TNamed("one", "a name"))
    handle = ROOT.TFile(str(tmp_path / "named.root"), "RECREATE")
    assert handle.WriteObject(held, "names") == 1
    handle.Close()

    with open_root(str(tmp_path / "named.root")) as root:
        assert root._keys[0].classname == "vector<TNamed>"
        rows = list(root["names"])
    assert [row["fName"] for row in rows] == ["one"]
    assert [row["fTitle"] for row in rows] == ["a name"]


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


def test_a_map_with_a_class_on_one_side_reads_back_as_the_class_it_holds(tmp_path):
    """A map's item is a key and then its value, and a value that is a class is the record its
    own class streams - so ``map<int,TNamed>`` is written and read back, each value the very
    ``TNamed`` a key of its own would answer. This was refused by name before the record a
    class-typed item holds could be written inside a container's key."""
    held = ROOT.std.map("int", "TNamed")()
    held[1] = ROOT.TNamed("one", "a name")
    path = tmp_path / "byclass.root"
    handle = ROOT.TFile(str(path), "RECREATE")

    assert handle.WriteObject(held, "byclass") == 1
    handle.Close()

    with ROOT.TFile(str(path), "READ") as back:
        (item,) = list(back.Get("byclass"))
        assert (item.first, item.second.GetName(), item.second.GetTitle()) == (
            1,
            "one",
            "a name",
        )


def test_a_vector_of_strings_is_a_count_and_then_each_length_and_its_characters(tmp_path):
    """A string item has no fixed width, so it is its one-byte length and then its characters -
    ROOT's ``00 00 00 02 | 02 61 62 | 01 63`` for ``{"ab", "c"}``."""
    path = tmp_path / "vs.root"
    held = ROOT.std.vector("string")()
    held.push_back("ab")
    held.push_back("c")
    handle = ROOT.TFile(str(path), "RECREATE")
    assert handle.WriteObject(held, "vs") == 1
    handle.Close()

    with open_root(str(path)) as root:
        key = root._keys[0]
        raw = path.read_bytes()[key.seek_key + key.keylen : key.seek_key + key.nbytes]
        assert raw.hex(" ") == "00 00 00 02 02 61 62 01 63"
        assert list(root["vs"]) == ["ab", "c"]


TH1F_FILE = "th1f-key-6.40.root"


@pytest.fixture()
def histogram_keys():
    """ROOT's own file of keys whose items are histograms, open for the length of one test."""
    with open_root(str(DATA / TH1F_FILE)) as root:
        yield root


def test_a_map_of_histograms_reads_each_item_as_the_histogram_it_holds(histogram_keys):
    """A container key whose items are a class ROOT streams itself - the shape
    ``roottest/root/io/cpp11Containers`` writes - is a count and then each item's key and the
    record its class streams, so the reader dresses each item by the same table a key of its
    own is dressed by: the histogram comes back as the histogram, not as its member rows."""
    held = histogram_keys["m"]
    assert len(held) == 2
    one, two = held[1], held[2]
    assert (one.name, one.title, tuple(one.values())) == (
        "h1",
        "one",
        (3.0, 0.0),
    )
    assert (two.name, two.title) == ("h2", "two")


def test_a_map_of_histograms_answers_pyroot_objects_through_get(histogram_keys):
    """``TFile::Get`` of a container of histograms answers the pyroot objects a program reads -
    the same ``TH1F`` its own key would answer, with its name, its bins and its contents -
    which is what ``IsSame`` in the roottest that writes one compares against."""
    from xrdroot.pyroot.core.files import TFile

    with TFile(str(DATA / TH1F_FILE), "READ") as back:
        found = back.Get("m")
        item = next(iter(found))
        assert type(item.second).__name__ == "TH1F"
        assert (item.second.GetName(), item.second.GetNbinsX(), item.second.GetBinContent(1)) == (
            "h1",
            2,
            3.0,
        )


def test_a_map_of_vectors_of_histograms_reads_each_nested_container(histogram_keys):
    """A map whose value is a container of its own - ``map<int,vector<TH1F>>``, the shape the
    roottest writes beside the plain map - reads each value as the container key it is: a
    count and then each histogram's record. This was the reader's one refusal before an item
    a container holds could be read as a container."""
    held = histogram_keys["mv"]
    ((key, values),) = list(held)
    assert key == 7
    assert [one.name for one in values] == ["h1", "h2"]


@pytest.fixture()
def _detached_histograms():
    """The container owns its histograms. Later projections need their original directory policy."""
    previous = ROOT.TH1.AddDirectoryStatus()
    ROOT.TH1.AddDirectory(False)
    try:
        yield
    finally:
        ROOT.TH1.AddDirectory(previous)


@pytest.mark.usefixtures("_detached_histograms")
def test_each_container_of_histograms_round_trips_through_pyroot(tmp_path):
    """Every container shape the roottest writes - a map, a set, a map of vectors, a vector of
    maps - is written as a key and read back as the same objects, each a pyroot ``TH1F`` with
    its own name and the contents it was filled with."""
    path = tmp_path / "round.root"
    handle = ROOT.TFile(str(path), "RECREATE")
    histo_map = ROOT.std.map("int", "TH1F")()
    histo_map[1] = ROOT.TH1F("h1", "one", 2, 0.0, 1.0)
    histo_map[1].Fill(0.25, 3.0)
    handle.WriteObject(histo_map, "m")
    histo_set = ROOT.std.set("TH1F")()
    histo_set.insert(ROOT.TH1F("h3", "three", 2, 0.0, 1.0))
    handle.WriteObject(histo_set, "s")
    vector_map = ROOT.std.map("int", "vector<TH1F>")()
    run = ROOT.std.vector("TH1F")()
    run.push_back(ROOT.TH1F("h4", "four", 2, 0.0, 1.0))
    vector_map[2] = run
    handle.WriteObject(vector_map, "mv")
    map_vector = ROOT.std.vector("map<int,TH1F>")()
    map_vector.push_back(histo_map)
    handle.WriteObject(map_vector, "vm")
    handle.Close()

    with ROOT.TFile(str(path), "READ") as back:
        (item,) = list(back.Get("m"))
        assert (item.second.GetName(), item.second.GetBinContent(1)) == ("h1", 3.0)
        assert [one.GetName() for one in back.Get("s")] == ["h3"]
        ((key, values),) = [(k, list(v)) for k, v in back.Get("mv")]
        assert (key, [one.GetName() for one in values]) == (2, ["h4"])
        ((inner,),) = [list(one) for one in back.Get("vm")]
        assert (inner.first, inner.second.GetName()) == (1, "h1")


def test_the_record_a_map_item_holds_is_this_kit_s_own_key_payload(
    histogram_keys, tmp_path
):
    """The value half of an item is the bytes the item's own key would hold, to the byte.
    The oracle's first ``map<int,TH1F>`` item, after its four-byte key, is the 577 bytes
    this kit writes for the same histogram as a key of its own - ``th1f-key-6.40.root`` is
    ROOT 6.40's own file, and the record a ``TObject`` streams into it is the one this
    kit streams, bit word and class versions and all."""
    mine_path = tmp_path / "ours.root"
    # ROOT's own default style, whatever a test that ran before this one left gStyle as: a
    # histogram takes its axes' label and title sizes, and the y axis's title offset, from
    # the style as it is made, and the bytes below are the ones ROOT writes for those
    # defaults. ``Reset`` is not enough, because it restores whichever style is current -
    # a style a test named itself has that name's numbers - so a fresh ``Modern``, which is
    # what a new ROOT session draws with, is made current for this write instead.
    ROOT.TStyle("Modern").cd()
    h1 = ROOT.TH1F("h1", "one", 2, 0.0, 1.0)
    h1.Fill(0.25, 3.0)
    handle = ROOT.TFile(str(mine_path), "RECREATE")
    h1.Write()
    handle.Close()

    ours = open_root(str(mine_path))
    written = next(one for one in ours._keys if one.name == "h1").payload(ours._source)
    with open_root(str(DATA / TH1F_FILE)) as root:
        key = next(one for one in root._keys if one.name == "m")
        item = key.payload(root._source)
    theirs = item[8:585]  # the count and the int key, then the record both write
    assert len(written) == len(theirs) == 577
    assert written == theirs


def test_a_container_of_numbers_or_complexes_answers_get_unchanged():
    """``TFile::Get`` of a container whose items are numbers, strings or complexes answers
    the very container the reader made - no item of theirs needs an object - so the walk
    that dresses a container of histograms' items into theirs leaves these alone."""
    from xrdroot.pyroot.core.files import TFile

    with TFile(str(DATA / FILE), "READ") as back:
        assert list(back.Get("vi")) == [7]
    with TFile(str(DATA / COMPLEX_FILE), "READ") as back:
        assert [(one.real(), one.imag()) for one in back.Get("cd")] == [(1, 2), (3, 4)]
