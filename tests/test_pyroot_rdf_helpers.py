"""``ROOT.RDF``'s helpers and the frame's PyROOT pieces the dataframe tutorials reach for.

``MakeTrivialDataFrame`` (df010), ``Not`` and ``PassAsVec`` (df020), a
macro's ``Aggregate`` (df023), ``RNode`` of a node (df025), ``Stats`` that
print as ``TStatistic`` (df031), ``Describe().Print()`` (df033), and
``*result == n`` comparing the value. ROOT 6.40's answers are in each test.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.rdf.entrywise import overloaded
from xrdroot.rdf.types import Description


def _macros(function: Any) -> Any:
    """``function`` as a macro's translation defines it, which the frame calls per entry."""
    function.__module__ = "__cint__"
    return function


def test_a_trivial_frame_counts_its_entries_in_col0() -> None:
    """``RTrivialDS``: ``col0`` is each entry's number - the odd ones, skipping the even."""
    frame = ROOT.RDF.MakeTrivialDataFrame(5)
    assert frame.AsNumpy(["col0"])["col0"].tolist() == [0, 1, 2, 3, 4]
    assert frame.GetColumnType("col0") == "ULong64_t"
    odd = ROOT.RDF.MakeTrivialDataFrame(6, True)
    assert odd.AsNumpy(["col0"])["col0"].tolist() == [1, 3, 5]


def test_not_negates_a_macros_filter_entry_by_entry_and_a_batch_at_once() -> None:
    frame = ROOT.RDataFrame(4).Define("x", "int(rdfentry_)")
    is_one = _macros(lambda a: a == 1)
    assert frame.Filter(ROOT.RDF.Not(is_one), ["x"]).Count().GetValue() == 3
    batched = ROOT.RDF.Not(lambda x: x > 1)
    assert batched(np.array([0, 2])).tolist() == [True, False]


def test_pass_as_vec_hands_the_values_over_as_one_vector() -> None:
    """``PassAsVec<2, int>(f)``: ``f`` is given ``std::vector<int>{one, two}``."""
    frame = ROOT.RDataFrame(3).Define("one", "1").Define("two", "2")
    check = _macros(lambda v: v.size() == 2 and v[0] == 1 and v[1] == 2)
    passed = ROOT.RDF.PassAsVec[2, "int"](check)
    assert frame.Filter(passed, ["one", "two"]).Count().GetValue() == 3


def test_pass_as_vec_hands_a_function_of_an_rvec_a_collection_to_vectorise() -> None:
    """ROOT hands ``f`` a ``std::vector<T>``, which a function taking an ``RVec<T>`` converts:
    so ``All(v == 1)`` is a value per element and not the vector's one ``==``."""
    frame = ROOT.RDataFrame(3).Define("one", "1").Define("_1", "1")

    def every_one(v: Any) -> Any:
        return v.size() == 2 and ROOT.VecOps.All(v == 1)

    passed = ROOT.RDF.PassAsVec[2, "int"](_macros(every_one))
    assert frame.Filter(passed, ["one", "_1"]).Count().GetValue() == 3


def test_a_captured_value_is_no_column_of_a_defines_function() -> None:
    """A macro's ``Define("x", [r]() mutable { return r.Gaus(); })`` reads no column.

    The translation binds a capture as a parameter with a default, so the frame is told the
    column list - none - rather than left to read one named after the capture.
    """

    def gauss(counter: list[int] = [0]) -> Any:  # noqa: B006 - a capture, bound once
        counter[0] += 1
        return float(counter[0])

    frame = ROOT.RDataFrame(4).Define("x", _macros(gauss))
    assert frame.AsNumpy(["x"])["x"].tolist() == [1.0, 2.0, 3.0, 4.0]
    # the second loop of the same frame runs the same capture on: 5, 6, 7, 8, as ROOT's
    assert frame.Sum("x").GetValue() == 26.0


