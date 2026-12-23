"""A loop writing an ntuple from a draw, and a loop adding a column up, written as arrays.

Python turning 268 million times through ``x = r.Rndm(); total += x; nt->Fill();`` is
minutes of a test's 300 s, and the same for reading the values back. ``RndmArray`` draws
``n`` in the stream's own order and one write of the ntuple takes them all, so the loop
is written as those and comes out the same to the last bit - the running total added up
one at a time in the loop's order. Anything the arrays could not keep the same - a
writer that is not ROOT's own, a field that is not one ``double``, a second draw, a view
that converts or stores - is written as the loop it was.
"""

from __future__ import annotations

import numpy as np
import pytest
from pycxx.std.cells import ItemRef

from xrdroot import pyroot as ROOT
from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime.ntuplefill import fill_ntuple_bulk, sum_view_entries

WRITING = """RNTupleModel *model = RNTupleModel::Create();
   auto &x = *model->MakeField<double>("x");
   RNTupleWriteOptions options;
   auto nt = RNTupleWriter::Recreate(std::move(model), "nt", "%s", options);
   TRandom3 r(1);
   double total = 0.0;
"""

READING = """RNTupleReader *reader = RNTupleReader::Open("nt", "%s");
   auto view = reader->GetView<double>("x");
   double running = 0.0;
"""


def program(body: str, name: str, head: str = WRITING) -> str:
    """The C++ of a program writing ``name`` in the loop ``body``, one entry a turn."""
    return (f'double t() {{\n{head % name}for (int i = 0; i < 1000; i++) {{ {body} }}'
            '\nreturn total; }\n')


def written(body: str, name: str, head: str = WRITING) -> str:
    """The Python that program is translated into."""
    return translate(program(body, name, head), "t.C")


def read_program(loop: str, name: str) -> str:
    """The C++ of a program reading ``name``'s entries through ``loop``."""
    return f'double t() {{\n{READING % name}{loop}\nreturn running; }}\n'


def reading(loop: str, name: str) -> str:
    """The Python that program is translated into."""
    return translate(read_program(loop, name), "t.C")


def test_a_loop_writing_one_field_from_a_draw_is_one_bulk_write() -> None:
    text = written("x = r.Rndm(); total += x; nt->Fill();", "one.root")
    assert "fill_ntuple_bulk(nt, count_1, r, 'Rndm', (x, ), (total, ))" in text
    assert "x.value = bulk_2[0][0]" in text and "total = bulk_2[1][0]" in text
    #: The loop as written is still there, behind the test, and is what runs when the
    #: objects are not the ones the bulk write knows.
    assert "if bulk_2 is None:" in text and "x.value = r.Rndm()" in text
    compile(text, "t.C", "exec")


def test_a_loop_adding_a_whole_column_up_is_one_array_added() -> None:
    text = reading("for (auto i : reader->GetEntryRange()) { running += view(i); }", "read.root")
    assert "entries_1 = reader.GetEntryRange()" in text
    assert "total_2 = sum_view_entries(view, entries_1, running)" in text
    assert "if total_2 is None:" in text and "running += view(i)" in text
    assert "running = total_2" in text
    compile(text, "t.C", "exec")


@pytest.mark.parametrize(
    "body",
    [
        # not a write at all: the draw first and an addition last
        "x = r.Rndm(); total += x;",
        # the Fill takes a value, so it is not the writer's own default entry
        "x = r.Rndm(); total += x; nt->Fill(7);",
        # a Fill before the draw, so the draw is not the first statement
        "nt->Fill(); x = r.Rndm(); total += x;",
        # one statement only
        "nt->Fill();",
        # a fresh variable a turn, not the field assigned to
        "double drawn = r.Rndm(); total += drawn; nt->Fill();",
        # an addition assigned into rather than a plain assignment
        "x += r.Rndm(); total += x; nt->Fill();",
        # a draw this does not know the bulk form of
        "x = r.Gaus(); total += x; nt->Fill();",
        # a draw given arguments
        "x = r.Integer(3); total += x; nt->Fill();",
        # a member assigned, not a name
        "holder.p = r.Rndm(); total += holder.p; nt->Fill();",
        # the addition adds something other than the field
        "x = r.Rndm(); total += 1; nt->Fill();",
        # the addition draws again rather than adding the field's value
        "x = r.Rndm(); total += r.Rndm(); nt->Fill();",
        # arithmetic assigned into
        "x = r.Rndm(); total -= x; nt->Fill();",
        # a draw asked of something that is not a name
        "x = objs[0].Rndm(); total += x; nt->Fill();",
        # a declaration between the draw and the write
        "x = r.Rndm(); double y = x; total += x; nt->Fill();",
        # an addition into something that is not a name
        "x = r.Rndm(); holder.total += x; nt->Fill();",
    ],
)
def test_a_loop_this_cannot_write_as_arrays_runs_as_the_loop_it_is(body: str) -> None:
    assert "fill_ntuple_bulk" not in written(body, "other.root")


