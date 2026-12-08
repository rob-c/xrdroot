"""Writing RNTuples, and reading back exactly what went in.

A written RNTuple is read back here by the reader that reads ROOT's own, so
what is asserted is that the two agree - values, types, clusters and pages -
and that the writer lays things out the way ROOT does: the column encodings
ROOT picks, a checksum after every page, the anchor described in the file's
streamer information exactly as ROOT describes it. That uproot reads these
files too was checked outside the suite, which does not depend on it.
"""

from __future__ import annotations

import io
import itertools
import pathlib
import struct

import numpy as np
import pytest

import xrdroot
from support import plain
from xrdroot import Jagged, RNTuple, WritableRNTuple, create, open_root
from xrdroot.rntuple import checksum as xxh3
from xrdroot.rntuple.columns import ENCODINGS, encode
from xrdroot.rntuple.schema import COLLECTION, LEAF, RECORD, REPETITIVE
from xrdroot.rntuple.writer import CollectionSpec, LowPrecisionSpec, RecordSpec, spec_of
from xrdroot.streamers import read_streamers
from xrdroot.winfo import WRITER

DATA = pathlib.Path(__file__).parent / "data" / "rntuple"


@pytest.fixture(autouse=True)
def verified(monkeypatch):
    """Every checksum checked on the way back in, with or without ``xxhash``."""
    monkeypatch.setattr(xxh3, "_fast", xxh3.xxh3_64)


def roundtrip(fields, batches, *, compression="zlib", name="events", **options) -> RNTuple:
    """An RNTuple written to memory from ``batches``, and read back."""
    buf = io.BytesIO()
    with create(buf, compression=compression) as f:
        ntuple = f.rntuple(name, fields, **options)
        for batch in batches:
            ntuple.extend(batch)
    buf.seek(0)
    found = open_root(buf)[name]
    assert isinstance(found, RNTuple)
    return found


NUMBERS = {
    "b": np.array([True, False, True, True, False, False, True, False, True]),
    "i8": np.arange(-4, 5, dtype=np.int8),
    "u8": np.arange(9, dtype=np.uint8),
    "i16": np.arange(-4, 5, dtype=np.int16) * 1000,
    "u16": np.arange(9, dtype=np.uint16) * 7000,
    "i32": np.arange(-4, 5, dtype=np.int32) * 10**9 // 4,
    "u32": np.arange(9, dtype=np.uint32) * 5 * 10**8,
    "i64": np.arange(-4, 5, dtype=np.int64) * 10**18,
    "u64": np.arange(9, dtype=np.uint64) * 2 * 10**18,
    "f32": np.linspace(-1, 1, 9, dtype=np.float32),
    "f64": np.linspace(-1e300, 1e300, 9),
}


@pytest.mark.parametrize("compression", ["zlib", "lz4", "lzma", None])
def test_every_number_comes_back_as_it_went_in_under_every_compression(compression):
    fields = {name: values.dtype for name, values in NUMBERS.items()}
    found = roundtrip(fields, [NUMBERS], compression=compression)
    batch = found.arrays()
    for name, values in NUMBERS.items():
        assert batch[name].dtype == values.dtype
        assert batch[name].tolist() == values.tolist()


def test_the_encodings_are_the_split_ones_when_compressed_and_the_plain_ones_when_not():
    fields = {"i": np.int32, "v": [np.float32], "s": str, "b": bool}
    batch = {"i": [1, 2], "v": [[1.0], []], "s": ["a", "b"], "b": [True, False]}
    squeezed = roundtrip(fields, [batch])._store.schema.columns
    plain_ = roundtrip(fields, [batch], compression=None)._store.schema.columns
    assert [ENCODINGS[c.type].name for c in squeezed] == [
        "SplitInt32", "SplitIndex64", "SplitReal32", "SplitIndex64", "Char", "Bit",
    ]  # fmt: skip
    assert [ENCODINGS[c.type].name for c in plain_] == [
        "Int32", "Index64", "Real32", "Index64", "Char", "Bit",
    ]  # fmt: skip
    assert [(c.bits, c.field) for c in squeezed] == [
        (32, 0), (64, 1), (32, 2), (64, 3), (8, 3), (1, 4),
    ]  # fmt: skip


def test_fields_are_declared_in_any_of_the_spellings_a_physicist_reaches_for():
    fields = {
        "a": int,
        "b": float,
        "c": bool,
        "d": "std::uint16_t",
        "e": "double",
        "f": np.int8,
        "g": "float32",
        "h": "std::vector<std::int32_t>",
        "i": "ROOT::VecOps::RVec<float>",
        "j": [int],
        "k": "std::string",
        "l": str,
        "m": [np.dtype(">u2")],
    }
    batch = {name: [1] if name not in "hijmkl" else [[1]] for name in fields}
    batch["k"] = batch["l"] = ["x"]
    batch["c"] = [True]
    found = roundtrip(fields, [batch])
    assert found.cxx_types() == {
        "a": "std::int64_t",
        "b": "double",
        "c": "bool",
        "d": "std::uint16_t",
        "e": "double",
        "f": "std::int8_t",
        "g": "float",
        "h": "std::vector<std::int32_t>",
        "i": "std::vector<float>",
        "j": "std::vector<std::int64_t>",
        "k": "std::string",
        "l": "std::string",
        "m": "std::vector<std::uint16_t>",
    }
    assert plain(found.arrays()) == {**{name: [1] for name in "abcdefg"}, "c": [True], **{
        name: [[1]] for name in "hijm"}, "k": ["x"], "l": ["x"]}  # fmt: skip