def test_a_macros_aggregate_folds_entry_by_entry_and_merges_a_vector_of_partials() -> None:
    """df023: the product of 1 to 5, 120, with ``EnableImplicitMT(2)`` in ROOT."""
    frame = ROOT.RDataFrame(5).Define("x", "rdfentry_ + 1.")

    def merger(accumulators: Any) -> None:
        for at in range(1, accumulators.size()):
            accumulators[0] *= accumulators[at]

    folded = frame.Aggregate(_macros(lambda acc, x: acc * x), _macros(merger), "x", 1.0)
    assert folded.GetValue() == 120.0
    plain = frame.Aggregate(lambda acc, x: acc + x.sum(), lambda a, b: a + b, "x", 0.0)
    assert plain.GetValue() == 15.0


def test_a_macros_aggregate_writes_through_the_accumulator_it_is_given() -> None:
    """``[](float &acc, float x) { acc += x; }``: ROOT's accumulator is a reference, so a
    macro's translation writes ``acc.value`` and the total is what that cell holds - with no
    initial value given, ROOT starts the slot at ``U()``, nought.

    ``dataframe_helpers``' own aggregators and ``datasource_ntuple``'s ``Read`` are written
    this way, and an aggregator that returns its total instead is left as it was.
    """
    frame = ROOT.RDataFrame(5).Define("x", "rdfentry_ + 1.")

    def by_reference(acc: Any, x: Any) -> None:
        acc.value = acc.value + x

    def returned(acc: Any, x: Any) -> Any:
        return acc + x

    def merger(a: Any, b: Any) -> Any:
        return a + b

    def both(acc: Any, x: Any) -> Any:
        acc.value = acc.value + x
        return acc.value

    assert frame.Aggregate(_macros(by_reference), _macros(merger), "x").GetValue() == 15.0
    assert frame.Aggregate(_macros(returned), _macros(merger), "x").GetValue() == 15.0
    # an aggregator that writes the cell *and* returns the total is folded the same way
    assert frame.Aggregate(_macros(both), _macros(merger), "x").GetValue() == 15.0
    accumulated = frame.Aggregate(_macros(by_reference), _macros(merger), "x", 10.0)
    assert accumulated.GetValue() == 25.0


def test_an_aggregator_that_only_reads_a_member_called_value_still_adds() -> None:
    """Which aggregators write through their accumulator is read off the names their body
    mentions, so `[](float acc, Row r) { return acc + r.value; }` is folded through a cell
    too - and the cell adds as the number in it does, either side of the ``+``, so the
    aggregator C++ wrote is still the one that runs."""

    class Row:
        def __init__(self, value: float) -> None:
            self.value = value

    frame = ROOT.RDataFrame(3).Define("r", lambda: Row(1.0))

    def after(acc: Any, r: Any) -> Any:
        return acc + r.value

    def before(acc: Any, r: Any) -> Any:
        return r.value + acc

    def merger(a: Any, b: Any) -> Any:
        return a + b

    assert frame.Aggregate(_macros(after), _macros(merger), "r").GetValue() == 3.0
    assert frame.Aggregate(_macros(before), _macros(merger), "r").GetValue() == 3.0


def test_an_rnode_of_a_node_is_that_node() -> None:
    node = ROOT.RDataFrame(8).Filter("rdfentry_ > 3")
    again = ROOT.RDF.RNode(node)
    assert again.Count().GetValue() == 4
    assert again._inner is node._inner


def test_a_result_compares_as_its_value() -> None:
    """``R__ASSERT(*count == n)``: the value compared, as C++ compares what it points at."""
    count = ROOT.RDataFrame(3).Count()
    assert count == 3 and not count != 3
    assert count < 4 and count <= 3 and count > 2 and count >= 3
    with pytest.raises(TypeError):
        hash(count)