@pytest.mark.parametrize(
    "loop",
    [
        # a range of the whole ntuple rather than of the reader's entries
        "for (auto i : *reader) { running += view(i); }",
        # arithmetic taken away rather than added
        "for (auto i : reader->GetEntryRange()) { running -= view(i); }",
        # two statements
        "for (auto i : reader->GetEntryRange()) { running += view(i); running += 1; }",
        # an assignment rather than an addition
        "for (auto i : reader->GetEntryRange()) { running = view(i); }",
        # something added that is not the view's value
        "for (auto i : reader->GetEntryRange()) { running += view(i) + 1; }",
        # two arguments, so not one value by number
        "for (auto i : reader->GetEntryRange()) { running += view(i, 1); }",
        # an index that is not the loop's element
        "for (auto i : reader->GetEntryRange()) { running += view(i + 1); }",
        # an addition into something that is not a name
        "for (auto i : reader->GetEntryRange()) { holder.running += view(i); }",
        # the loop's element is not what the view is asked at
        "for (auto i : reader->GetEntryRange()) { int k = 0; }",
        # a value read and thrown away, not added to anything
        "for (auto i : reader->GetEntryRange()) { view(i); }",
    ],
)
def test_a_loop_adding_a_column_this_cannot_read_as_one_array_runs_as_the_loop(loop: str) -> None:
    assert "sum_view_entries" not in reading(loop, "other.root")


def test_the_array_written_is_the_loop_written_to_the_last_bit(tmp_path) -> None:
    """Two programs of one shape - one written as arrays, one as the loop - agree bit for bit.

    ``double drawn = r.Rndm(); total += drawn; nt->Fill();`` is the same loop with a fresh
    variable a turn, which is not this shape, so it runs as the loop does; the two totals
    must be the same to the last bit, and the file the array wrote must hold the stream's
    own numbers, entry by entry.
    """
    fused, scalar = str(tmp_path / "fused.root"), str(tmp_path / "scalar.root")
    arrays = run_source(program("x = r.Rndm(); total += x; nt->Fill();", fused), "t.C")
    loop = run_source(program("double drawn = r.Rndm(); total += drawn; nt->Fill();", scalar),
                       "t.C")  # fmt: skip
    assert arrays != 0.0 and arrays == loop
    reader = ROOT.RNTupleReader.Open("nt", fused)
    view = reader.GetView['double']("x")
    draws = ROOT.TRandom3(1)
    assert [view(i) for i in range(reader.GetNEntries())] == [draws.Rndm() for _ in range(1000)]


def test_a_column_read_back_as_arrays_adds_up_as_the_loop_adds(tmp_path) -> None:
    """The reader's two ways of adding a column up - one array, or a value a turn - agree."""
    path = str(tmp_path / "read.root")
    written_total = run_source(program("x = r.Rndm(); total += x; nt->Fill();", path), "t.C")
    entries = "for (auto i : reader->GetEntryRange()) { running += view(i); }"
    arrays = run_source(read_program(entries, path), "t.C")
    loop = run_source(read_program(
        "for (auto i : reader->GetEntryRange()) { double y = view(i); running += y; }", path),
        "t.C")  # fmt: skip
    assert arrays == loop == written_total


