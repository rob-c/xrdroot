"""Reading RNTuples by ROOT's names: entries loaded into a model, views, and what is printed."""

from __future__ import annotations

import pathlib

import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from pyrootsupport import fresh
from xrdroot.pyroot.ntuple import reading as reading_module
from xrdroot.pyroot.ntuple.printing import Field, field_tree, json_text
from xrdroot.pyroot.ntuple.reading import _held_as

DATA = pathlib.Path(__file__).parent / "data" / "rntuple"


@pytest.fixture(autouse=True)
def _fresh(tmp_path):
    yield from fresh(tmp_path)


def _emulating() -> ROOT.RNTupleDescriptor.RCreateModelOptions:
    """The options a model of a class nothing declares is rebuilt with, ROOT's emulation."""
    options = ROOT.RNTupleDescriptor.RCreateModelOptions()
    options.SetEmulateUnknownTypes(True)
    return options


def _write(path: str = "r.root", name: str = "events") -> None:
    with xrdroot.create(path) as f:
        ntuple = f.rntuple(name, {"n": "std::int32_t", "pt": "std::vector<float>", "s": str,
                                  "ok": bool, "x": "double"})  # fmt: skip
        ntuple.extend({"n": [1, 2], "pt": [[0.5], [1.5, 2.5]], "s": ['a"b', "c\\d"],
                       "ok": [True, False], "x": [0.25, 1e-07]})  # fmt: skip


def test_a_reader_loads_each_entry_into_the_model_it_was_given() -> None:
    _write()
    model = ROOT.RNTupleModel.Create()
    n = model.MakeField["int"]("n")
    pt = model.MakeField["std::vector<float>"]("pt")
    reader = ROOT.RNTupleReader.Open(ROOT.std.move(model), "events", "r.root")
    seen = []
    for entry in reader:
        reader.LoadEntry(entry)
        seen.append((n.value, list(pt)))
    assert seen == [(1, [0.5]), (2, [1.5, 2.5])]
    assert reader.GetNEntries() == 2 and list(reader.GetEntryRange()) == [0, 1]
    assert reader.get() is reader and "2 entries" in repr(reader)
    other = reader.GetModel().CreateEntry()
    reader.LoadEntry(0, other)
    assert other.GetPtr("n").value == 1


def test_a_reader_with_no_model_has_every_field_it_can_hold() -> None:
    _write()
    reader = ROOT.RNTupleReader.Open("events", "r.root")
    assert reader.GetModel().GetFieldNames() == ["n", "pt", "s", "ok", "x"]
    reader.LoadEntry(1)
    assert reader.GetModel().GetDefaultEntry().GetPtr("s").value == "c\\d"
    path = DATA / "test_nested_structs_rntuple_v1-0-0-0.root"
    nested = ROOT.RNTupleReader.Open("ntuple", str(path))
    # ROOT's model of this file holds its struct only when something declares the class,
    # so asking for the model is the refusal ROOT throws - the members are still read by
    # the views, which do not go through a model.
    with pytest.raises(ROOT.RException) as refused:
        nested.GetModel()
    assert "unknown type: TopStruct" in refused.value.GetError().GetReport()
    assert nested.GetView["int"]("my_struct.i")(2) == 2
    emulated = ROOT.RNTupleReader.Open(_emulating(), "ntuple", str(path))
    assert emulated.GetModel().GetFieldNames() == ["my_struct"]