def test_stats_print_as_tstatistic_with_its_whole_effective_entries(capsys: Any) -> None:
    """df031: ``Mean = 40.8 +- 12.86``: ROOT's error is over ``(int) W^2/W2``, 22 here."""
    frame = ROOT.RDataFrame(256).Define("v", "rdfentry_").Define("w", "1./(v+1)")
    weighted = frame.Stats("v", "w")
    assert weighted.GetNeff() == 22
    assert weighted.GetMeanErr() == pytest.approx(12.859890995362191, rel=1e-12)
    weighted.Print()
    assert capsys.readouterr().out == (
        " OBJ: TStatistic\t  \t Mean = 40.8 +- 12.86 \t RMS = 60.318 \t Count = 256 \t "
        "Min = 0 \t Max = 255\n"
    )
    assert weighted.GetName() == ""


def test_a_description_prints_itself() -> None:
    described = ROOT.RDataFrame(2).Describe()
    assert isinstance(described, Description)
    assert described.AsString() == str(described)
    assert described.AsString(True) == "Empty dataframe filling 2 rows"
    assert ROOT.RDataFrame(1).Describe().brief == "Empty dataframe filling 1 row"


def test_a_description_print_writes_the_text_and_no_more(capsys: Any) -> None:
    """ROOT's ``Print`` is ``std::cout << AsString()``: the tables end their own last line,
    and the line about the data alone is written with no end to it."""
    described = ROOT.RDataFrame(2).Describe()
    described.Print()
    assert capsys.readouterr().out == str(described)
    assert str(described).endswith("------  ----    ------\n")
    described.Print(shortFormat=True)
    assert capsys.readouterr().out == "Empty dataframe filling 2 rows"


def test_get_class_names_an_objects_class() -> None:
    """df001: ``ROOT::GetClass(b1Vec.GetPtr())->GetName()`` is ``vector<double>``."""
    taken = ROOT.RDataFrame(2).Define("x", "1.0").Take("x").GetValue()
    assert ROOT.GetClass(taken).GetName() == "vector<double>"
    assert ROOT.GetClass(taken.data()).GetName() == "vector<double>"  # an array is one too
    assert ROOT.GetClass(ROOT.TH1D("gc", "", 1, 0, 1)).GetName() == "TH1D"
    assert ROOT.GetClass(ROOT.std.vector["int"]()).GetName() == "vector<int>"
    assert repr(ROOT.GetClass(ROOT.std.vector["int"]())) == "<TClass vector<int>>"
    with pytest.raises(TypeError, match="no dictionary"):
        ROOT.GetClass(object())


def test_a_macros_vector_merger_is_given_the_partials_two_at_a_time() -> None:
    """Batches merged in turn: ``merger({a, b})`` leaves the answer in the first."""
    from xrdroot.pyroot.rdf.entrywise import _vector_merger

    def merger(accumulators: Any) -> None:
        accumulators[0] += accumulators[1]

    assert _vector_merger(merger)(1.5, 2.0) == 3.5
    assert _vector_merger(merger)(1, 2) == 3


def test_an_overloaded_function_is_the_one_for_its_columns_types() -> None:
    """``myfun(ULong64_t)`` for the entry number, as PyROOT picks it, though both take a Python
    ``int``, and by how many it reads; none of a type no parameter is, which ROOT refuses."""
    ROOT.gInterpreter.Declare(
        "bool over_f(ULong64_t l) { return l == 0; }\n"
        "bool over_f(const int &l) { return true; }\n"
        "bool over_f(int l, int m) { return l + m == 2; }\n"
        "bool over_f(const ROOT::RVec<int> &v) { return v.size() == 2; }\n"
    )
    frame = ROOT.RDataFrame(5).Define("x", "int(rdfentry_)").Define("s", "short(rdfentry_)")
    counts = [frame.Filter(ROOT.over_f, reads).Count().GetValue()
              for reads in (["rdfentry_"], ["x"], ["x", "x"])]  # fmt: skip
    assert counts == [1, 5, 1]
    with pytest.raises(ValueError, match="No matching overload found for types"):
        frame.Filter(ROOT.over_f, ["s"])
    held = frame.Define("v", "ROOT::RVec<int>(x, 1)")
    assert held.Filter(ROOT.over_f, ["v"]).Count().GetValue() == 1
    vectors = SimpleNamespace(GetColumnType=lambda column: "ROOT::VecOps::RVec<int>")
    given = [ROOT.over_f, ["v"]]  # ``ROOT::RVec<int>`` by its other name: the values' to choose
    assert overloaded("Filter", vectors, given) is given