def test_a_loop_the_runtime_cannot_bulk_write_runs_and_writes_the_same_file(tmp_path) -> None:
    """A loop that leaves one of a model's fields out is not written as arrays.

    The arrays are every field's, so a model of two fields the loop fills one of is not
    this shape: the loop is the definition, and it fills both - the one it does not
    assign keeping the zero it was declared as - so the values read back are the loop's.
    """
    source = (
        'double t() { RNTupleModel *model = RNTupleModel::Create();'
        ' auto &x = *model->MakeField<double>("x"); auto &y = *model->MakeField<double>("y");'
        f' RNTupleWriteOptions options; auto nt = RNTupleWriter::Recreate(std::move(model),'
        f' "nt", "{tmp_path}/two.root", options); TRandom3 r(1); double total = 0.0;'
        ' for (int i = 0; i < 10; i++) { x = r.Rndm(); total += x; nt->Fill(); }'
        ' return total; }\n'
    )
    text = translate(source, "t.C")
    assert "fill_ntuple_bulk" in text, "the shape is still recognised"
    written_total = run_source(source, "t.C")
    reader = ROOT.RNTupleReader.Open("nt", f"{tmp_path}/two.root")
    #: The loop filled both fields, the second with the zero it was declared as.
    assert [reader.GetView['double']("y")(i) for i in range(10)] == [0.0] * 10
    assert sum(reader.GetView['double']("x")(i) for i in range(10)) == pytest.approx(
        written_total)


def _writer(tmp_path, fields=("x",), name="bulk.root"):
    """A writer of one entry per fill, of ``fields`` (all doubles named as given)."""
    model = ROOT.RNTupleModel.Create()
    held = [model.MakeField['double'](field) for field in fields]
    options = ROOT.RNTupleWriteOptions()
    options.SetCompression(0)
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "nt", f"{tmp_path}/{name}", options)
    return writer, [ItemRef(field, 0) for field in held]


def test_the_bulk_write_refuses_every_writer_it_does_not_know(tmp_path) -> None:
    writer, cells = _writer(tmp_path)
    random = ROOT.TRandom3(1)
    assert fill_ntuple_bulk(writer, 0, random, 'Rndm', tuple(cells), (0.0,)) is None
    assert fill_ntuple_bulk(writer, 2.0, random, 'Rndm', tuple(cells), (0.0,)) is None
    assert fill_ntuple_bulk(writer, 4, random, 'Gaus', tuple(cells), (0.0,)) is None
    assert fill_ntuple_bulk(writer, 4, object(), 'Rndm', tuple(cells), (0.0,)) is None
    assert fill_ntuple_bulk(object(), 4, random, 'Rndm', tuple(cells), (0.0,)) is None
    assert fill_ntuple_bulk(writer, 4, random, 'Rndm', tuple(cells), ()) is None
    #: A cell that is not a field of this writer, and one field claimed twice.
    assert fill_ntuple_bulk(writer, 4, random, 'Rndm', (ItemRef(_writer(tmp_path)[1][0], 0),),
                            (0.0,)) is None  # fmt: skip
    assert fill_ntuple_bulk(writer, 4, random, 'Rndm', tuple(cells) * 2, (0.0, 0.0)) is None
    writer.reset()


def test_a_batch_of_no_entries_writes_nothing(tmp_path) -> None:
    """``extend`` of no entries adds none, as a loop of no turns would not fill."""
    writer, _cells = _writer(tmp_path, name="none.root")
    writer._sink.extend({"x": np.zeros(0)}, 0)
    assert writer.GetNEntries() == 0
    writer.reset()
    assert ROOT.RNTupleReader.Open("nt", f"{tmp_path}/none.root").GetNEntries() == 0


def test_a_field_that_is_not_a_double_is_not_written_as_an_array(tmp_path) -> None:
    model = ROOT.RNTupleModel.Create()
    held = model.MakeField['int']("n")
    options = ROOT.RNTupleWriteOptions()
    writer = ROOT.RNTupleWriter.Recreate(ROOT.std.move(model), "nt", f"{tmp_path}/int.root",
                                        options)  # fmt: skip
    assert fill_ntuple_bulk(writer, 4, ROOT.TRandom3(1), 'Rndm', (ItemRef(held, 0),),
                            (0.0,)) is None  # fmt: skip
    writer.reset()