def test_strings_and_vectors_come_back_as_they_went_in_from_every_shape_they_come_in():
    rows = [[1.5, 2.5], [], [3.5]]
    jagged = Jagged(np.array([9.0, 1.5, 2.5, 3.5]), [1, 3, 3, 4])  # not starting at zero
    found = roundtrip(
        {"v": [np.float64], "w": [np.float64], "x": [np.float64], "s": str},
        [
            {"v": rows, "w": jagged, "x": [np.array(r) for r in rows], "s": ["", "é", "b"]},
            {"v": [[4.0]], "w": [[4.0]], "x": [[4.0]], "s": [b"raw"]},
        ],
    )
    batch = plain(found.arrays())
    want = [*rows, [4.0]]
    assert batch["v"] == batch["w"] == batch["x"] == want
    assert batch["s"] == ["", "é", "b", "raw"]


def test_a_vector_of_vectors_comes_back_as_it_went_in_from_every_shape_it_comes_in():
    rows = [[[1.5, 2.5], [], [3.5]], [[4.5]], []]
    found = roundtrip(
        {"v": [[np.float32]], "w": "std::vector<std::vector<double>>"},
        [
            {"v": rows, "w": [[[1.0]], [[2.0]], []]},
            {"v": [[[5.5], [6.5, 7.5]], [], []], "w": [[[3.0]], [], [[4.0], [5.0]]]},
        ],
    )
    batch = plain(found.arrays())
    assert batch["v"] == [*rows, [[5.5], [6.5, 7.5]], [], []]
    assert batch["w"] == [[[1.0]], [[2.0]], [], [[3.0]], [], [[4.0], [5.0]]]
    assert found.cxx_types() == {
        "v": "std::vector<std::vector<float>>",
        "w": "std::vector<std::vector<double>>",
    }
    assert found.typenames() == {"v": "list[list[float32]]", "w": "list[list[float64]]"}


def test_a_vector_of_vectors_is_laid_out_as_root_lays_it_out():
    found = roundtrip({"v": [[np.float32]]}, [{"v": [[[1.0, 2.0], []]]}])
    fields = found._store.schema.fields
    assert [(field.id, field.name, field.type, field.role, field.parent) for field in fields] == [
        (0, "v", "std::vector<std::vector<float>>", COLLECTION, 0),
        (1, "_0", "std::vector<float>", COLLECTION, 0),
        (2, "_0", "float", LEAF, 1),
    ]
    assert [field.children for field in fields] == [[1], [2], []]
    assert [len(field.columns[0]) for field in fields] == [1, 1, 1]


def test_a_record_field_is_laid_out_as_root_lays_a_class_out():
    """ROOT writes a class as a record: the class's name, no column of its own, and a
    field under it for every member - which is what roottest's atlas-datavector asks
    for, a field of type AtlasLikeDataVector<CustomStruct>."""
    spec = RecordSpec(
        "CustomStruct",
        [("a", np.dtype("float32")), ("v1", [np.dtype("float32")]), ("s", str)],
    )
    rows = [{"a": 1.5, "v1": [1.0, 2.0], "s": "first"}, {"a": 2.5, "v1": [], "s": "second"}]
    found = roundtrip({"evt": spec}, [{"evt": rows}])
    fields = found._store.schema.fields
    assert [(field.id, field.name, field.type, field.role, field.parent) for field in fields] == [
        (0, "evt", "CustomStruct", RECORD, 0),
        (1, "a", "float", LEAF, 0),
        (2, "v1", "std::vector<float>", COLLECTION, 0),
        (3, "_0", "float", LEAF, 2),
        (4, "s", "std::string", LEAF, 0),
    ]
    assert [field.children for field in fields] == [[1, 2, 4], [], [3], [], []]
    assert [len(field.columns) for field in fields] == [0, 1, 1, 1, 1]
    assert plain(found.arrays())["evt"] == rows


#: What ROOT 6.40.04 itself stores a float as at each low precision, read back out of
#: the file it wrote: the values it keeps are the ones a field must come back to.
LOW_PRECISION_VALUES = [0.0, 1.0, -1.0, 0.1, 0.5, 1 / 3, 0.9999999, -0.7]


def _low_precision(fields, values=LOW_PRECISION_VALUES):
    batch = {name: np.array(values, np.float64) for name in fields}
    return roundtrip(fields, [batch])


def test_a_half_precision_field_is_written_as_an_ieee_half():
    """``SetHalfPrecision()``: ROOT stores the float as a 16-bit IEEE half, which is a
    column of its own type - not a float with fewer bits of something else."""
    found = _low_precision({"h": LowPrecisionSpec.half()})
    columns = found._store.schema.columns
    assert [(ENCODINGS[c.type].name, c.bits, c.flags) for c in columns] == [("Real16", 16, 0)]
    assert found.typenames() == {"h": "float32"}
    assert list(found.arrays()["h"]) == [
        np.float32(0.0), np.float32(1.0), np.float32(-1.0), np.float32(0.0999755859375),
        np.float32(0.5), np.float32(0.333251953125), np.float32(1.0), np.float32(-0.7001953125),
    ]  # fmt: skip