def test_a_functor_is_defined_by_what_it_returns() -> None:
    """``Define("c", Functor())``: an object called as a function has no code of its own to read
    the type it returns out of, so the column has the type of its values."""

    ROOT.gInterpreter.Declare(
        "struct CountsUp { int n = 0; int operator()() { return n += 2; } };\n"
        "struct Doubles { int operator()(int x) { return 2 * x; } };\n"
    )
    frame = ROOT.RDataFrame(3).Define("c", ROOT.CountsUp()).Define("x", "int(rdfentry_)")
    frame = frame.Define("d", ROOT.Doubles(), ["x"])
    assert [list(column) for column in frame.AsNumpy(["c", "d"]).values()] == [[2, 4, 6], [0, 2, 4]]


def test_a_vector_merger_holds_the_class_its_partials_are() -> None:
    """``std::vector<U>`` is made of the class ``U`` is, not of a Python class object: a
    translation's own record is the class it declared, and a ROOT class of this kit's is
    named by the C++ name the object carries - which is what a container of one is typed by.
    """
    from xrdroot.pyroot.rdf.entrywise import _element_of, _vector_merger

    class Translated:
        _cxx_layout_ = ("Translated", (), ())

    assert _element_of(Translated()) is Translated
    assert _element_of(ROOT.TGraph()) == "TGraph"

    def merger(accumulators: Any) -> None:
        accumulators[0].SetPoint(0, 0.0, float(accumulators[1].GetN()))

    second = ROOT.TGraph()
    second.SetPoint(0, 1.0, 2.0)
    merged = _vector_merger(merger)(ROOT.TGraph(), second)
    assert merged.GetN() == 1


def test_an_aggregators_start_is_the_default_of_the_type_it_declares() -> None:
    """``Aggregate(f, …, column)`` starts every slot's accumulator at ``U()``, the default
    value of ``f``'s first parameter type - which a translated lambda keeps as
    ``__cpp_parameters__``. ``dataframe_simple.AggregateGraph``'s ``[](TGraph &g, double x)``
    therefore begins at a ``TGraph``, and an aggregator of numbers at nought.
    """
    from xrdroot.pyroot.rdf.frame import _accumulator_start

    def aggregator(*parameters: Any) -> Any:
        return None

    assert _accumulator_start(aggregator) == 0
    aggregator.__cpp_parameters__ = ()
    assert _accumulator_start(aggregator) == 0

    for declared, start in (
        (("int",), 0),
        (("double",), 0.0),
        (("bool",), False),
        (("std::string",), ""),
        (("std::vector<float>", "int"), []),
        # a name this kit has no class for is no default value: the nought, as before
        (("NonesuchClass&",), 0),
        (("ROOT::Math::PtEtaPhiMVector",), 0),
    ):
        aggregator.__cpp_parameters__ = declared
        start_of = _accumulator_start(aggregator)
        assert start_of == start, (declared, start_of)

    aggregator.__cpp_parameters__ = ("const TGraph &", "double")
    assert isinstance(_accumulator_start(aggregator), ROOT.TGraph)


