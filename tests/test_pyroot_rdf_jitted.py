"""A frame's string that is more C++ than an expression, translated and called once per entry."""

from __future__ import annotations

import numpy as np
import pytest

import xrdroot.pyroot as ROOT
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.rdf import jitted
from xrdroot.pyroot.rdf.entrywise import entrywise


def _frame():
    return ROOT.RDF.FromNumpy({"x": np.arange(4.0), "n": np.arange(4, dtype=np.int32)})


def test_a_string_calling_groots_generator_draws_once_per_entry_in_order() -> None:
    ROOT.gRandom.SetSeed(5)
    drawn = _frame().Define("g", "gRandom->Gaus(x, 1)").AsNumpy(["g"])["g"]
    ROOT.gRandom.SetSeed(5)
    assert drawn.tolist() == [ROOT.gRandom.Gaus(x, 1) for x in range(4)]
    ROOT.gRandom.SetSeed(5)
    alone = _frame().Define("u", "gRandom->Uniform(0, 16)").AsNumpy(["u"])["u"]
    ROOT.gRandom.SetSeed(5)
    assert alone.tolist() == [ROOT.gRandom.Uniform(0, 16) for _ in range(4)]


def test_statements_ending_in_a_return_are_a_functions_body() -> None:
    frame = _frame().Define("y", "auto twice = 2 * x; return twice + n;")
    assert frame.AsNumpy(["y"])["y"].tolist() == [0.0, 3.0, 6.0, 9.0]
    redefined = frame.Redefine("y", "return 1./(x+1)")
    assert redefined.AsNumpy(["y"])["y"].tolist() == [1.0, 0.5, 1 / 3, 0.25]
    kept = frame.Filter("int k = n; return k % 2 == 0;", "even")
    assert kept.Count().GetValue() == 2 and kept.GetFilterNames() == ["even"]
    assert frame.Filter("return x > 1.5").Count().GetValue() == 2


def test_a_string_neither_way_can_run_is_refused_with_both_reasons() -> None:
    with pytest.raises(UnsupportedFeatureError, match="as a C\\+\\+ function of its columns it"):
        _frame().Define("bad", "x +* ;")


def test_a_frames_own_error_is_raised_as_it_is() -> None:
    with pytest.raises(Exception, match="x"):
        _frame().Define("x", "1")  # a column of that name is there: no translation helps


def test_only_a_strings_refusal_by_the_evaluator_is_retried() -> None:
    frame = ROOT.RDF.FromNumpy({"x": np.arange(2.0)})._inner
    refusal = UnsupportedFeatureError("no")
    assert jitted.retried("Display", frame, ["x"], refusal) is None
    assert jitted.retried("Define", frame, ["y", len], refusal) is None
    assert jitted.retried("Define", frame, ["y"], refusal) is None
    assert jitted.retried("Define", frame, ["y", "x"], KeyError("x")) is None
    assert jitted._body("x") == "return x;" and jitted._body("{ return x; }") == "{ return x; }"


def test_a_function_of_code_giving_ragged_collections_makes_a_column_of_objects() -> None:
    from xrdroot.pyroot.rdf.entrywise import _column

    ragged = [[[1], [2, 3]], [[4]]]
    assert _column(ragged) is ragged


def test_strings_that_draw_take_turns_for_each_entry_whatever_columns_they_read() -> None:
    """As many numbers as another column drew, then one more: entry by entry from one
    generator, as ROOT 6.40.04 drew them from seed 4357."""
    fill = (
        "ROOT::RVecD {0}(len); std::transform({0}.begin(), {0}.end(), {0}.begin(), "
        "[](double){{ return gRandom->Uniform(-1.0, 1.0); }}); return {0};"
    )
    ROOT.gRandom.SetSeed(4357)
    frame = ROOT.RDataFrame(4).Define("len", "gRandom->Uniform(0, 4)")
    frame = frame.Define("x", fill.format("x")).Define("r", "x * x")
    frame = frame.Define("y", fill.format("y")).Define("last", "len / 2 + gRandom->Rndm()")
    found = frame.AsNumpy(["len", "x", "r", "y", "last"])
    ROOT.gRandom.SetSeed(4357)
    draw = ROOT.gRandom.Uniform
    for at in range(4):
        length = draw(0, 4)
        assert found["len"][at] == length
        x = [draw(-1, 1) for _ in range(int(length))]
        assert list(found["x"][at]) == x and list(found["r"][at]) == [v * v for v in x]
        assert list(found["y"][at]) == [draw(-1, 1) for _ in range(int(length))]
        assert found["last"][at] == length / 2 + ROOT.gRandom.Rndm()