def test_a_truncated_field_keeps_the_top_bits_of_its_float_and_drops_the_rest():
    """``SetTruncated(bits)``: the value's bit pattern loses everything below ``bits`` -
    dropped, not rounded - so that ROOT reads back the truncated float."""
    found = _low_precision(
        {"t20": LowPrecisionSpec.truncated(20), "t10": LowPrecisionSpec.truncated(10)}
    )
    columns = found._store.schema.columns
    assert [(ENCODINGS[c.type].name, c.bits, c.flags) for c in columns] == [
        ("Real32Trunc", 20, 0), ("Real32Trunc", 10, 0),
    ]  # fmt: skip
    read = found.arrays()
    assert list(read["t20"]) == [
        np.float32(0.0), np.float32(1.0), np.float32(-1.0), np.float32(0.099975586),
        np.float32(0.5), np.float32(0.33325195), np.float32(0.99975586), np.float32(-0.6999512),
    ]  # fmt: skip
    assert list(read["t10"]) == [
        np.float32(0.0), np.float32(1.0), np.float32(-1.0), np.float32(0.09375),
        np.float32(0.5), np.float32(0.25), np.float32(0.75), np.float32(-0.5),
    ]  # fmt: skip


def test_a_quantized_field_counts_steps_between_the_range_it_declares():
    """``SetQuantized(low, high, bits)``: a count of equal steps, which is why the column
    carries the range it was counted over - ROOT keeps it in the column's own flags."""
    found = _low_precision({"q": LowPrecisionSpec.quantized(24, -1.0, 1.0)})
    (column,) = found._store.schema.columns
    assert (ENCODINGS[column.type].name, column.bits, column.flags) == ("Real32Quant", 24, 2)
    assert (column.low, column.high) == (-1.0, 1.0)
    assert list(found.arrays()["q"]) == [
        np.float32(5.960464477539063e-08), np.float32(1.0), np.float32(-1.0),
        np.float32(0.09999997168779373), np.float32(0.4999999701976776),
        np.float32(0.3333333432674408), np.float32(0.9999998807907104),
        np.float32(-0.7000000476837158),
    ]  # fmt: skip


def test_a_low_precision_double_field_is_stored_the_same_way_and_read_back_as_a_double():
    """A ``double`` told to keep 16 bits is narrowed to a float and truncated, as ROOT
    narrows it, while the field itself stays a ``double`` in the file."""
    found = _low_precision(
        {"d": LowPrecisionSpec.truncated(16, np.float64), "h": LowPrecisionSpec.half(np.float64)}
    )
    assert found.cxx_types() == {"d": "double", "h": "double"}
    assert [ENCODINGS[c.type].name for c in found._store.schema.columns] == [
        "Real32Trunc", "Real16",
    ]  # fmt: skip
    read = found.arrays()
    assert read["d"].dtype == np.float64
    assert list(read["d"]) == [
        0.0, 1.0, -1.0, 0.099609375, 0.5, 0.33203125, 0.99609375, -0.69921875,
    ]  # fmt: skip
    assert list(read["h"]) == [
        0.0, 1.0, -1.0, 0.0999755859375, 0.5, 0.333251953125, 1.0, -0.7001953125,
    ]  # fmt: skip


def test_a_low_precision_field_keeps_its_pages_and_clusters_whole():
    """The bit-packed columns are cut into pages of the same megabyte as the rest, so a
    field of many entries still comes back entry by entry across clusters."""
    spread = np.linspace(-1, 1, 300, dtype=np.float32)
    found = roundtrip(
        {"t": LowPrecisionSpec.truncated(20), "q": LowPrecisionSpec.quantized(24, -1.0, 1.0)},
        [{"t": spread, "q": spread}],
        cluster_size=64,
    )
    assert len(found) == 300
    assert found.num_clusters > 1
    read = found.arrays()
    assert np.all(np.abs(read["t"] - np.linspace(-1, 1, 300)) < 0.001)
    assert np.all(np.abs(read["q"] - np.linspace(-1, 1, 300)) < 1e-6)


def test_a_quantized_field_takes_a_batch_of_no_entries():
    """Nothing is out of range in no values, so a field asked for none of them writes an
    RNTuple of no entries rather than refusing one."""
    found = roundtrip({"q": LowPrecisionSpec.quantized(8, -1.0, 1.0)}, [{"q": np.zeros(0)}])
    assert (len(found), list(found.arrays()["q"])) == (0, [])


def test_a_quantized_field_refuses_a_batch_that_leaves_its_range():
    """ROOT reports the entries that left the range when it commits the cluster; the
    batch is refused whole here, before any of it is kept."""
    with create(io.BytesIO()) as f:
        ntuple = f.rntuple("e", {"q": LowPrecisionSpec.quantized(24, -1.0, 1.0)})
        with pytest.raises(ValueError, match="is quantized between -1 and 1"):
            ntuple.extend({"q": np.array([0.0, 1.5], np.float32)})
        assert len(ntuple) == 0


