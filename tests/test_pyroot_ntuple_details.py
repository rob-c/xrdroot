"""What an RNTuple reader prints of its storage and counts of its reading, as ROOT prints them."""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.ntuple import details, metrics
from xrdroot.pyroot.ntuple.details import memory_size, print_details, qualified_name
from xrdroot.pyroot.ntuple.metrics import ReaderMetrics, RNTupleMetrics, RNTuplePerfCounter


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _write(path: str = "d.root") -> None:
    """Two entries stored as they are, so that every size is the elements' own."""
    with xrdroot.create(path, compression=None) as f:
        ntuple = f.rntuple("events", {"n": "std::int32_t", "pt": "std::vector<float>"})
        ntuple.extend({"n": [1, 2], "pt": [[0.5], [1.5, 2.5]]})


def _text(reader: object, what: int) -> str:
    stream = ROOT.std.ostringstream()
    reader.PrintInfo(what, stream)  # type: ignore[attr-defined]
    return str(stream.str())


def test_the_storage_details_are_roots_descriptor_printout_line_for_line() -> None:
    """Every page summed over the RNTuple, per cluster and per column - a vector's offsets an
    ``Index64`` of eight bytes, its items a field ``pt._0`` - and the ratios fixed at two
    places, the metadata's at three."""
    _write()
    text = _text(ROOT.RNTupleReader.Open("events", "d.root"), ROOT.ENTupleInfo.kStorageDetails)
    lines = text.splitlines()
    assert lines[:12] == [
        "=" * 60, "NTUPLE:      events", "Compression: 0", "-" * 60,
        "  # Entries:        2", "  # Fields:         4", "  # Columns:        3",
        "  # Alias Columns:  0", "  # Pages:          3", "  # Clusters:       1",
        "  Size on storage:  36 B", "  Compression rate: 1.00",
    ]  # fmt: skip
    header, footer = int(lines[12].split()[2]), int(lines[13].split()[2])
    assert lines[14] == f"  Metadata / data:  {(header + footer) / 36:.3f}"
    assert lines[15:23] == [
        "-" * 60, "CLUSTER DETAILS", "-" * 60,
        "  #     0   Entry range:     [0..1]  --  2", "            # Pages:         3",
        "            Size on storage: 36 B", "            Compression:     1.00", "-" * 60,
    ]  # fmt: skip
    assert lines[25:33] == [
        "  n [#0]  --  Int32" + " " * 35 + "{id:0}", "    # Elements:          2",
        "    # Pages:             1", "    Avg elements / page: 2", "    Avg page size:       8 B",
        "    Size on storage:     8 B", "    Compression:         1.00", "." * 60,
    ]  # fmt: skip
    assert lines[33] == "  pt [#0]  --  Index64" + " " * 32 + "{id:1}"
    assert lines[41] == "  pt._0 [#0]  --  Real32" + " " * 30 + "{id:2}"


def test_the_storage_details_leave_their_stream_fixed_at_two_places() -> None:
    """ROOT sets ``std::fixed`` and a precision on the stream and never sets them back, so a
    number the macro prints after them is fixed too - ntpl005's ``File size: 9.53 MiB``."""
    _write()
    stream = ROOT.std.ostringstream()
    ROOT.RNTupleReader.Open("events", "d.root").PrintInfo(ROOT.ENTupleInfo.kStorageDetails, stream)
    stream << 0.123456
    assert stream.str().endswith("....\n0.12")


def test_a_column_shows_its_representation_description_and_an_empty_ones_averages() -> None:
    """A column of a second representation says so, a described field's description is
    shown, a column with no pages averages to nothing, and a name too long for the width
    leaves the id straight after it."""
    column = SimpleNamespace(type=0x19, rep=1, id=5)
    stream = ROOT.std.ostringstream()
    details._column(details._Column(column, "a" * 70, 0, "what it is"), stream)
    lines = str(stream.str()).splitlines()
    assert lines[0] == f"  {'a' * 70} [#0 / R.1]  --  SplitReal64{{id:5}}"
    assert lines[1] == "    Description:         what it is"
    assert lines[4:6] == ["    Avg elements / page: 0", "    Avg page size:       0 B"]
    assert lines[7] == "    Compression:         nan"


