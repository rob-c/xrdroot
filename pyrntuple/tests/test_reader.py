"""``pyrntuple`` on its own: an RNTuple read from a local file, and handed to frameworks.

The reader itself imports nothing of xrdroot - the package is standalone -
and the fixture is the file ROOT's own ``ntpl001`` tutorial writes. A few
tests reach for xrdroot too, to prove the host registration and to write a
two-ntuple file with the writer, which is the wider library's to keep.
"""

from __future__ import annotations

import pathlib
import sys
import zlib
from typing import Any

import numpy as np
import pytest

import pyrntuple
from pyrntuple import compress, convert, errors
from pyrntuple.buffer import Buffer
from pyrntuple.jagged import Jagged


def torch_is_installed() -> bool:
    """Whether this environment can hand columns to PyTorch, as the tmva extra installs it."""
    try:
        import torch  # noqa: F401
    except ImportError:
        return False
    return True

DATA = pathlib.Path(__file__).parent / "data" / "rntuple"
STAFF = DATA / "ntpl001_staff_rntuple_v1-0-0-0.root"


# -- the file, opened, and the ntuple in it --------------------------------------


def test_a_root_file_opens_and_its_only_ntuple_is_read() -> None:
    ntuple = pyrntuple.open(STAFF)
    assert len(ntuple) == 3354
    assert "Age" in ntuple
    assert "Children" in ntuple.keys()
    assert repr(ntuple).startswith("<RNTuple 'Staff'")
    assert "RNTuple" in ntuple._repr_html_()


def test_a_name_picks_the_ntuple_and_a_stranger_is_said_to_be_missing() -> None:
    assert len(pyrntuple.open(STAFF, "Staff")) == 3354
    with pytest.raises(errors.FormatError, match="holds no RNTuple named Nope"):
        pyrntuple.open(STAFF, "Nope")


def test_a_file_object_opens_without_being_taken_over() -> None:
    with open(STAFF, "rb") as handle:
        ntuple = pyrntuple.open(handle)
        assert len(ntuple) == 3354
        assert not handle.closed  # whoever opened it still owns it
        ntuple._store.source.close()  # and a close on a borrowed file closes nothing
        assert not handle.closed


def test_anything_else_is_refused_in_full_sentences() -> None:
    with pytest.raises(errors.UnsupportedFeatureError, match="local files only"):
        pyrntuple.open("root://host//store/file.root")
    with pytest.raises(errors.FormatError, match="does not start with b'root'"):
        pyrntuple.open(b"not a ROOT file at all" * 5)
    with pytest.raises(errors.FormatError, match="truncated"):
        pyrntuple.open(pathlib.Path(STAFF).read_bytes()[:100])


def test_the_buffer_names_where_a_record_ends() -> None:
    with pytest.raises(ValueError, match="ends at byte 2, where 4 bytes were wanted"):
        Buffer(b"\x00\x01").i32()


# -- the fields, read as columns -----------------------------------------------


MUONS = DATA / "Run2012BC_DoubleMuParked_Muons_1000evts_rntuple_v1-0-0-0.root"


def test_plain_and_jagged_fields_read_over_a_range() -> None:
    ntuple = pyrntuple.open(STAFF)
    age = ntuple["Age"].array(0, 10)
    assert len(age) == 10 and isinstance(age, np.ndarray)
    assert not ntuple["Children"].is_jagged
    muons = pyrntuple.open(MUONS)
    pt = muons["Muon_pt"]
    assert pt.is_jagged and len(pt.array()) == len(muons)
    assert ntuple["Age"].typename and ntuple["Age"].cxx_type


def test_arrays_hands_the_columns_to_each_library_asked_for() -> None:
    ntuple = pyrntuple.open(STAFF)
    frame = ntuple.arrays(["Age", "Children"])
    assert isinstance(frame["Age"], np.ndarray)
    as_pandas = ntuple.arrays(["Age", "Children"], library="pd")
    assert as_pandas.shape == (3354, 2)
    as_awkward = ntuple.arrays(["Children"], library="ak")
    assert len(as_awkward["Children"]) == 3354
    if torch_is_installed():
        as_torch = ntuple.arrays(["Age"], library="torch")
        assert tuple(as_torch["Age"].shape) == (3354,)