def test_a_vector_of_low_precision_floats_keeps_each_item_in_fewer_bits():
    """``ntpl018_low_precision_floats`` walks a class's vector member down to its items'
    field and truncates it: the vector's leaf column is the lossy one, the offsets not."""
    found = roundtrip(
        {"t": [LowPrecisionSpec.truncated(16)], "q": [[LowPrecisionSpec.quantized(8, 0, 10)]]},
        [{"t": [[1.2345, 2.5], []], "q": [[[1.0], [9.0]], []]}],
    )
    columns = found._store.schema.columns
    assert [(ENCODINGS[c.type].name, c.bits) for c in columns] == [
        ("SplitIndex64", 64), ("Real32Trunc", 16),
        ("SplitIndex64", 64), ("SplitIndex64", 64), ("Real32Quant", 8),
    ]  # fmt: skip
    assert found.cxx_types() == {"t": "std::vector<float>", "q": "std::vector<std::vector<float>>"}
    assert plain(found.arrays())["t"] == [[1.234375, 2.5], []]
    with create(io.BytesIO()) as f:
        ntuple = f.rntuple("e", {"q": [LowPrecisionSpec.quantized(8, 0, 10)]})
        with pytest.raises(ValueError, match="is quantized between 0 and 10"):
            ntuple.extend({"q": [[11.0]]})


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        (LowPrecisionSpec.truncated(9), "declared truncated to 9 bits"),
        (LowPrecisionSpec.truncated(32), "declared truncated to 32 bits"),
        (LowPrecisionSpec.quantized(0, -1.0, 1.0), "declared quantized to 0 bits"),
        (LowPrecisionSpec.quantized(33, -1.0, 1.0), "declared quantized to 33 bits"),
        (LowPrecisionSpec.half(np.int32), "is no float"),
        (LowPrecisionSpec.quantized(8, -1.0, 1.0, np.int16), "is no float"),
    ],
)
def test_a_low_precision_field_that_keeps_no_float_is_refused_by_name(spec, message):
    with create(io.BytesIO()) as f:
        with pytest.raises(ValueError, match=message):
            f.rntuple("e", {"v": spec})


def test_the_bits_of_a_low_precision_column_are_checked_where_they_are_packed():
    """The writer refuses the declaration first, and the encoders check the bits too, so
    that no column can be packed at a width the reader of it would not know."""
    values = np.array([0.5], np.float32)
    trunc = next(kind for kind in ENCODINGS.values() if kind.name == "Real32Trunc")
    quant = next(kind for kind in ENCODINGS.values() if kind.name == "Real32Quant")
    with pytest.raises(ValueError, match="a Real32Trunc column keeps 8 bits, not 10 to 31"):
        encode(trunc, values, 8)
    with pytest.raises(ValueError, match="a Real32Quant column keeps 0 bits, not 1 to 32"):
        encode(quant, values, 0, -1.0, 1.0)
    # 0.5f is 0x3F000000; its top 20 bits are 0x3F000, packed end to end as three bytes.
    assert encode(trunc, values, 20) == bytes.fromhex("00f003")
    # The top of the range is the last of 24 bits of steps: 0xFFFFFF, packed as three bytes.
    assert encode(quant, np.array([1.0], np.float32), 24, -1.0, 1.0) == bytes.fromhex("ffffff")


def test_a_set_is_written_as_an_index_column_over_its_items():
    """ROOT writes a ``std::unordered_set<double>`` the way it writes a vector: an index
    column saying where each entry's items end, and one column of the items under it,
    which is what roottest's makeproject header holds a ``MySTLEvent`` of."""
    spec = CollectionSpec("std::unordered_set<double>", np.dtype("float64"))
    found = roundtrip({"spam": spec}, [{"spam": [[1.0, 3.0], []]}, {"spam": [[5.0]]}])
    fields = found._store.schema.fields
    assert [(field.id, field.name, field.type, field.role, field.parent) for field in fields] == [
        (0, "spam", "std::unordered_set<double>", COLLECTION, 0),
        (1, "_0", "double", LEAF, 0),
    ]
    assert plain(found.arrays()) == {"spam": [[1.0, 3.0], [], [5.0]]}
    assert repr(spec) == "<CollectionSpec std::unordered_set<double>>"


def test_a_map_is_written_as_an_index_column_over_the_record_of_its_pairs():
    """A map's item is the ``std::pair`` record of its key and its value - the ``_0`` and
    ``_1`` members ROOT keeps - so every entry reads back as a key with its value."""
    key = np.dtype("int32")
    value = CollectionSpec("std::vector<float>", np.dtype("float32"))
    pair = RecordSpec("std::pair<std::int32_t,std::vector<float>>", [("_0", key), ("_1", value)])
    found = roundtrip(
        {"eggs": CollectionSpec("std::unordered_map<int,std::vector<float>>", pair)},
        [{"eggs": [[(2, [1.0, 2.0])]]}],
    )
    assert found.cxx_types() == {"eggs": "std::unordered_map<int,std::vector<float>>"}
    assert plain(found.arrays()) == {"eggs": [{2: [1.0, 2.0]}]}


def test_the_pairs_of_a_map_are_given_as_pairs_or_as_a_mapping():
    """A mapping's items are its keys and values, which is what an entry of a set or a
    map holds - and an item that is neither is refused by name."""
    spec = CollectionSpec(
        "std::map<std::int32_t,std::string>",
        RecordSpec(
            "std::pair<std::int32_t,std::string>", [("_0", np.dtype("int32")), ("_1", str)]
        ),
    )
    found = roundtrip({"eggs": spec}, [{"eggs": [{2: "two", 4: "four"}]}])
    assert plain(found.arrays()) == {"eggs": [{2: "two", 4: "four"}]}
    members = roundtrip({"eggs": spec}, [{"eggs": [[{"_0": 2, "_1": "two"}]]}])
    assert plain(members.arrays()) == {"eggs": [{2: "two"}]}
    assert spec.keyed and not CollectionSpec("std::set<int>", np.dtype("int32")).keyed
    with pytest.raises(ValueError, match="is a map, so each of its items is a key"):
        roundtrip({"eggs": spec}, [{"eggs": [[42]]}])