def test_a_view_of_a_record_field_hands_out_an_object_of_its_class() -> None:
    """``GetView<T>(name)(i)`` of a record is the class the file was written from, its
    members the values the file keeps - what roottest's makeproject reads back as
    ``event.foo``, where reading the file's members alone gives a dict."""
    model = ROOT.RNTupleModel.Create()
    model.AddField(ROOT.RFieldBase.Create("evt", "TLorentzVector").Unwrap())
    model.GetDefaultEntry()["evt"] = {"fP": {"fX": 1.0, "fY": 2.0, "fZ": 3.0}, "fE": 4.0}
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "events", "rec.root")
    writer.Fill()
    del writer
    reader = ROOT.RNTupleReader.Open("events", "rec.root")
    event = reader.GetView["TLorentzVector"]("evt")(0)
    assert isinstance(event, ROOT.TLorentzVector)
    assert (event.fP.fX, event.fP.fY, event.fP.fZ, event.fE) == (1.0, 2.0, 3.0, 4.0)


def test_a_reader_opens_an_rntuple_a_tfile_holds_or_gave() -> None:
    _write()
    f = ROOT.TFile("r.root")
    assert ROOT.RNTupleReader.Open("events", f).GetNEntries() == 2
    # ``f["events"]`` is the RNTuple itself, not a TObject standing for one, so a reader
    # opens it as ROOT's Python does.
    assert ROOT.RNTupleReader.Open(f["events"]).GetNEntries() == 2
    with xrdroot.open_root("r.root") as opened:
        descriptor = ROOT.RNTupleReader.Open(opened["events"]).GetDescriptor()
    assert (descriptor.GetName(), descriptor.GetDescription(), descriptor.GetNEntries()) == (
        "events", "", 2)  # fmt: skip
    assert descriptor.GetNClusters() == 1 and descriptor.GetNFields() == 7
    with pytest.raises(TypeError, match="takes a model or not"):
        ROOT.RNTupleReader.Open("events")


def test_a_view_reads_a_field_by_entry_and_a_vectors_items_by_theirs() -> None:
    _write()
    reader = ROOT.RNTupleReader.Open("events", "r.root")
    view = reader.GetView["int"]("n")
    assert [view(i) for i in view.GetFieldRange()] == [1, 2]
    items = ROOT.RNTupleView["float"](reader.GetView["float"]("pt._0"))
    assert [items(i) for i in items.GetFieldRange()] == [0.5, 1.5, 2.5]


def test_a_view_of_a_type_xrdroot_cannot_hold_hands_the_column_out_as_it_is() -> None:
    """A view named for a type this layer refuses - an atomic, whose field RNTuple writes
    from the item under it - gives the column's own value rather than refusing the read
    of a field it can still give."""
    _write()
    reader = ROOT.RNTupleReader.Open("events", "r.root")
    plain = ROOT.RNTupleView(reader, "n", "std::atomic<int>")
    assert plain(0) == 1
    #: A view made by its name alone reads the type the file keeps for the field, and a
    #: field the file does not have is a view that hands the column out as it is.
    assert ROOT.RNTupleView(reader, "n")(0) == 1
    assert _held_as(reader, "nothing", None) is None


def test_a_view_of_a_nullable_field_hands_out_the_optional_it_holds() -> None:
    """``GetView<std::optional<float>>(name)(i)`` is a ``std::optional``, empty where the
    entry kept nothing - a field added to a model after entries were written has no value
    for them - so ``has_value()`` and ``value()`` are asked of it, as ROOT's view answers."""
    model = ROOT.RNTupleModel.Create()
    model.MakeField["std::optional<float>"]("A")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "events", "opt.root")
    ptr = writer.GetModel().GetDefaultEntry().GetPtr["std::optional<float>"]("A")
    ptr.value = 1.0
    writer.Fill()
    ptr.reset()
    writer.Fill()
    del writer
    view = ROOT.RNTupleReader.Open("events", "opt.root").GetView["std::optional<float>"]("A")
    assert view(0).has_value() and view(0).value() == 1.0
    assert not view(1).has_value()