def test_an_aggregator_that_fills_a_graph_begins_at_a_graph() -> None:
    """The whole of ``dataframe_simple.AggregateGraph``'s Seq run: ``[](TGraph &g, double x)
    { g.SetPoint(g.GetN(), x, x * x); }`` is void, so the graph it writes through is the
    accumulator of the entry after it and the answer of the aggregation.
    """
    frame = ROOT.RDataFrame(4).Define("x", "rdfentry_ + 1.")

    def fill(graph: Any, x: Any) -> None:
        graph.SetPoint(graph.GetN(), x, x * x)

    fill.__cpp_parameters__ = ("TGraph&", "double")

    def merger(accumulators: Any) -> None:
        accumulators[0].SetPoint(0, 0.0, float(accumulators[1].GetN()))

    graph = frame.Aggregate(_macros(fill), _macros(merger), "x").GetValue()
    assert graph.GetN() == 4
    assert graph.GetPointY(3) == 16.0


def test_a_columns_type_is_read_off_the_value_a_translation_builds() -> None:
    """``dataframe_interface.GetColumnType``: "[]() { return std::vector<int>{}; }" is an
    ``int`` column of a ``vector``, and a translation writes the construction rather than a
    literal - ``ROOT.std.vector['int']([])`` - whose type the constant alone does not say.
    ``1.f`` likewise is ``f32(1.0)``, a ``float``, where the constant is a ``double``.
    """
    from xrdroot.pycint.runtime import f32
    from xrdroot.pyroot.rdf.entrywise import _inferred_return_type

    assert _inferred_return_type(lambda: ROOT.std.vector["int"]([])) == "vector<int>"
    assert _inferred_return_type(lambda: f32(1.0)) == "float"
    assert _inferred_return_type(lambda: ROOT.RVecI([-1, 2])) == "ROOT::VecOps::RVec<int>"
    # an ``RVec`` of ``RVec``s: the alias is what the inner collection stands for
    assert _inferred_return_type(lambda: ROOT.RVec["ROOT::RVecF"]([1.0])) == (
        "ROOT::VecOps::RVec<ROOT::VecOps::RVec<float>>"
    )
    # a class of the program's own, which no table of ROOT's names
    assert _inferred_return_type(lambda: ROOT.RVec["Jet"]([])) == "ROOT::VecOps::RVec<Jet>"
    # a statement that builds nothing a name says is no declaration
    assert _inferred_return_type(lambda x: x) is None
    assert _inferred_return_type(lambda: 1) == "int"


def test_a_carried_type_is_spelt_as_root_demangles_it() -> None:
    """``dataframe_interface.GetColumnType``: a ``Define`` of
    ``[]() { return std::vector<int>{}; }``
    is ``vector<int>`` to ROOT, not the ``std::vector<int>`` the source wrote, because ROOT names
    a jitted column's type with ``TClassEdit::ShortType`` - ``std::`` dropped and a standard
    template's defaults gone, measured on the 6.40 oracle: ``vector<string>``, ``array<int,6>``,
    ``string``, and ``ROOT::VecOps::RVec<float>`` untouched.
    """
    frame = ROOT.RDataFrame(1)

    def vectors() -> Any:
        return ROOT.std.vector["int"]([])

    vectors.__cxx_returns__ = "std::vector<int>"  # what a translation writes beside it
    told = frame.Define("vi", _macros(vectors))
    assert told.GetColumnType("vi") == "vector<int>"

    def texts() -> Any:
        return ROOT.std.vector["std::string"]([])

    texts.__cxx_returns__ = "std::vector<std::string>"
    assert told.Define("vs", _macros(texts)).GetColumnType("vs") == "vector<string>"
    frame.close()


def test_a_cache_keeps_the_type_its_template_argument_names() -> None:
    """``Cache<int>({"x"})``: ROOT reads each cached column's type off the template argument,
    and the column's values alone answer ``double`` for an integer one."""
    frame = ROOT.RDataFrame(10).Define("x", "rdfentry_")
    assert frame.GetColumnType("x") == "ULong64_t"
    cached = frame.Cache["int"](["x"])
    assert cached.GetColumnType("x") == "int"
    assert cached.Sum("x").GetValue() == 45
    cached.close()
    # no template argument: a column keeps the type it had
    assert frame.Cache(["x"]).GetColumnType("x") == "ULong64_t"
    frame.close()