def test_a_writer_that_is_closed_or_has_no_field_of_the_cell_is_not_written_as_an_array(
    tmp_path,
) -> None:
    writer, cells = _writer(tmp_path)
    writer.reset()
    assert fill_ntuple_bulk(writer, 4, ROOT.TRandom3(1), 'Rndm', tuple(cells), (0.0,)) is None
    other, _ = _writer(tmp_path, fields=("x", "y"), name="two.root")
    assert fill_ntuple_bulk(other, 4, ROOT.TRandom3(1), 'Rndm', tuple(cells[:1]),
                            (0.0,)) is None  # fmt: skip
    other.reset()


def _read_back(tmp_path, count=4, field="x"):
    """A file of ``count`` entries of one double field, and a view of it."""
    writer, _cells = _writer(tmp_path, fields=(field,), name="sum.root")
    writer._fill_bulk({field: np.arange(count, dtype=np.float64) + 0.5}, count)
    writer.reset()
    reader = ROOT.RNTupleReader.Open("nt", f"{tmp_path}/sum.root")
    return reader, reader.GetView['double'](field)


def test_a_column_summed_as_one_array_is_the_loop_sum_and_refuses_what_it_cannot_read(
    tmp_path,
) -> None:
    reader, view = _read_back(tmp_path)
    entries = reader.GetEntryRange()
    assert sum_view_entries(view, entries, 0.0) == pytest.approx(8.0)
    #: Everything the loop would read is summed from the column; anything else is not.
    assert sum_view_entries(object(), entries, 0.0) is None
    assert sum_view_entries(view, list(entries), 0.0) is None
    assert sum_view_entries(view, range(0, 4, 2), 0.0) is None
    assert sum_view_entries(view, range(1, 4), 0.0) is None
    #: An ntuple of nothing has an empty range, which adds up to what was there.
    assert sum_view_entries(*_empty(tmp_path), 2.5) == 2.5


def _empty(tmp_path):
    """A view of an ntuple that was written with no entries at all, and its empty range."""
    writer, _cells = _writer(tmp_path, name="empty.root")
    writer.reset()
    reader = ROOT.RNTupleReader.Open("nt", f"{tmp_path}/empty.root")
    assert reader.GetNEntries() == 0
    return reader.GetView['double']('x'), reader.GetEntryRange()


def test_a_view_that_stores_its_values_or_is_counted_is_not_summed_as_one_array(tmp_path) -> None:
    reader, view = _read_back(tmp_path)
    entries = reader.GetEntryRange()
    #: A view that reads into memory a program lends it stores its values there.
    assert sum_view_entries(reader.GetView['double']('x', object()), entries, 0.0) is None
    owned = reader.GetView['double']('x')
    owned.EmplaceNew()
    assert sum_view_entries(owned, entries, 0.0) is None
    #: A read the metrics count is a read the counters must see one at a time.
    reader.EnableMetrics()
    assert sum_view_entries(view, entries, 0.0) is None


def test_a_view_that_converts_its_values_is_not_summed_as_one_array(tmp_path) -> None:
    writer, _cells = _writer(tmp_path, fields=("x",), name="cast.root")
    writer._fill_bulk({"x": np.arange(4, dtype=np.float64)}, 4)
    writer.reset()
    reader = ROOT.RNTupleReader.Open("nt", f"{tmp_path}/cast.root")
    #: A view of another type hands out a conversion, not the column's own numbers.
    assert sum_view_entries(reader.GetView['float']('x'), reader.GetEntryRange(), 0.0) is None


def test_a_generator_that_draws_the_way_the_base_class_draws_is_written_as_arrays(
    tmp_path,
) -> None:
    """The stream a fused loop draws from is the one ``TRandom``'s own ``RndmArray`` draws:
    a generator that inherits it draws the same numbers, however many classes down it is,
    and one that draws its own way is the loop as written."""
    writer, cells = _writer(tmp_path, name="inherited.root")

    class OnceRemoved(ROOT.TRandom):
        pass

    class TwiceRemoved(OnceRemoved):
        pass

    class DrawsItsOwnWay(OnceRemoved):
        def RndmArray(self, count, array):
            pass

    assert fill_ntuple_bulk(writer, 4, TwiceRemoved(1), 'Rndm', tuple(cells), (0.0,)) is not None
    assert fill_ntuple_bulk(writer, 4, DrawsItsOwnWay(1), 'Rndm', tuple(cells), (0.0,)) is None
    writer.reset()