def test_a_collection_entry_that_is_no_row_is_refused_by_name():
    spec = CollectionSpec("std::unordered_set<double>", np.dtype("float64"))
    with pytest.raises(ValueError, match="is a collection, and an entry given for it is a"):
        roundtrip({"spam": spec}, [{"spam": [1.5]}])
    with pytest.raises(ValueError, match=r"is shaped \(2, 2\)"):
        roundtrip({"spam": spec}, [{"spam": np.ones((1, 2, 2))}])


def test_a_record_with_no_members_is_written_for_a_class_that_holds_nothing():
    """A class no dictionary describes is a record with no members, which is what ROOT
    writes for a class that holds nothing: a field and no column at all."""
    found = roundtrip({"evt": RecordSpec("Empty", [])}, [{"evt": [{}, {}]}])
    assert found._store.schema.fields[0].role == RECORD
    assert found._store.schema.fields[0].columns == []
    assert plain(found.arrays())["evt"] == [{}, {}]
    assert found.num_entries == 2


def test_an_entry_of_a_record_is_a_mapping_of_its_members():
    spec = RecordSpec("CustomStruct", [("a", np.dtype("float32"))])
    with pytest.raises(ValueError, match="each of its entries is a mapping of member"):
        roundtrip({"evt": spec}, [{"evt": [1.5]}])
    with pytest.raises(ValueError, match="each of its entries is an empty mapping"):
        roundtrip({"evt": RecordSpec("Empty", [])}, [{"evt": [1.5]}])


def test_a_record_entry_missing_or_adding_a_member_is_refused_whole():
    spec = RecordSpec("CustomStruct", [("a", np.dtype("float32")), ("b", str)])
    with pytest.raises(ValueError, match="this entry of the record 'evt' has no b; its "
                                         "members are a, b"):  # fmt: skip
        roundtrip({"evt": spec}, [{"evt": [{"a": 1.5}]}])
    with pytest.raises(ValueError, match="c, which it does not have"):
        roundtrip({"evt": spec}, [{"evt": [{"a": 1.5, "b": "x", "c": 1.0}]}])


def test_the_declaration_a_record_is_written_from_says_what_it_holds():
    thin = RecordSpec("TVector3", [("fX", float)])
    spec = RecordSpec("TLorentzVector", [("fP", thin), ("fE", float)])
    assert repr(spec) == "<RecordSpec TLorentzVector of fP, fE>"
    assert repr(spec.members[0][1]) == "<RecordSpec TVector3 of fX>"


def test_a_vector_of_vectors_crossing_clusters_keeps_its_offsets_a_cluster_at_a_time():
    rows = [[[float(row), float(item)] for item in range(row % 3)] for row in range(40)]
    found = roundtrip(
        {"v": [[np.float64]]}, [{"v": rows}], cluster_size=64, page_size=32
    )
    assert found.num_clusters > 1
    assert plain(found.arrays())["v"] == rows


def test_vectors_are_written_as_deep_as_they_nest():
    rows = [[[[1.5], []], [[2.5, 3.5]]], [], [[[4.5]]]]
    found = roundtrip({"v": [[[np.float32]]]}, [{"v": rows}])
    assert found.cxx_types() == {"v": "std::vector<std::vector<std::vector<float>>>"}
    assert [field.name for field in found._store.schema.fields] == ["v", "_0", "_0", "_0"]
    assert plain(found.arrays())["v"] == rows


def test_a_bitset_field_is_written_as_its_bits_the_lowest_first():
    """ROOT writes a ``std::bitset<16>`` as a repetitive field of sixteen one-bit
    elements in a single column, which is what roottest's makeproject header asks for."""
    found = roundtrip({"foo": "std::bitset<16>"}, [{"foo": [0xFA2, 1]}])
    field = found._store.schema.fields[0]
    assert (field.role, field.flags, field.array_size) == (LEAF, REPETITIVE, 16)
    column = found._store.schema.columns[0]
    assert (ENCODINGS[column.type].name, column.bits) == ("Bit", 1)
    assert found.cxx_types() == {"foo": "std::bitset<16>"}
    expected = [[bool(0xFA2 >> bit & 1) for bit in range(16)], [True, *[False] * 15]]
    assert plain(found.arrays())["foo"] == expected


def test_a_bitset_holds_a_number_or_the_bits_themselves():
    rows = np.array([[True, False] * 8, [False] * 16])
    found = roundtrip({"foo": "std::bitset<16>"}, [{"foo": rows}, {"foo": [3]}])
    listed = roundtrip({"foo": "std::bitset<16>"}, [{"foo": rows.tolist()}])
    assert plain(found.arrays())["foo"] == [*rows.tolist(), [True, True, *[False] * 14]]
    assert plain(listed.arrays())["foo"] == rows.tolist()


@pytest.mark.parametrize(
    ("batch", "message"),
    [
        ({"foo": [0x1_0000]}, "needs more than that"),
        ({"foo": [[1, 0]]}, r"one of these is shaped \(2,\)"),
        ({"foo": np.zeros((1, 8), bool)}, r"these are shaped \(1, 8\)"),
    ],
)
def test_a_bitset_that_does_not_fit_its_width_is_refused(batch, message):
    with pytest.raises(ValueError, match=message):
        roundtrip({"foo": "std::bitset<16>"}, [batch])


def test_a_bitset_declared_with_no_width_is_refused_by_name():
    with create(io.BytesIO()) as f:
        with pytest.raises(ValueError, match="Variants and collections of strings"):
            f.rntuple("events", {"x": "std::bitset<x>"})


