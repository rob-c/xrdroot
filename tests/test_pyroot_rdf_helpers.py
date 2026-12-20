"""``ROOT.RDF``'s helpers and the frame's PyROOT pieces the dataframe tutorials reach for.

``MakeTrivialDataFrame`` (df010), ``Not`` and ``PassAsVec`` (df020), a
macro's ``Aggregate`` (df023), ``RNode`` of a node (df025), ``Stats`` that
print as ``TStatistic`` (df031), ``Describe().Print()`` (df033), and
``*result == n`` comparing the value. ROOT 6.40's answers are in each test.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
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