class _ProgramType:
    """A struct the program's own source declared, which no dictionary describes - ROOT's
    ``TypeUnknownToInterpreter`` test declares one inside its body, and a macro's own class
    is the same to the interpreter."""

    _cxx_layout_ = ("_ProgramType", (), (("a", "double", "", ()),))
    _cxx_decl_ = ("some_program.cxx", 7, "struct")

    def __init__(self, a: float = 0.0) -> None:
        self.a = a


def test_a_column_no_dictionary_describes_is_refused_as_root_refuses_it(tmp_path: Any) -> None:
    """ROOT jits every ``Define``, so a column of a class its source declared has no
    ``TClass``: a ``Snapshot`` cannot write it and a string expression cannot take it as a
    parameter, and ROOT says so in the two ``std::runtime_error`` sentences of
    ``RInterface.hxx`` and ``RDFInterfaceUtils.cxx`` - the type spelt with the ``()`` of the
    call a class inside a body was made by."""
    def outer() -> Any:  # a class inside a body: ROOT writes `outer()::Local`
        class Local:
            _cxx_layout_ = ("Local", (), (("a", "double", "", ()),))
            _cxx_decl_ = ("some_program.cxx", 9, "struct")

            def __init__(self, a: float = 0.0) -> None:
                self.a = a

        return lambda: Local(1.0)

    frame = ROOT.RDataFrame(1).Define("res", outer()).Define("own", lambda: _ProgramType())
    symbol = "test_a_column_no_dictionary_describes_is_refused_as_root_refuses_it()::"
    with pytest.raises(RuntimeError) as refusal:
        frame.Snapshot("t", str(tmp_path / "written.root"))
    assert str(refusal.value) == (
        'No runtime type information is available for column "res" with type name '
        f'"{symbol}outer()::Local". Thus, it cannot be written to disk with Snapshot. Make '
        "sure to generate and load ROOT dictionaries for the type of this column."
    )
    with pytest.raises(RuntimeError) as defined:
        frame.Define("res2", "res")
    assert str(defined.value) == (
        'The type of custom column "res" '
        f'({symbol}outer()::Local) is not known to the interpreter, but a '
        "just-in-time-compiled Define call requires this column. Make sure to create and load "
        "ROOT dictionaries for this column's class."
    )
    with pytest.raises(RuntimeError, match="just-in-time-compiled Filter call"):
        frame.Filter("res; return true;")
    # a column of a class a header declares is one a dictionary describes: it is written
    written = frame.Define("fine", "1.").Snapshot("t", str(tmp_path / "fine.root"), ["fine"])
    assert written.Count().GetValue() == 1
    assert not written.__class__.__name__.startswith("_")  # a result a macro triggers itself
    frame.close()


def test_the_class_a_function_makes_is_read_off_its_body() -> None:
    """What the "no dictionary" refusals ask of a ``Define``'s function: the class its body
    makes, whichever way the translation could see it - a global, a cell it closes over, or
    one the frame's own counting wrapper closed over."""
    import functools

    from xrdroot.pycint.runtime import f32
    from xrdroot.pyroot.rdf.entrywise import made_class

    def global_made() -> Any:
        return _ProgramType()

    def outer() -> Any:
        class Inner:
            _cxx_layout_ = ("Inner", (), ())
            _cxx_decl_ = ("some_program.cxx", 3, "struct")

        return lambda: Inner()

    def two_cells() -> Any:
        first, second = 1, _ProgramType

        def reading() -> Any:
            return second(first)

        return reading

    assert made_class(global_made) is _ProgramType
    closed = outer()
    assert made_class(closed).__name__ == "Inner"
    # the class is the second of the body's cells, not the first
    assert made_class(two_cells()) is _ProgramType
    assert made_class(functools.wraps(global_made)(lambda: global_made())) is _ProgramType
    # a body that calls no class - a width conversion, a plain function, a constant - makes
    # no class of its own, and a callable that is no function has no body to read
    assert made_class(lambda: f32(1.0)) is None
    assert made_class(lambda: len([])) is None
    assert made_class(lambda: 1) is None
    assert made_class(_Callable()) is None
    assert made_class(_unfilled_cell_function()) is None