def test_a_function_of_no_columns_for_each_entry_takes_its_turn_too() -> None:
    """One that is counted by the entry number, which it is not given."""
    calls: list[int] = []
    batch = entrywise(lambda: len(calls) or calls.append(1) or 0, counted=True)
    call, rows, column = batch._rdf_by_entry
    assert column([call(entry) for entry in rows(np.arange(3))]).tolist() == [0, 1, 1]


def test_columns_drawn_from_the_generator_take_its_numbers_in_the_order_root_asks() -> None:
    """df016_vecOps.py in short, against ROOT 6.40.04: ``r`` names ``x`` first and has ``y`` made
    first, so ``y`` is given the first numbers, and the two means are not each other's."""
    ROOT.gRandom.SetSeed(4357)
    points = (
        "ROOT::RVecD v(len); std::transform(v.begin(), v.end(), v.begin(), "
        "[](double){return gRandom->Uniform(-1.0, 1.0);}); return v;"
    )
    frame = (
        ROOT.RDataFrame(64)
        .Define("len", "gRandom->Uniform(0, 16)")
        .Define("x", points)
        .Define("y", points)
        .Define("r", "sqrt(x*x + y*y)")
        .Define("ring", "r > .5 && r < 1 && x*y < 0")
        .Define("yRing", "y[ring]")
        .Define("xRing", "x[ring]")
    )
    model = ("ring", "", 64, -1.1, 1.1, 64, -1.1, 1.1)
    ring = frame.Histo2D(model, "xRing", "yRing").GetValue()
    assert ring.GetEntries() == 144
    assert [ring.GetMean(1), ring.GetMean(2)] == pytest.approx(
        [-0.00893040202532, -0.0665941479739], rel=1e-11
    )


def test_a_body_ending_in_a_cpp_comment_keeps_the_semicolon_on_its_own_line() -> None:
    """ROOT compiles the body with the closing brace on a line of its own, so a ``//``
    comment at the end of a string takes only the rest of that line."""
    assert jitted._body("4.0 // with a comment") == "return 4.0 // with a comment\n;"
    assert jitted._body("return v; // also with comment") == "return v; // also with comment\n;"
    frame = _frame().Define("y", "4.0 // with a comment").Define("z", "return x; // and this")
    assert frame.AsNumpy(["y", "z"])["y"].tolist() == [4.0] * 4
    assert frame.AsNumpy(["y", "z"])["z"].tolist() == [0.0, 1.0, 2.0, 3.0]


def test_a_string_that_assigns_to_a_column_is_refused_as_root_refuses_it() -> None:
    """ROOT compiles the string as a function of its columns, each a ``T const &``: an
    assignment to one does not compile, and the just-in-time compilation's failure is a
    ``std::runtime_error`` whose sentence says so."""
    with pytest.raises(RuntimeError, match="just-in-time compilation"):
        _frame().Filter("x = 42")
    # a declaration of a local that is no column is what ROOT compiles happily
    assert _frame().Filter("bool out = x > 1.5; return out;").Count().GetValue() == 2


def test_a_column_of_a_sole_call_is_of_the_type_the_call_answers_with() -> None:
    """``auto`` is deduced from the return in C++: a frame's string that only hands back one
    call to a function a script declared is a column of that function's own type - an
    ``int`` helper makes an integer column, which an indexing expression accepts, where the
    values alone tell a probe nothing, an empty batch having none of them."""
    ROOT.gInterpreter.Declare("int WhereItIs() { return 0; }")
    frame = _frame().Define("at", "WhereItIs()").Define("v", "ROOT::RVecI{1, 2, 3}")
    assert frame.GetColumnType("at") == "int"
    assert frame.Filter("v[at] == 1").Count().GetValue() == 4
    alone, _columns = jitted.jitted(frame._inner, "ROOT::Math::Pi()")
    assert getattr(alone, "_rdf_return_type", None) is None  # nothing the namespace types
    macro, _columns = jitted.jitted(frame._inner, "#define SQ(x) ((x)*(x))\nreturn SQ(x);")
    assert getattr(macro, "_rdf_return_type", None) is None  # a macro's body parses as none


def test_a_probe_of_no_entries_keeps_a_defined_column_to_its_declared_type() -> None:
    """``GetColumnType`` reads a batch of no entries to type a column by: a column defined
    from a declared ``int`` helper stays an integer there, and the expression indexing a
    collection by it types - as ROOT's compilation has it - rather than every answer of no
    values reading as ``double``, which the indexing then refuses."""
    ROOT.gInterpreter.Declare("int FirstOf(const ROOT::RVecI &v) { return 0; }")
    frame = ROOT.RDF.FromNumpy({"v": np.array([[1, 2], [3, 4]], dtype=np.int32)})
    made = frame.Define("at", "FirstOf(v)").Define("picked", "v[at]")
    assert made.GetColumnType("at") == "int"
    assert made.GetColumnType("picked") == "int"
    assert made.AsNumpy(["picked"])["picked"].tolist() == [1, 3]