def test_a_library_that_is_not_installed_is_refused_by_name(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ntuple = pyrntuple.open(STAFF)
    monkeypatch.setitem(sys.modules, "pandas", None)
    with pytest.raises(errors.UnsupportedFeatureError, match="pip install pandas"):
        ntuple.arrays(["Age"], library="pd")
    with pytest.raises(ValueError, match="library='sp' is not one of"):
        convert({"Age": age_column()}, "sp")


def age_column() -> np.ndarray:
    return np.arange(10, dtype=np.float32)


# -- the buffer, the keys, and every width they come in --------------------


def test_the_buffer_reads_every_width_root_writes() -> None:
    assert Buffer(b"\x00\x00\x00\x00\x00\x00\x00\x07").i64() == 7
    assert Buffer(b"\x07\xd0").u16() == 2000
    assert Buffer(b"\xff\x00\x00\x00\x05hello").string() == "hello"
    skipped = Buffer(b"\x07\xd0\x00\x00\x00\x05")
    skipped.skip(2)
    assert skipped.i32() == 5


def test_a_key_reprs_itself_for_a_listing() -> None:
    _, keys = pyrntuple.locate(STAFF)
    assert repr(keys[0]).startswith("<Key ")


def test_a_top_directory_with_no_keys_is_said_so_rather_than_read_anyway() -> None:
    """A header and a directory record whose key list points nowhere."""
    crafted = bytearray(b"root" + (100).to_bytes(4, "big"))
    crafted += bytes(92)  # the rest of the fixed part of the header
    crafted += b"\x00\x01"  # a small directory version
    crafted += bytes(8)  # written and modified
    crafted += (0).to_bytes(4, "big")  # nbytes of keys: none
    crafted += (0).to_bytes(4, "big")  # nbytes of the name: none
    crafted += bytes(12)  # the directory and its parent
    crafted += (0).to_bytes(4, "big")  # seek of keys: nowhere
    with pytest.raises(errors.FormatError, match="no key list to read"):
        pyrntuple.open(bytes(crafted))


def test_a_file_with_two_rntuples_wants_one_named(tmp_path: Any) -> None:
    import xrdroot

    written = tmp_path / "two.root"
    with xrdroot.create(str(written)) as f:
        f.rntuple("one", {"Age": np.float64}).extend({"Age": np.array([20.0], dtype=np.float64)})
        f.rntuple("two", {"Age": np.float64}).extend({"Age": np.array([40.0], dtype=np.float64)})
    with pytest.raises(errors.FormatError, match="2 RNTuples \\(one, two\\): name the one"):
        pyrntuple.open(written)
    assert len(pyrntuple.open(written, "two")) == 1


# -- the jagged rows and the libraries they go to ---------------------------


def test_jagged_rows_slice_and_pad_out() -> None:
    rows = Jagged(np.arange(7.0), [0, 3, 3, 7])
    assert repr(rows).startswith("<Jagged 3 rows")
    assert list(rows[0]) == [0.0, 1.0, 2.0] and list(rows[-1]) == [3.0, 4.0, 5.0, 6.0]
    assert len(rows[1:3]) == 2 and list(rows[0:3:2][0]) == [0.0, 1.0, 2.0]
    padded, width = rows.padded()
    assert padded.size == 12 and width == 4 and padded[3] == 0.0
    assert rows.padded(2)[0].size == 6
    assert rows.take([0, 2]).offsets.tolist() == [0, 3, 7]
    assert len(rows.to_awkward()) == 3 and len(rows.to_arrow()) == 3


def test_jagged_rows_compare_equal_and_unequal() -> None:
    rows = Jagged(np.arange(7.0), [0, 3, 3, 7])
    assert rows == Jagged(np.arange(7.0), [0, 3, 3, 7])
    assert not (rows == Jagged(np.arange(7.0), [0, 2, 3, 7]))
    assert rows != 3


def test_take_reaches_into_whatever_shape_a_column_comes_in() -> None:
    import pandas

    from pyrntuple.jagged import take

    assert take(np.arange(5), [1, 3]).tolist() == [1, 3]
    assert take(Jagged(np.arange(4.0), [0, 2, 4]), [1]).offsets.tolist() == [0, 2]
    assert take(pandas.Series([10, 20, 30]), [2]) .tolist() == [30]
    assert take(["a", "b", "c"], [0, 2]) == ["a", "c"]


def test_every_library_takes_jagged_columns() -> None:
    rows = Jagged(np.arange(4.0), [0, 2, 4])
    as_pandas = convert({"j": rows}, "pd")
    assert len(as_pandas["j"][0]) == 2
    as_arrow = convert({"j": rows}, "pa")
    assert len(as_arrow["j"]) == 2
    as_polars = convert({"j": rows}, "pl")
    assert len(as_polars["j"]) == 2
    if torch_is_installed():
        as_torch = convert({"j": rows}, "torch")
        assert tuple(as_torch["j"][0].shape) == (2,)


def test_each_column_s_own_shape_and_strings_survive_the_libraries() -> None:
    two_dimensional = convert({"m": np.zeros((2, 3))}, "pa")
    assert two_dimensional["m"].type.value_type.bit_width == 64
    assert len(convert({"m": np.zeros((2, 3))}, "pd")["m"]) == 2
    strings = convert({"n": ["ch", "fr"]}, "ak")
    assert strings["n"].tolist() == ["ch", "fr"]
    assert len(convert({"n": ["ch", "fr"]}, "pa")["n"]) == 2
    if torch_is_installed():
        assert convert({"n": ["ch", "fr"]}, "torch")["n"] == ["ch", "fr"]


def test_zstd_is_refused_by_name_when_the_package_is_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import importlib

    monkeypatch.setitem(sys.modules, "zstandard", None)
    reloaded = importlib.reload(compress)
    try:
        with pytest.raises(errors.UnsupportedFeatureError, match="pip install zstandard"):
            reloaded._zstd(b"", 4)
    finally:
        del sys.modules["zstandard"]
        importlib.reload(compress)  # put the installed decoder back


def test_an_lz4_run_is_decoded_by_copies_from_the_literals_it_started() -> None:
    # One literal, then a match that reaches past what it has written: a run.
    assert compress._lz4(b"\x11a\x01\x00", 6) == b"aaaaaa"


# -- the error classes, and the host's registration -----------------------------


def test_a_host_registers_its_own_error_classes_and_both_catches_work() -> None:
    """The pristine names are the bases: a host's classes derive them, so both catch."""
    from xrdroot import FormatError, UnsupportedFeatureError

    errors.use(FormatError, UnsupportedFeatureError)
    assert errors.FormatError is FormatError
    assert issubclass(errors.FormatError, pyrntuple.FormatError)
    assert issubclass(errors.FormatError, ValueError)
    assert issubclass(errors.UnsupportedFeatureError, pyrntuple.UnsupportedFeatureError)
    assert issubclass(errors.UnsupportedFeatureError, NotImplementedError)


# -- the compressed blocks, undone ---------------------------------------------


def framed(tag: bytes, body: bytes, size: int) -> bytes:
    """One ROOT compression frame, made the way the writer makes them."""
    return tag + b"\x08" + len(body).to_bytes(3, "little") + size.to_bytes(3, "little") + body


def test_zlib_and_lzma_blocks_are_undone() -> None:
    body = b"the same bytes back" * 3
    assert compress.decompress(framed(b"ZL", zlib.compress(body), len(body)), len(body)) == body
    import lzma

    assert compress.decompress(framed(b"XZ", lzma.compress(body), len(body)), len(body)) == body


def test_a_damaged_frame_is_said_so_and_a_stranger_is_refused_by_name() -> None:
    body = b"forty bytes of nothing at all, to be fram"
    with pytest.raises(errors.FormatError, match="ran out after"):
        compress.decompress(framed(b"ZL", zlib.compress(body), 100), 100)
    with pytest.raises(errors.FormatError, match="says it is"):
        compress.decompress(framed(b"ZL", zlib.compress(body), len(body))[:-4], len(body))
    with pytest.raises(errors.UnsupportedFeatureError, match="unknown algorithm"):
        compress.decompress(framed(b"XX", body, len(body)), len(body))
    with pytest.raises(errors.FormatError, match="where 6 were promised"):
        compress.decompress(framed(b"ZL", zlib.compress(body), len(body)), len(body) - 35)


def test_a_pre_2005_block_is_deflate_with_the_wrapper_left_off() -> None:
    body = b"before 2005, ROOT carried its own PKZIP" * 2
    packer = zlib.compressobj(9, zlib.DEFLATED, -zlib.MAX_WBITS)
    bare = packer.compress(body) + packer.flush()
    assert compress.decompress(framed(b"CS", bare, len(body)), len(body)) == body
    with pytest.raises(errors.FormatError, match="would not inflate"):
        compress.decompress(framed(b"CS", b"not deflate", len(body)), len(body))
    with pytest.raises(errors.FormatError, match="a pre-2005 block gave"):
        compress.decompress(framed(b"CS", bare, len(body) - 10), len(body) - 10)


def test_lz4_blocks_decode_in_python_when_the_package_is_absent(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    body = b"an lz4 block of literals and matches, decoded in python" * 4
    from xrdroot.compression import compress as pack

    framed_block = pack(body, "lz4", 1)
    monkeypatch.setattr(compress, "_lz4_fast", None)
    assert compress.decompress(framed_block, len(body)) == body
    monkeypatch.setattr(compress, "_xxh64_fast", lambda data: 0)
    with pytest.raises(errors.FormatError, match="does not match the checksum"):
        compress.decompress(framed_block, len(body))


def test_lz4_damage_is_caught_by_its_own_rules(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compress, "_xxh64_fast", None)
    with pytest.raises(errors.FormatError, match="points 256 bytes before the block"):
        compress._lz4(b"\x00\x00\x01", 4)  # a match pointing before the block
    with pytest.raises(errors.FormatError, match="ends in the middle"):
        compress._lz4(b"\xf0\xff", 40)  # a length that runs off the end
    with pytest.raises(errors.FormatError, match="gave 3 bytes where 8 were promised"):
        compress._lz4(b"\x30abc", 8)  # literals only, but not as many as promised