def test_awkward_arrays_of_rows_are_written_as_they_are_held():
    ak = pytest.importorskip("awkward")
    table = {"rows": ak.Array([[[1.0], []], [[2.0, 3.0]]])}
    buf = io.BytesIO()
    with create(buf) as f:
        f.write("events", table, rntuple=True)
    buf.seek(0)
    assert plain(open_root(buf)["events"].arrays())["rows"] == [[[1.0], []], [[2.0, 3.0]]]


def test_awkward_arrays_are_written_as_they_are_held():
    ak = pytest.importorskip("awkward")
    table = {
        "n": ak.Array([1, 2, 3]),
        "pt": ak.Array([[1.0, 2.0], [], [3.0]]),
        "s": ak.Array(["a", "bb", "ccc"]),
    }
    buf = io.BytesIO()
    with create(buf) as f:
        f.write("events", table, rntuple=True)
    buf.seek(0)
    found = open_root(buf)["events"]
    assert found.cxx_types() == {
        "n": "std::int64_t",
        "pt": "std::vector<double>",
        "s": "std::string",
    }
    assert plain(found.arrays()) == {
        "n": [1, 2, 3],
        "pt": [[1.0, 2.0], [], [3.0]],
        "s": ["a", "bb", "ccc"],
    }


def test_a_table_written_as_an_rntuple_takes_its_types_from_its_columns():
    pd = pytest.importorskip("pandas")
    frame = pd.DataFrame({"x": np.arange(4, dtype=np.int16), "s": list("abcd")})
    buf = io.BytesIO()
    with create(buf) as f:
        f.write("frame", frame, rntuple=True)
        f.write("plain", {"j": Jagged([1, 2], [0, 1, 2]), "r": [[1, 2], [3]]}, rntuple=True)
    buf.seek(0)
    with open_root(buf) as f:
        assert f.classnames() == {"frame": "ROOT::RNTuple", "plain": "ROOT::RNTuple"}
        assert f["frame"].typenames() == {"x": "int16", "s": "str"}
        assert plain(f["frame"].arrays()) == {"x": [0, 1, 2, 3], "s": ["a", "b", "c", "d"]}
        assert f["plain"].cxx_types()["r"] == "std::vector<std::int64_t>"


def test_what_is_not_a_table_is_refused_when_asked_for_as_an_rntuple():
    with create(io.BytesIO()) as f:
        with pytest.raises(ValueError, match="a str is not one"):
            f.write("x", "text", rntuple=True)


def test_entries_can_be_added_a_batch_or_a_row_at_a_time():
    buf = io.BytesIO()
    with create(buf) as f:
        ntuple = f.rntuple("events", {"n": np.int32, "v": [np.int16], "s": str})
        assert isinstance(ntuple, WritableRNTuple)
        ntuple.fill(n=1, v=[1, 2], s="one")
        ntuple.extend([{"n": 2, "v": [], "s": "two"}, {"n": 3, "v": [3], "s": "three"}])
        ntuple.extend({"n": [4], "v": [[4, 4]], "s": ["four"]})
        assert len(ntuple) == ntuple.num_entries == 4
        assert ntuple.fields == {
            "n": "std::int32_t",
            "v": "std::vector<std::int16_t>",
            "s": "std::string",
        }
        assert repr(ntuple) == "<WritableRNTuple 'events' with 3 fields and 4 entries so far>"
    buf.seek(0)
    batch = plain(open_root(buf)["events"].arrays())
    assert batch == {
        "n": [1, 2, 3, 4],
        "v": [[1, 2], [], [3], [4, 4]],
        "s": ["one", "two", "three", "four"],
    }