def test_a_suppressed_column_range_counts_for_nothing() -> None:
    """A cluster where another representation of the field is the live one holds no pages
    of this one, and ROOT skips it."""
    info = details._Column(SimpleNamespace(type=0x19, rep=0, id=0), "x", 0, "")
    totals, cluster = details._Totals(), details._Cluster(0, 1)
    details._add(info, SimpleNamespace(suppressed=True), cluster, totals)
    assert (info.pages, totals.compression, cluster.stored) == (0, -1, 0)


def test_an_element_takes_in_memory_what_roots_column_element_holds() -> None:
    """An offset is a 64-bit ``RColumnIndex`` however it is stored, a float stored in fewer
    bits a ``float``, a variant's switch sixteen bytes and a bit a ``bool``."""
    assert [memory_size(code) for code in (0x0E, 0x1A, 0x0B, 0x1D, 0x10, 0x00, 0x19)] == [
        8, 8, 4, 4, 16, 1, 8
    ]  # fmt: skip


def test_a_fields_name_is_dotted_with_its_parents() -> None:
    fields = [SimpleNamespace(top=True, name="v3", parent=0),
              SimpleNamespace(top=False, name="fX", parent=0)]  # fmt: skip
    assert qualified_name(fields, 1) == "v3.fX"


def test_a_ratio_of_nothing_is_cs_infinity_or_nan() -> None:
    assert math.isinf(details._ratio(1, 0)) and math.isnan(details._ratio(0, 0))


def test_the_storage_details_print_through_cout_by_default(capsys) -> None:
    _write()
    reader = ROOT.RNTupleReader.Open("events", "d.root")
    stream = ROOT.std.ostringstream()
    print_details(reader._ntuple, stream)
    assert stream.str().startswith("=" * 60)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr("xrdroot.pyroot.ntuple.reading.print_details",
                      lambda ntuple, out: out.write("details\n"))  # fmt: skip
        reader.PrintInfo(ROOT.ENTupleInfo.kStorageDetails)
    assert capsys.readouterr().out == "details\n"


# -- the reader's metrics ---------------------------------------------------------


def test_metrics_say_they_are_off_until_they_are_enabled() -> None:
    _write()
    reader = ROOT.RNTupleReader.Open("events", "d.root")
    assert _text(reader, ROOT.ENTupleInfo.kMetrics) == "RNTupleReader metrics disabled!\n"
    assert not reader.GetMetrics().IsEnabled() and reader.GetMetrics().GetName() == "RNTupleReader"


def test_metrics_count_each_partial_cluster_a_field_is_read_from() -> None:
    """A field read while the metrics are on costs one vector read of its pages per cluster,
    in as many byte ranges as the pages lie apart - a vector's offsets and items lie end to
    end - and each page's bytes with its checksum; ``Show`` reads through a reader of its
    own, and a field read again costs nothing more. Measured on ROOT 6.40.04 for this file
    (`/tmp/z4oracle.C`): one cluster, one vector read of one contiguous range, three pages
    unsealed and three in the page pool."""
    _write()
    reader = ROOT.RNTupleReader.Open("events", "d.root")
    reader.Show(0, ROOT.std.ostringstream())
    reader.EnableMetrics()
    reader.LoadEntry(1)
    reader.LoadEntry(0)
    counter = reader.GetMetrics().GetCounter
    found = {name: counter(f"RNTupleReader.RPageSourceFile.{name}").GetValueAsInt()
             for name in ("nReadV", "nRead", "szReadPayload", "szUnzip", "nClusterLoaded",
                          "nPageRead", "nPageUnsealed")}  # fmt: skip
    # n: one 8-byte page; pt: 16 bytes of offsets and 12 of items; a checksum of 8 after each.
    assert found == {"nReadV": 1, "nRead": 1, "szReadPayload": 16 + 44, "szUnzip": 8 + 28,
                     "nClusterLoaded": 1, "nPageRead": 3, "nPageUnsealed": 3}  # fmt: skip
    assert counter("RNTupleReader.RPageSourceFile.RPagePool.nPage").GetValueAsInt() == 3
    assert counter("RNTupleReader.RPageSourceFile.rtCompression").GetValueAsString() == "1.666667"
    lines = _text(reader, ROOT.ENTupleInfo.kMetrics).splitlines()
    assert lines[0] == "RNTupleReader.RPageSourceFile.nReadV||number of vector read requests|1"
    assert lines[-1] == (
        "RNTupleReader.RPageSourceFile.RPagePool.nPage||number of currently cached pages|3"
    )
    assert len(lines) == 19