class _Callable:
    """A callable that is no bytecode function: a translated ``operator()`` object."""

    def __call__(self) -> Any:
        return _ProgramType()


def _unfilled_cell_function() -> Any:
    """A function that calls a cell nothing has filled yet: the class is a free variable."""
    import types

    def outer() -> Any:
        hidden = _ProgramType  # a local of this function, so the cell below stands for it

        def reading() -> Any:
            return hidden()

        return reading

    reading = outer()
    assert reading.__code__.co_freevars == ("hidden",)
    return types.FunctionType(
        reading.__code__, reading.__globals__, closure=(types.CellType(),)
    )  # fmt: skip


def test_a_name_asked_of_a_file_this_reader_cannot_list_is_the_readers_own_failure(
    tmp_path: Any,
) -> None:
    """A file that is no ROOT file at all says nothing of what it holds, so ROOT's own failure
    for the name - which is what the reader met - is the evidence it is reported on."""
    from xrdroot.pyroot.rdf.frame import _holds, _no_dataset

    not_root = tmp_path / "not_root.root"
    not_root.write_bytes(b"this is not a ROOT file at all")
    assert _holds(str(not_root), "t") is None
    assert str(_no_dataset("t", [str(not_root)], KeyError("t"))) == (
        f'RDataFrame: cannot find dataset "t" in file "{not_root}".'
    )
    assert str(_no_dataset("t", str(not_root), AttributeError("x"))) == (
        f'RDataFrame: unsupported data format for dataset "t" in file "{not_root}".'
    )
    # a file this reader can list: the file itself says whether it holds the name
    held = tmp_path / "held.root"
    ROOT.RDataFrame(2).Define("x", "1.").Snapshot("t", str(held), ["x"]).GetValue()
    assert _holds(str(held), "t") is True
    assert _holds(str(held), "absent") is False
    assert str(_no_dataset("absent", str(held), KeyError("absent"))) == (
        f'RDataFrame: cannot find dataset "absent" in file "{held}".'
    )
    assert str(_no_dataset("t", str(held), AttributeError("read"))) == (
        f'RDataFrame: unsupported data format for dataset "t" in file "{held}".'
    )


def test_only_a_class_the_programs_source_declared_is_one_no_dictionary_describes() -> None:
    """A class a header declares is one a dictionary was built for, and a column whose function
    makes no class at all is of no class to refuse: only a source's own class has no ``TClass``."""
    from xrdroot.pyroot.rdf.frame import _undictionaried

    class FromHeader:
        _cxx_layout_ = ("FromHeader", (), ())
        _cxx_decl_ = ("TwoFloats.h", 3, "class")

    class NoPlace:
        """A class of no declaration at all, as a PyROOT script's own class is."""

        _cxx_layout_ = ("NoPlace", (), ())

    frame = ROOT.RDataFrame(1).Define("h", lambda: FromHeader()).Define("n", lambda: NoPlace())
    inner = frame._inner
    assert _undictionaried(inner, "h") is None
    assert _undictionaried(inner, "n") is None
    assert _undictionaried(inner, "rdfentry_") is None  # a column that is no Define at all
    numeric = frame.Define("one", lambda: 1)._inner
    assert _undictionaried(numeric, "one") is None  # a Define that makes no class
    frame.close()