def test_a_reader_prints_its_fields_in_roots_box_and_an_entry_in_json(capsys) -> None:
    _write()
    reader = ROOT.RNTupleReader.Open("events", "r.root")
    reader.PrintInfo()
    reader.Show(0)
    out = capsys.readouterr().out.splitlines()
    assert out[0] == "*" * 36 + " NTUPLE " + "*" * 36
    assert out[1] == "* N-Tuple : events" + " " * 61 + "*"
    assert out[4] == "* Field 1       : n (std::int32_t)" + " " * 45 + "*"
    assert out[6] == "*   Field 2.1   : _0 (float)" + " " * 51 + "*"
    assert out[-7:] == ["{", '  "n": 1,', '  "pt": [0.5],', '  "s": "a\\"b",', '  "ok": true,',
                        '  "x": 0.25', "}"]  # fmt: skip
    assert json_text({"x": 1e-07, "ok": False, "s": "c\\d"}) == (
        '{\n  "x": 1e-07,\n  "ok": false,\n  "s": "c\\\\d"\n}\n')  # fmt: skip
    stream = ROOT.std.ostringstream()
    reader.PrintInfo(ROOT.ENTupleInfo.kSummary, stream)
    assert stream.str().splitlines()[1] == out[1]


def test_an_entry_in_json_has_roots_layout_for_records_in_and_out_of_collections() -> None:
    """A record outside a collection takes a line per member, its brace under its name's
    indent even when empty; inside one it is written on one line, as ROOT's single-line
    printing of a collection's items does - and an entry of no fields is ``{}``."""
    text = json_text({"r": {"a": 1, "in": {}}, "v": [{"b": 2.5, "c": [1]}]})
    assert text == ('{\n  "r": {\n    "a": 1,\n    "in": {    }\n  },\n'
                    '  "v": [{"b": 2.5, "c": [1]}]\n}\n')  # fmt: skip
    assert json_text({}) == "{}\n"


def test_an_entry_in_json_takes_the_streams_format_for_its_numbers() -> None:
    """ROOT writes each number through the stream it shows the entry on, so a stream left
    fixed at two places writes a double as ``-0.15``."""
    stream = ROOT.std.ostringstream()
    stream << ROOT.std.fixed << ROOT.std.setprecision(2)
    assert json_text({"x": -0.1535}, stream) == '{\n  "x": -0.15\n}\n'


def test_an_entry_in_json_writes_a_bitset_as_root_writes_its_bit_string() -> None:
    """ROOT's visitor hands a ``std::bitset`` over as its text, highest bit first, while a
    reader hands the bits over lowest first, the way the column stores them - so a
    ``std::bitset<4>`` of ``1000`` reads back as four flags whose last is set."""
    model = ROOT.RNTupleModel.Create()
    bits = model.MakeField["std::bitset<4>"]("bs")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntpl", "b.root")
    bits.value = ROOT.std.bitset[4]("1000")
    writer.Fill()
    bits.value = ROOT.std.bitset[4]("0101")
    writer.Fill()
    del writer
    with ROOT.RNTupleReader.Open("ntpl", "b.root") as reader:
        assert reader._read("bs")[0].tolist() == [False, False, False, True]
        reader.Show(0)
        out = ROOT.std.ostringstream()
        reader.Show(1, out)
        assert out.str() == '{\n  "bs": "0101"\n}\n'
    assert json_text({"bs": [False, False, False, True]}, None,
                     {"bs": Field("bs", "std::bitset<4>")}) == (
        '{\n  "bs": "1000"\n}\n')  # fmt: skip


def test_an_entry_in_json_writes_a_byte_in_hex_and_an_empty_pointer_as_null() -> None:
    """A ``std::byte`` is the number it holds to a reader but hexadecimal to ROOT's JSON -
    ``0x89`` - and a ``std::unique_ptr`` that holds nothing is JSON's ``null``."""
    model = ROOT.RNTupleModel.Create()
    byte = model.MakeField["std::byte"]("byte")
    held = model.MakeField["std::unique_ptr<std::string>"]("pstring")
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "ntpl", "y.root")
    byte.value = 137
    writer.Fill()
    byte.value = 42
    held.value = "abc"
    writer.Fill()
    del writer
    with ROOT.RNTupleReader.Open("ntpl", "y.root") as reader:
        out = ROOT.std.ostringstream()
        reader.Show(0, out)
        assert out.str() == '{\n  "byte": 0x89,\n  "pstring": null\n}\n'
        assert reader._read("byte")[0] == 137
        tree = field_tree(reader._ntuple)
    assert json_text({"byte": 137, "pstring": None}, None, tree) == (
        '{\n  "byte": 0x89,\n  "pstring": null\n}\n')  # fmt: skip