def test_a_view_destroyed_lets_its_pages_go_and_the_cluster_it_read_stays() -> None:
    """A view's scope is how a macro tells the reader it is no longer interested in its
    field: the field's page leaves the pool while the cluster it read stays cached, as
    ntpl005's two loops end with one cluster and the one page of the field still read."""
    _write()
    reader = ROOT.RNTupleReader.Open("events", "d.root")
    reader.EnableMetrics()
    counter = reader.GetMetrics().GetCounter
    pools = "RNTupleReader.RPageSourceFile"
    view = reader.GetView["std::int32_t"]("n")
    assert [view(0), view(1)] == [1, 2]
    assert counter(f"{pools}.RClusterPool.nCluster").GetValueAsInt() == 1
    assert counter(f"{pools}.RPagePool.nPage").GetValueAsInt() == 1
    view._destruct()
    assert counter(f"{pools}.RClusterPool.nCluster").GetValueAsInt() == 1
    assert counter(f"{pools}.RPagePool.nPage").GetValueAsInt() == 0


def test_a_counter_outside_the_set_or_unknown_to_it_is_none() -> None:
    made = RNTupleMetrics("Outer", [], [RNTupleMetrics("Inner", [], [])])
    assert made.GetCounter("Other.nRead") is None
    assert made.GetCounter("Outer.Inner.nothing") is None


def test_a_ratio_with_nothing_to_divide_by_is_cs_nan() -> None:
    """ROOT's worked-out counters are NaN until what they divide by is counted: ``nan`` as
    text, and nothing as a whole number."""
    counter = RNTuplePerfCounter("bwRead", "MB/s", "bandwidth", lambda: None)
    assert (counter.GetValueAsString(), counter.GetValueAsInt()) == ("nan", 0)
    assert counter.ToString() == "bwRead|MB/s|bandwidth|nan"
    assert (counter.GetName(), counter.GetUnit(), counter.GetDescription()) == (
        "bwRead", "MB/s", "bandwidth")  # fmt: skip
    assert "bwRead|MB/s" in repr(counter)
    assert metrics._per(5, 0) is None and metrics._per(5, 10) == 500.0
    assert metrics._efficiency(0, 1) is None and metrics._efficiency(3, 1) == 0.75
    assert metrics._fraction(1, 0) is None


def test_metrics_pass_over_columns_a_cluster_lacks_or_keeps_suppressed() -> None:
    """A cluster that lists fewer columns, or a column another representation stands in for
    there, has no pages of it to read; a name no field has has no columns."""
    column = SimpleNamespace(id=0, type=0x19, bits=64)
    field = SimpleNamespace(top=True, name="x", children=[], columns=[[0]])
    schema = SimpleNamespace(fields=[field], columns=[column])
    clusters = [
        SimpleNamespace(columns=[]), SimpleNamespace(columns=[SimpleNamespace(suppressed=True)])
    ]
    store = SimpleNamespace(schema=schema, groups=[0], clusters=lambda group: clusters)
    counted = ReaderMetrics(store)
    counted._count("x")
    assert counted.values["nClusterLoaded"] == 0 and counted.cached["nPage"] == 1
    assert list(metrics._columns_of(schema, "y")) == []
    assert list(metrics._columns_of(schema, "x.z")) == []


def test_an_active_entry_token_keeps_the_entry_it_is_told() -> None:
    _write()
    token = ROOT.RNTupleReader.Open("events", "d.root").CreateActiveEntryToken()
    assert token.GetEntryNumber() == ROOT.kInvalidNTupleIndex
    token.SetEntryNumber(1)
    assert token.GetEntryNumber() == 1
    token.Reset()
    assert token.GetEntryNumber() == ROOT.kInvalidNTupleIndex


def test_a_field_a_view_read_before_the_metrics_were_on_is_counted_once_they_are() -> None:
    """A view answers from the column the reader keeps once it is read - but a field read
    before the metrics were enabled is still counted the first time it is read after."""
    _write()
    reader = ROOT.RNTupleReader.Open("events", "d.root")
    view = reader.GetView["int"]("n")
    assert view(1) == 2
    counter = reader.GetMetrics().GetCounter("RNTupleReader.RPageSourceFile.nPageRead")
    assert counter.GetValueAsInt() == 0
    reader.EnableMetrics()
    assert [view(0), view(1)] == [1, 2]
    assert counter.GetValueAsInt() == 1