def test_clusters_close_at_the_size_asked_for_and_pages_at_theirs():
    n = 10_000
    values = np.arange(n, dtype=np.int32)
    flags = values % 3 == 0
    found = roundtrip(
        {"i": np.int32, "b": bool}, [{"i": values, "b": flags}], cluster_size=5000, page_size=1000
    )
    assert found.num_clusters == -(-n * 5 // 5000)
    cluster = found._store.clusters(0)[0]
    assert cluster.columns[0].counts == [250, 250, 250, 250]
    assert cluster.columns[1].counts == [1000]
    assert found["i"].array().tolist() == values.tolist()
    assert found["b"].array(4990, 5010).tolist() == flags[4990:5010].tolist()


def test_a_clusters_pages_lie_end_to_end_column_after_column_as_root_commits_them():
    """ROOT's buffered sink writes a cluster's sealed pages in one blob, so a column's pages
    - each followed by its checksum - are one byte range, and the next column's follow."""
    values = np.arange(1000, dtype=np.int32)
    found = roundtrip({"i": np.int32, "j": np.int32}, [{"i": values, "j": values}], page_size=1000)
    pages = found._store.clusters(0)[0].columns
    places = [
        (o, s) for column in pages for o, s in zip(column.offsets, column.sizes, strict=True)
    ]
    assert len(places) == 8
    assert all(after == at + size + 8 for (at, size), (after, _) in itertools.pairwise(places))
    assert found["j"].array().tolist() == values.tolist()


def test_a_cluster_is_ended_where_it_is_committed_and_nowhere_when_it_is_empty():
    """``commit_cluster`` is ROOT's ``CommitCluster``: what came before is a cluster of its
    own, however small, and committing again with nothing added makes no empty one."""
    buf = io.BytesIO()
    with create(buf) as f:
        ntuple = f.rntuple("events", {"x": np.int32})
        ntuple.commit_cluster()
        ntuple.extend({"x": [1, 2]})
        ntuple.commit_cluster()
        ntuple.commit_cluster()
        ntuple.extend({"x": [3]})
    with pytest.raises(ValueError, match="is closed"):
        ntuple.commit_cluster()
    buf.seek(0)
    found = open_root(buf)["events"]
    assert found.num_clusters == 2 and found["x"].array().tolist() == [1, 2, 3]


def test_a_batch_bigger_than_a_cluster_is_cut_where_the_cluster_fills():
    rows = [list(range(k % 5)) for k in range(1000)]
    found = roundtrip({"v": [np.int64]}, [{"v": rows}, {"v": rows}], cluster_size=2000)
    clusters = [c for g in range(len(found._store.groups)) for c in found._store.clusters(g)]
    assert sum(c.entries for c in clusters) == 2000
    assert all(c.entries < 200 for c in clusters)
    assert plain(found["v"].array()) == rows + rows


def test_a_row_larger_than_a_whole_cluster_still_goes_in_one_of_its_own():
    found = roundtrip({"v": [np.int64]}, [{"v": [list(range(100)), [1]]}], cluster_size=16)
    assert found.num_clusters == 2
    assert plain(found["v"].array()) == [list(range(100)), [1]]


def test_an_rntuple_with_no_entries_is_still_one():
    found = roundtrip({"x": float, "v": [float], "s": str}, [])
    assert len(found) == 0 and found.num_clusters == 0
    assert found["x"].array().tolist() == [] and found["s"].array() == []
    assert len(found["v"].array()) == 0


def test_data_that_does_not_compress_is_stored_as_it_is():
    noise = np.random.default_rng(3).integers(0, 2**63, 64, dtype=np.int64)
    found = roundtrip({"x": np.int64}, [{"x": noise}])
    pages = found._store.clusters(0)[0].columns[0]
    assert pages.sizes == [8 * 64]
    assert found["x"].array().tolist() == noise.tolist()


def test_the_file_describes_the_anchor_exactly_as_root_does():
    buf = io.BytesIO()
    with create(buf) as f:
        f.rntuple("events", {"x": float})
    buf.seek(0)
    with open_root(buf) as f:
        mine = read_streamers(f._source)["ROOT::RNTuple"]
    with open_root(DATA / "test_int_float_rntuple_v1-0-0-0.root") as f:
        roots = read_streamers(f._source)["ROOT::RNTuple"]
    assert [(m.name, m.stype, m.typename) for m in mine.values()] == [
        (m.name, m.stype, m.typename) for m in roots.values()
    ]


def test_the_anchor_header_and_footer_say_what_root_would():
    found = roundtrip({"x": float}, [{"x": [1.0]}], name="nt")
    assert found.version == (1, 0, 0, 0)
    assert found.writer == WRITER and found.name == "nt"
    assert found._store.anchor.max_key == 1 << 30


def test_the_header_names_the_program_that_wrote_the_file_and_not_root():
    """ROOT writes ``"ROOT v6.40.04"`` into a header; a file from here writes its own name and
    release there, which the reader gives back as the RNTuple's ``writer``."""
    assert WRITER.startswith("xrdroot ")
    buf = io.BytesIO()
    with create(buf, compression=None) as f:
        f.rntuple("nt", {"x": float}).fill(x=1.0)
    stored = buf.getvalue()
    assert WRITER.encode() in stored and b"ROOT v6" not in stored
    buf.seek(0)
    with open_root(buf) as f:
        assert f["nt"].writer == WRITER


def test_several_rntuples_and_a_tree_share_a_file():
    buf = io.BytesIO()
    with create(buf) as f:
        f.rntuple("a", {"x": np.int16}).extend({"x": [1, 2]})
        f.rntuple("b", {"y": str}, description="the second").fill(y="z")
        f["tree"] = {"t": np.arange(3.0)}
        f.rntuple("a", {"x": np.int16}).fill(x=9)
    buf.seek(0)
    with open_root(buf) as f:
        assert f["a"]["x"].array().tolist() == [9]
        assert f["a;1"]["x"].array().tolist() == [1, 2]
        assert f["b"].description == "the second"
        assert f["tree"]["t"].array().tolist() == [0.0, 1.0, 2.0]


def test_a_file_written_without_xxhash_carries_the_same_checksums(monkeypatch):
    monkeypatch.setattr(xxh3, "_fast", None)
    buf = io.BytesIO()
    with create(buf) as f:
        f.rntuple("events", {"x": np.float32}).extend({"x": np.arange(1000, dtype=np.float32)})
    monkeypatch.setattr(xxh3, "_fast", xxh3.xxh3_64)
    buf.seek(0)
    assert open_root(buf)["events"]["x"].array().sum() == sum(range(1000))


# What is refused, and how it is said.


@pytest.mark.parametrize(
    "spec",
    [
        complex,
        "std::vector<std::string>",
        [str],
        [[str]],
        [[np.float16]],
        np.float16,
        "TLorentzVector",
        3,
        object,
    ],
)
def test_a_field_this_writer_cannot_lay_out_is_refused_by_name(spec):
    with create(io.BytesIO()) as f:
        with pytest.raises(ValueError, match="Variants and collections of strings"):
            f.rntuple("events", {"x": spec})


@pytest.mark.parametrize(
    ("name", "fields", "options", "message"),
    [
        ("", {"x": float}, {}, "a string with something in it"),
        ("a.b", {"x": float}, {}, "full stops"),
        ("ok", {"x y": float}, {}, "spaces"),
        ("ok", {"x\n": float}, {}, "control characters"),
        ("ok", {}, {}, "needs at least one"),
        ("ok", [("x", float)], {}, "mapping of field name to type"),
        ("ok", {"x": float}, {"cluster_size": 0}, "cluster size is 0"),
        ("ok", {"x": float}, {"page_size": True}, "page size is True"),
    ],
)
def test_a_badly_declared_rntuple_is_refused_with_the_reason(name, fields, options, message):
    with create(io.BytesIO()) as f:
        with pytest.raises(ValueError, match=message):
            WritableRNTuple(f, name, fields, 1, **options)


@pytest.mark.parametrize(
    ("fields", "batch", "message"),
    [
        ({"x": np.int8}, {"x": [300]}, "from -128 to 127, and these run from 300 to 300"),
        ({"x": np.int32}, {"x": [1.5]}, "these are float64, which would not go into it"),
        ({"x": np.int32}, {"x": [[1, 2]]}, r"shaped \(1, 2\)"),
        ({"x": [np.int32]}, {"x": [[[1]]]}, "not a row of numbers"),
        ({"x": [[np.int32]]}, {"x": 3}, "a batch given for it is a int"),
        ({"x": [[np.int32]]}, {"x": [[[0.5]]]}, "would not go into it"),
        ({"x": [np.int32]}, {"x": [[0.5]]}, "would not go into it"),
        ({"x": str}, {"x": "abc"}, "one str for the whole batch"),
        ({"x": str}, {"x": [3]}, "an entry given for it is a int"),
        ({"x": float, "y": float}, {"x": [1.0], "y": [1.0, 2.0]}, "x: 1, y: 2"),
        ({"x": float}, {"y": [1.0]}, "has no x and y, which it does not have"),
    ],
)
def test_a_batch_that_does_not_fit_is_refused_whole(fields, batch, message):
    buf = io.BytesIO()
    with create(buf) as f:
        ntuple = f.rntuple("events", fields)
        with pytest.raises(ValueError, match=message):
            ntuple.extend(batch)
        assert len(ntuple) == 0


def test_nothing_is_added_once_the_file_is_closed():
    with create(io.BytesIO()) as f:
        ntuple = f.rntuple("events", {"x": float})
    with pytest.raises(ValueError, match="the file this RNTuple is in is closed"):
        ntuple.fill(x=1.0)


def test_the_type_of_a_column_is_read_off_its_values():
    assert spec_of("x", np.arange(3.0)) == np.float64
    assert spec_of("x", np.array(["a", "b"])) is str
    assert spec_of("x", ["a", b"b"]) is str
    assert spec_of("x", [[1, 2], [3]]) == [np.dtype(int)]
    assert spec_of("x", np.zeros((2, 3), np.int8)) == [np.int8]  # rows, all of a length
    assert spec_of("x", Jagged(np.zeros(2, np.float32), [0, 2])) == [np.float32]


def test_the_type_of_a_column_of_vectors_of_vectors_is_read_off_its_values():
    ak = pytest.importorskip("awkward")
    assert spec_of("x", [[[1.5], [], [2.5]], [[3.5]]]) == [[np.dtype(float)]]
    assert spec_of("x", np.zeros((2, 3, 4), np.int16)) == [[np.int16]]
    assert spec_of("x", ak.Array([[1.5], []])) == [np.float64]
    assert spec_of("x", ak.Array([[[1.5], []], [[2.5]]])) == [[np.float64]]
    assert spec_of("x", ak.Array(["a"])) is str
    assert spec_of("x", ak.Array([True])) == np.bool_


def test_values_that_are_no_type_an_rntuple_is_written_from_are_refused():
    for bad in ([{"a": 1}], [["a"], ["b"]], [], [[], []], [[[[]]]]):
        with pytest.raises(ValueError, match="neither numbers, nor strings, nor rows"):
            spec_of("x", bad)


def test_the_page_after_every_page_is_its_checksum():
    buf = io.BytesIO()
    with create(buf, compression=None) as f:
        f.rntuple("events", {"x": np.int32}).extend({"x": [7, 8]})
    data = buf.getvalue()
    buf.seek(0)
    found = open_root(buf)["events"]
    pages = found._store.clusters(0)[0].columns[0]
    at, size = pages.offsets[0], pages.sizes[0]
    assert pages.checked == [True]
    assert data[at : at + size] == struct.pack("<ii", 7, 8)
    assert int.from_bytes(data[at + size : at + size + 8], "little") == xxh3.xxh3_64(
        data[at : at + size]
    )


def test_an_rntuple_written_to_a_path_reads_back_from_it(tmp_path):
    path = tmp_path / "out.root"
    with xrdroot.create(str(path)) as f:
        f.write("events", {"x": np.arange(5)}, rntuple=True)
    with xrdroot.open_root(str(path)) as f:
        assert f["events"]["x"].array().tolist() == [0, 1, 2, 3, 4]


def test_an_rntuple_goes_into_the_directory_its_name_says_even_in_an_update(tmp_path):
    import xrdroot

    path = str(tmp_path / "nested.root")
    with xrdroot.create(path) as out:
        out.write("runs/a/nt", {"n": np.arange(3, dtype=np.int32)}, rntuple=True)
    with xrdroot.update(path) as out:
        out.rntuple("runs/b/more", {"x": np.float64}).extend({"x": np.ones(2)})
    with xrdroot.open_root(path) as back:
        assert back["runs/a/nt"]["n"].array().tolist() == [0, 1, 2]
        assert back["runs/b/more"]["x"].array().tolist() == [1.0, 1.0]