def test_an_entry_in_json_names_a_member_as_the_descriptors_field_tree_does() -> None:
    """``Show`` walks the descriptor's tree, so a base class's record is named ``:_0`` - as
    ROOT's field tree names it - and a ``std::byte`` member of a record is hexadecimal
    like one outside a record; the reader finds the base's record under the class's name."""
    inner = [Field("a", "float"), Field("b", "std::byte")]
    members = [Field(":_0", "CustomStruct", inner), Field("a_v", "std::vector<float>"),
               Field("laid_out_elsewhere", "float")]  # a member the reader gave no value for
    tree = {"DerivedA": Field("DerivedA", "DerivedA", members)}
    value = {"CustomStruct": {"a": 4.1, "b": 0}, "a_v": []}
    assert json_text({"DerivedA": value}, None, tree) == (
        '{\n  "DerivedA": {\n    ":_0": {\n      "a": 4.1,\n      "b": 0x00\n    },\n'
        '    "a_v": []\n  }\n}\n')  # fmt: skip


def test_an_entry_in_json_writes_a_record_of_an_untyped_field_from_its_values_alone() -> None:
    """A record the file keeps no type name for - a collection made by hand - has no type
    here to read a member's name or format from, and is written as the values come."""
    untyped = Field("_0", "")
    assert untyped.kind is None
    assert json_text({"c": [{"a": 1, "b": [2]}]}, None, {"c": Field("c", "")}) == (
        '{\n  "c": [{"a": 1, "b": [2]}]\n}\n')  # fmt: skip
    pair = Field("p", "std::pair<float,std::string>")
    assert json_text({"p": {"_0": 1.5, "_1": "x"}}, None, {"p": pair}) == (
        '{\n  "p": {\n    "_0": 1.5,\n    "_1": "x"\n  }\n}\n')  # fmt: skip


def test_an_entry_in_json_writes_a_map_as_the_pairs_the_file_stores_it_as() -> None:
    """A map is a collection of ``std::pair`` records, which ROOT shows as its pairs in key
    order - ``[{"_0": "bar", "_1": 2.72}, …]`` - and not as the object a reader hands
    over."""
    tree = {"mapF": Field("mapF", "std::map<std::string,float>")}
    assert json_text({"mapF": {"foo": 3.14, "bar": 2.72}}, None, tree) == (
        '{\n  "mapF": [{"_0": "bar", "_1": 2.72}, {"_0": "foo", "_1": 3.14}]\n}\n')  # fmt: skip


def test_loading_an_entry_past_the_end_is_refused_in_roots_words() -> None:
    """ROOT's ``RPageSource::LoadEntry`` refuses an entry the source has not got before it
    reads a column of it, and ROOT's own test matches on its words."""
    _write()
    reader = ROOT.RNTupleReader.Open("events", "r.root")
    with pytest.raises(Exception, match="entry with index 2 out of bounds"):
        reader.LoadEntry(2)


def test_a_reader_is_a_context_manager_that_lets_its_file_go() -> None:
    """ROOT's Python layer wraps a reader: one ``with`` block, then nothing.

    The three refusals are ROOT's own words, because a test of ROOT's matches
    on them.
    """
    _write()
    reader = ROOT.RNTupleReader.Open("events", "r.root")
    with reader as held:
        assert held is reader and held.GetNEntries() == 2
        entry = held.CreateEntry()
        held.LoadEntry(1, entry)
        assert entry["n"] == 2
        with pytest.raises(RuntimeError, match="cannot nest `with` statements using the same"):
            with reader:
                pass
    with pytest.raises(RuntimeError, match="cannot access RNTupleReader after the `with`"):
        reader.GetNEntries()
    with pytest.raises(RuntimeError, match="cannot reuse RNTupleReader in multiple"):
        with reader:
            pass
    assert entry["n"] == 2  # an entry's values outlive the reader that filled them


def test_a_reader_given_up_is_still_a_reader_of_its_class_name() -> None:
    """The end of a ``with`` block makes the reader an object of a subclass that refuses
    every public name - made once for the class - so an open reader pays nothing for the
    refusal; the object is still a reader, under the reader's own name."""
    _write()
    readers = [ROOT.RNTupleReader.Open("events", "r.root") for _ in range(2)]
    for reader in readers:
        with reader:
            pass
    first, second = readers
    assert type(first) is type(second) and type(first) is not ROOT.RNTupleReader
    assert isinstance(first, ROOT.RNTupleReader) and type(first).__name__ == "RNTupleReader"
    assert first._closed
    with pytest.raises(RuntimeError, match="cannot access RNTupleReader after the `with`"):
        first.GetNEntries()


def test_an_entry_takes_and_gives_its_values_by_field_name() -> None:
    """``entry["f"] = v`` is PyROOT's pythonization of ``GetPtr<T>(name)``, typed as the
    field is: a string field takes a ``str``, a number field a number."""
    model = ROOT.RNTupleModel.Create()
    model.MakeField["int"]("n")
    model.MakeField["std::string"]("s")
    model.MakeField["std::vector<float>"]("v")
    entry = model.CreateEntry()
    entry["n"], entry["s"], entry["v"] = 7, "seven", [1.5, 2.5]
    assert (entry["n"], entry["s"], list(entry["v"])) == (7, "seven", [1.5, 2.5])
    with pytest.raises(TypeError, match="is a std::string, so it holds a str, not a int"):
        entry["s"] = 7
    with pytest.raises(TypeError, match="is a std::int32_t, so it holds a number, not a str"):
        entry["n"] = "seven"
    with pytest.raises(TypeError, match="holds a number, not a object"):
        entry["n"] = object()
    with pytest.raises(KeyError, match="invalid field name: nothing"):
        entry["nothing"] = 1


def test_a_model_of_every_field_leaves_a_record_to_the_views_of_its_members() -> None:
    from xrdroot.pyroot.ntuple.reading import _model_of

    class _Written:
        def cxx_types(self) -> dict[str, str]:
            return {"n": "int", "rec": "TLorentzVector", "vs": "std::vector<std::string>"}

    assert _model_of(_Written()).GetFieldNames() == ["n", "vs"]


# -- the descriptor's clusters and pages -----------------------------------------


def test_the_descriptor_reports_each_cluster_and_the_pages_of_a_column() -> None:
    """``GetClusterDescriptor`` and its page ranges, as ``rfield_string.cxx`` asks them."""
    with xrdroot.create("pages.root") as out:
        ntuple = out.rntuple("rs", {"st": str})
        ntuple.extend({"st": ["foooooo"] * 5000})
    reader = ROOT.RNTupleReader.Open("rs", "pages.root")
    descriptor = reader.GetDescriptor()
    assert descriptor.GetNClusters() >= 1
    cluster = descriptor.GetClusterDescriptor(0)
    assert cluster.GetFirstEntryIndex() == 0
    assert cluster.GetNEntries() > 0
    index = cluster.GetPageRange(0).GetPageInfos()
    assert index.size() == 1 and index.at(0).GetNElements() == cluster.GetNEntries()
    chars = cluster.GetPageRange(1).GetPageInfos()
    assert chars.at(0).GetElementIndex() == 0
    assert chars.at(0).GetNElements() == 7 * cluster.GetNEntries()  # "foooooo" per entry
    assert chars.at(0).GetSize() > 0
    offset, size = chars.at(0).GetLocator()
    assert offset > 0 and size == chars.at(0).GetSize()
    assert cluster.GetPageRange(2).GetPageInfos().size() == 0


def test_a_page_of_a_column_can_be_named_by_the_field_it_belongs_to() -> None:
    with xrdroot.create("named.root") as out:
        ntuple = out.rntuple("rs", {"st": str, "n": "std::int32_t"})
        ntuple.extend({"st": ["x"] * 10, "n": list(range(10))})
    cluster = ROOT.RNTupleReader.Open("rs", "named.root").GetDescriptor().GetClusterDescriptor(0)
    assert cluster.GetPageRange("n").GetPageInfos().at(0).GetNElements() == 10
    with pytest.raises(KeyError, match="no column called 'nowhere'"):
        cluster.GetPageRange("nowhere")


def test_a_cluster_that_this_rntuple_does_not_have_is_an_index_error() -> None:
    with xrdroot.create("few.root") as out:
        ntuple = out.rntuple("rs", {"n": "std::int32_t"})
        ntuple.extend({"n": [1, 2, 3]})
    descriptor = ROOT.RNTupleReader.Open("rs", "few.root").GetDescriptor()
    count = descriptor.GetNClusters()
    with pytest.raises(IndexError, match=f"there is no cluster {count}"):
        descriptor.GetClusterDescriptor(count)


# -- the index a schema is walked by ---------------------------------------------


def test_the_index_of_a_schemas_fields_is_built_once_for_all_of_them() -> None:
    """``_principals`` answers every field's first column, and asks the schema for its id
    index once: building it again per field costs the square of a hundred thousand fields,
    which is the model ``ntuple_limits`` writes."""
    from xrdroot.pyroot.ntuple.reading import _principals

    class _Field:
        def __init__(self, ident: int) -> None:
            self.id, self.name, self.top = ident, f"f{ident}", True
            self.parent, self.children, self.flags = -1, [], 0

    class _CountingFields(list):
        """A schema's fields, counting how many times they are indexed by id."""
        walked = 0

        def __iter__(self):  # type: ignore[no-untyped-def]
            type(self).walked += 1
            return super().__iter__()

    class _Column:
        flags = first = 0

        def __init__(self, field: int) -> None:
            self.field = field

    class _Schema:
        fields = _CountingFields(_Field(index) for index in range(50))

    class _Store:
        schema = _Schema()

    _Store.schema.columns = [_Column(index) for index in range(50)]

    class _Ntuple:
        _store = _Store()

    principals = _principals(_Ntuple())
    assert sorted(principals) == sorted(f"f{index}" for index in range(50))
    assert principals["f7"].GetFirstElementIndex() == 0
    #: Once for the index and once for the loop over it - constant in the number of fields,
    #: where indexing them inside each field's own walk would be that number squared.
    assert _CountingFields.walked == 2


def test_a_view_of_a_number_reads_its_column_with_one_call_a_value() -> None:
    """``view(i)`` of a plain number is ``column.item(i)`` - one call into the column -
    and the column is asked for once, not once an entry.

    A bulk read of a large RNTuple is ten million of these, so a NumPy scalar made and
    a method called on it, and a reader asked for the column again at every value, are
    what keeps a test of ROOT's from fitting its cap.
    """
    _write()
    reader = ROOT.RNTupleReader.Open("events", "r.root")
    view = reader.GetView["int"]("n")
    assert view(0) == 1
    column = reader._columns["n"]

    class _Counted(type(column)):
        items, gets = 0, 0

        def item(self, *args):
            _Counted.items += 1
            return super().item(*args)

        def __getitem__(self, index):
            _Counted.gets += 1
            return super().__getitem__(index)

    asked = []
    asked_once = reader.column
    reader.column = lambda name: asked.append(name) or asked_once(name)
    reader._columns["n"] = counted = column.view(_Counted)
    second = reader.GetView["int"]("n")
    assert [second(i) for i in range(len(counted))] == [1, 2]
    assert (_Counted.items, _Counted.gets) == (2, 0), "one call into the column a value"
    assert asked == ["n"], "the column is asked for once, then kept"
    #: A value a view cannot hand out as the column keeps it - here a ``double`` of a
    #: ``float`` field, which ROOT converts - takes the whole of the read, and a number
    #: outside the column is ROOT's ``RException``.
    cast = reader.GetView["double"]("x")
    assert cast(0) == 0.25
    with pytest.raises(RuntimeError, match="index 2 is out of bounds for field 'n'"):
        view(2)
    with pytest.raises(RuntimeError, match="index -1 is out of bounds for field 'n'"):
        view(-1)


def test_a_view_read_while_the_counters_are_on_counts_the_pages_it_unseals() -> None:
    """The one call a plain number's read takes is for a reader whose counters are off.

    With them on, every value a view hands out unseals the pages of the cluster it is in,
    as ROOT's page source does, and the counter says so - so a view of a number that was
    read before the counters were turned on is read the whole way afterwards.
    """
    _write()
    reader = ROOT.RNTupleReader.Open("events", "r.root")
    view = reader.GetView["int"]("n")
    assert view(0) == 1
    reader.EnableMetrics()
    unsealed = reader.GetMetrics().GetCounter("RNTupleReader.RPageSourceFile.nPageUnsealed")
    before = unsealed.GetValueAsInt()
    assert view(1) == 2
    assert unsealed.GetValueAsInt() > before


def test_an_entry_is_loaded_by_a_plan_whose_disk_types_are_asked_once() -> None:
    """What the file keeps each field as is a property of the file, so a reader asks it when
    the entry it loads is first planned and not at every entry of a walk.

    ``_disk_type`` parses the file's spelling of a type - through the pycxx standard library's
    own spelling rules - which is what a ``LoadEntry`` of one field of a million entries
    would otherwise ask a million times to be told the same type.
    """
    _write()
    reader = ROOT.RNTupleReader.Open("events", "r.root")
    asked: list[str] = []
    known = reading_module._disk_type

    def counted(reader_: object, name: str, kind: object) -> object:
        asked.append(name)
        return known(reader_, name, kind)

    reading_module._disk_type = counted
    try:
        for entry in reader.GetEntryRange():
            reader.LoadEntry(entry)
    finally:
        reading_module._disk_type = known
    assert sorted(asked) == ["n", "ok", "pt", "s", "x"]


def test_a_page_source_named_in_full_refuses_an_invalid_entry_range() -> None:
    """``ROOT::Internal::RPageSourceFile`` is the page-level engine class a program names
    in full, and its ``SetEntryRange`` refuses a range past the entries there are - in
    ROOT's words, as ROOT's own RPageSource::SetEntryRange throws."""
    _write()
    source = ROOT.Internal.RPageSourceFile("events", "r.root", ROOT.RNTupleReadOptions())
    source.Attach()
    with pytest.raises(Exception, match="invalid entry range"):
        source.SetEntryRange([0, source.GetNEntries() + 1])
    source.SetEntryRange([0, source.GetNEntries()])


def test_a_fields_shared_ptr_answers_the_cxx_type_the_field_was_declared_with() -> None:
    """A ``char *`` taken over a field's value - ``reinterpret_cast<char *>(&val)[b]``,
    which is how a split column is packed - walks the memory the number is stored in, so
    the holder tells the byte machinery the C++ spelling it was declared with."""
    model = ROOT.RNTupleModel.Create()
    held = model.MakeField["std::int16_t"]("n")
    assert held.ctype == "std::int16_t"
