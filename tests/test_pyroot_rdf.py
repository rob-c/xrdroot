"""``ROOT.RDataFrame``, ``ROOT.RDF``, ``ROOT.RVec`` and ``ROOT.VecOps`` as PyROOT scripts use them.

The frame is xrdroot's; what is checked here is the PyROOT side of it - a
frame made from a ``TTree`` of :mod:`xrdroot.pyroot.trees` or a dict of
arrays, results handed back through ``core``'s wrapper, ``AsNumpy`` giving
its dict at once with an ``RVec`` per entry of a collection - and that
``VecOps`` of one ``RVec`` gives what the batched functions give.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot import cint
from xrdroot.pyroot.rdf import jitted
from xrdroot.pyroot.rdf.entrywise import entrywise
from xrdroot.pyroot.rdf.frame import RResultPtr
from xrdroot.pyroot.trees import hooks


def _frame():
    return ROOT.RDF.FromNumpy({"x": np.arange(10.0), "n": np.arange(10, dtype=np.int32)})


def test_a_display_prints_every_column_by_name_with_roots_digits(capsys):
    x = np.array([1, 2, 3], dtype=np.int32)
    y = np.array([4, 5, 6], dtype=np.float64)
    ROOT.RDF.FromNumpy({"x": x, "y": y}).Define("z", "x + y").Display().Print()
    # What df032_RDFFromNumpy.py prints under ROOT 6.40, trailing blanks and all.
    assert capsys.readouterr().out == (
        "+-----+---+----------+----------+\n"
        "| Row | x | y        | z        | \n"
        "+-----+---+----------+----------+\n"
        "| 0   | 1 | 4.000000 | 5.000000 | \n"
        "+-----+---+----------+----------+\n"
        "| 1   | 2 | 5.000000 | 7.000000 | \n"
        "+-----+---+----------+----------+\n"
        "| 2   | 3 | 6.000000 | 9.000000 | \n"
        "+-----+---+----------+----------+\n"
    )


def test_a_vector_of_result_pointers_holds_the_results_assigned_to_it():
    """``std::vector<ROOT::RDF::RResultPtr<double>> vals(64)``, as ROOT's test of frames run
    side by side makes one: null pointers, each then assigned a booked result."""
    results = ROOT.std.vector["ROOT::RDF::RResultPtr<double>"](3)
    assert [(bool(each), each.IsReady()) for each in results] == [(False, False)] * 3
    with pytest.raises(RuntimeError, match="Trying to access the contents of a null RResultPtr"):
        results[0].GetValue()
    booked = _frame().Mean("x")
    results[1] = booked
    assert results[1] is booked  # a copy of the pointer, which is the one result
    assert (bool(booked), booked.IsReady()) == (True, False)
    assert (results[1].GetValue(), booked.IsReady()) == (4.5, True)
    assert ROOT.RDF.RResultPtr["double"] is ROOT.RDF.RResultPtr


def test_a_result_pointer_hands_out_the_one_object_every_time_it_is_asked():
    """ROOT's pointer is at one object: what a program changes through it stays changed,
    whether the object is a histogram, a graph or the vector ``Take`` gives."""
    frame = _frame()
    histogram = frame.Histo1D(("h", "h", 4, 0.0, 10.0), "x")
    histogram.SetName("renamed")
    assert histogram.GetValue() is histogram.GetValue() and histogram.GetName() == "renamed"
    graph = frame.Graph("x", "x")
    graph.SetName("drawn")
    assert graph.GetValue() is graph.GetPtr() and graph.GetName() == "drawn"
    taken = frame.Take["double"]("x")
    taken.push_back(99.0)
    assert (taken.size(), taken.back()) == (11, 99.0)


def test_a_display_quotes_strings_and_spells_booleans_as_cpp_does():
    words = np.array(["hi", "yo"])
    df = ROOT.RDF.FromNumpy({"s": words, "b": np.array([True, False]), "f": np.array([1e20, 0])})
    shown = df.Display(["s", "b", "f"], 1).AsString()
    # ROOT's box for std::string, bool and a double of 1e20.
    assert shown.splitlines()[3] == '| 0   | "hi" | true | 100000000000000000000.000000 | '
    assert df.Display(["b"], 2).AsString().splitlines()[5] == "| 1   | false | "
    raw = xrdroot.rdf.Display({"c": np.array([b"ab"])}, 1, 10).AsString()
    assert raw.splitlines()[3] == '| 0   | "ab" | '


def test_a_frame_of_numpy_arrays_defines_filters_and_books_as_root_does():
    df = _frame()
    selected = df.Define("z", "x * n").Filter("z > 10", "big")
    h = selected.Histo1D(ROOT.RDF.TH1DModel("h", "z", 10, 0.0, 100.0), "z")
    count = selected.Count()
    assert isinstance(count, RResultPtr) and not count.IsReady()
    assert count.GetValue() == 6 and int(count) == 6 and float(count) == 6.0
    assert count.IsReady() and str(count) == "6" and "Result" in repr(count)
    assert h.GetValue().GetName() == "h" and h.GetPtr().GetEntries() == 6 and h.GetEntries() == 6
    assert ROOT.RDF.MakeNumpyDataFrame({"a": np.ones(3)}).Count().GetValue() == 3
    assert "RNode" in repr(selected) and selected.GetFilterNames() == ["big"]
    with pytest.raises(AttributeError):
        count._hidden  # noqa: B018
    with pytest.raises(AttributeError):
        df._hidden  # noqa: B018


def test_results_are_handed_back_through_the_wrapper_core_installs(monkeypatch):
    monkeypatch.setattr(hooks, "wrap", lambda obj: ("wrapped", obj))
    assert _frame().Count().GetValue() == ("wrapped", 10)
    taken = _frame().Take("x")
    assert len(taken) == 2 and taken[0] == "wrapped" and next(iter(taken)) == "wrapped"


def test_as_numpy_gives_its_columns_at_once_with_an_rvec_per_collection():
    t = ROOT.TTree("t", "")
    v = ROOT.std.vector["float"]()
    t.Branch("v", v)
    for i in range(3):
        v.assign(range(i))
        t.Fill()
    got = ROOT.RDataFrame(t).Define("s", "Sum(v)").AsNumpy(ROOT.std.vector["string"](["s", "v"]))
    assert got["s"].tolist() == [0.0, 0.0, 1.0] and got["v"].dtype == object
    assert (type(got["v"][2]), list(got["v"][2])) == (np.ndarray, [0.0, 1.0])
    assert list(_frame().AsNumpy(["x"], exclude=None)) == ["x"]


def test_a_frame_is_made_from_a_file_empty_entries_and_run_together(tmp_path):
    path = tmp_path / "rdf.root"
    with xrdroot.create(str(path)) as f:
        f["events"] = {"pt": np.arange(5.0)}
    df = ROOT.RDataFrame("events", str(path))
    means = df.Mean("pt")
    empty = ROOT.RDataFrame(4).Define("one", "1")
    total = empty.Sum("one")
    assert ROOT.RDF.RunGraphs([means, total]) == 2
    assert means.GetValue() == 2.0 and total.GetValue() == 4
    assert df.GetColumnNames() == ["pt"] and df.GetNSlots() >= 1
    # ROOT's ``Snapshot`` is an ``RResultPtr<RInterface<RLoopManager>>``: the frame it wrote
    # is what the pointer is at, and the write has already run by the time it is asked for.
    written = df.Snapshot("copy", str(tmp_path / "copy.root")).GetValue()
    assert isinstance(written, ROOT.RDataFrame) and written.Count().GetValue() == 5
    lazy = df.Snapshot("again", str(tmp_path / "again.root"), lazy=True)
    assert isinstance(lazy, RResultPtr) and lazy.GetValue().Count().GetValue() == 5
    written.close()
    lazy.GetValue().close()
    df.close()


def test_a_cxx_string_given_for_a_frames_file_is_one_name_and_not_its_letters(tmp_path):
    """``ROOT::RDataFrame df{name, files[0]}``, as ROOT's unified-constructor test makes a
    frame: an element of a ``std::vector<std::string>`` is a ``std::string``."""
    from xrdroot.cppstd.containers import std

    path = tmp_path / "data.root"
    with xrdroot.create(path) as out:
        out["tree"] = {"pt": np.asarray([22.0], dtype=np.float32)}
    frame = ROOT.RDataFrame(std.string("tree"), std.string(str(path)))
    assert list(frame.Take["float"](std.string("pt")).GetValue()) == [22.0]
    frame.close()


def test_rdf_models_are_the_tuples_xrdroot_books_from_and_the_rest_is_refused():
    assert ROOT.RDF.TH2DModel("h", "", 2, 0, 1, np.array([0.0, 1.0])) == ("h", "", 2, 0, 1, [0, 1])
    assert ROOT.RDF.TProfile1DModel("p", "", 2, 0.0, 1.0) == ("p", "", 2, 0.0, 1.0)
    assert ROOT.RDF.RNode is ROOT.RDataFrame and repr(ROOT.RDF) == "<namespace ROOT::RDF>"
    with pytest.raises(AttributeError, match=r"ROOT has RDF\.RCutFlowReport; xrdroot"):
        ROOT.RDF.RCutFlowReport  # noqa: B018
    ROOT.EnableImplicitMT(2)
    assert ROOT.IsImplicitMTEnabled() and ROOT.GetThreadPoolSize() == 2
    ROOT.DisableImplicitMT()
    assert not ROOT.IsImplicitMTEnabled()


def test_an_rvec_is_a_vector_that_does_numpy_arithmetic_and_is_indexed_by_a_mask():
    v = ROOT.RVec["double"]([1.0, 2.0, 3.0])
    assert ROOT.RVecD is ROOT.RVec["double"] is ROOT.VecOps.RVec["Double_t"]
    doubled = (v * 2)[v > 1]
    assert isinstance(doubled, ROOT.RVecD) and list(doubled) == [4.0, 6.0]
    assert list(v[[0, 2]]) == [1.0, 3.0] and v[1] == 2.0 and list(v[1:]) == [2.0, 3.0]
    assert list(v == 2.0) == [False, True, False] and list(v != 2.0) == [True, False, True]
    assert list(np.sqrt(ROOT.RVecF([4, 9]))) == [2.0, 3.0] and np.sum(v) == 6.0
    grown = ROOT.RVecI()
    grown.push_back(3)
    assert grown.size() == 1 and "RVec<int>" in repr(grown) and ROOT.RVecB([1]).dtype == bool
    assert ROOT.RVecL([1]).dtype == np.int64
    nested = ROOT.RVec["RVec<unsigned long>"](2)
    nested[0].push_back(3)
    assert nested[0][0] == 3 and ROOT.RVec["string"](["a"])[0] == "a"


def test_an_rvec_prints_as_roots_stream_writes_it_and_a_macro_names_its_functions_bare():
    from xrdroot.pycint.runtime import ROOT as MACRO

    assert str(ROOT.RVecF([1.0, 2.0, 2.0 / 3])) == "{ 1, 2, 0.666667 }"
    assert str(ROOT.RVecB([1, 0])) == "{ 1, 0 }" and str(ROOT.RVecI([])) == "{  }"
    assert MACRO.Any(ROOT.RVecB([0, 1])) and MACRO.Mean(ROOT.RVecD([1.0, 3.0])) == 2.0
    assert MACRO.Range is ROOT.RooFit.Range  # RooFit's, which a macro names bare first
    v = ROOT.RVecD([3.0, 1.0, 2.0])
    v[0:2] = [5.0, 4.0]
    assert list(v) == [5.0, 4.0, 2.0]


def test_a_macro_using_root_7s_namespace_still_finds_what_another_it_uses_has(tmp_path, capsys):
    """``ROOT::Experimental`` refuses by name what it has not; ``ROOT::VecOps`` has it."""
    macro = tmp_path / "both.C"
    macro.write_text(
        "using namespace ROOT::VecOps;\nusing namespace ROOT::Experimental;\n"
        'void both() { RVec<int> v{0, 1}; printf("%d %g\\n", Any(v), Mean(v)); }\n'
    )
    cint.run(str(macro))
    assert capsys.readouterr().out == "1 0.5\n"


def _listed(value):
    return list(value) if hasattr(value, "__len__") else value


def test_vecops_of_one_rvec_gives_what_rdataframes_vecops_gives():
    v = ROOT.RVecF([3.0, 1.0, 2.0])
    ops = ROOT.VecOps
    got = [
        ops.Sum(v),
        ops.Max(v),
        ops.Mean(v),
        ops.Sort(v),
        ops.Argsort(v),
        ops.ArgMax(v),
        ops.Take(v, 2),
        ops.Take(v, [2, 0]),
        ops.Nonzero(ROOT.RVecI([0, 4, 0])),
        ops.Sum(ROOT.RVecF()),
    ]
    assert [_listed(each) for each in got] == [
        6.0,
        3.0,
        2.0,
        [1, 2, 3],
        [1, 2, 0],
        0,
        [3, 1],
        [2, 3],
        [1],
        0.0,
    ]
    first, second = ops.Combinations(v, 2)
    assert (list(first), list(second)) == ([0, 0, 1], [1, 2, 2])
    assert np.isnan(ops.Max(ROOT.RVecF()))
    assert ops.DeltaPhi(0.1, 3.0) == pytest.approx(2.9)
    mass = ops.InvariantMass(
        ROOT.RVecF([10, 20]), ROOT.RVecF([0, 1]), ROOT.RVecF([0, 2]), ROOT.RVecF([0.1, 0.1])
    )
    assert mass == pytest.approx(27.995, abs=1e-3)


def test_vecops_maps_and_filters_with_python_functions_and_refuses_what_it_lacks():
    v = ROOT.RVecF([3.0, 1.0, 2.0])
    assert list(ROOT.VecOps.Map(v, lambda x: x * x)) == [9.0, 1.0, 4.0]
    assert list(ROOT.VecOps.Map(v, v, lambda a, b: a + b)) == [6.0, 2.0, 4.0]
    assert list(ROOT.VecOps.Filter(v, lambda x: x > 1)) == [3.0, 2.0]
    assert (ROOT.VecOps.Sum.__name__, repr(ROOT.VecOps)) == ("Sum", "<namespace ROOT::VecOps>")
    with pytest.raises(AttributeError, match=r"ROOT has VecOps\.Nope; xrdroot\.pyroot does not"):
        ROOT.VecOps.Nope  # noqa: B018
    with pytest.raises(AttributeError, match=r"ROOT has VecOps\._rows"):
        ROOT.VecOps._rows  # noqa: B018


def test_the_namespace_refuses_a_name_root_has_and_it_does_not():
    with pytest.raises(AttributeError, match=r"ROOT has TFoo; xrdroot\.pyroot does not yet"):
        ROOT.TFoo  # noqa: B018
    assert {"TTree", "RDataFrame", "std", "RVec", "EnableImplicitMT"} <= set(ROOT.__all__)


def test_a_result_is_an_index_and_a_frame_hands_back_what_is_not_a_method():
    from xrdroot.pyroot.rdf import rvec

    count = _frame().Count()
    assert [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10][count] == 10
    frame = _frame()
    frame._inner.extra = "kept"
    assert frame.extra == "kept"
    assert rvec._made(3) == 3 and rvec._unbatched(2.5) == 2.5
    assert list(rvec._unbatched(np.zeros(0))) == []


def test_any_node_is_an_rnode_and_a_result_is_its_own_shared_pointer():
    frame = _frame().Filter("x > 4")
    assert ROOT.RDF.AsRNode(frame) is frame
    count = frame.Count()
    assert count.GetSharedPtr() == count.GetValue() == 5


def test_a_vecops_function_given_to_a_frame_takes_whole_batches_and_a_template_argument(
    tmp_path,
):
    from xrdroot.pycint.runtime import ROOT as MACRO

    with xrdroot.create(str(tmp_path / "v.root")) as f:
        f["t"] = {"v": xrdroot.Jagged(np.array([1.0, 2.0, 3.0]), np.array([0, 2, 3]))}
    frame = ROOT.RDataFrame("t", str(tmp_path / "v.root"))
    summed = frame.Define("s", MACRO.Sum["float"], ["v"]).AsNumpy(["s"])["s"]
    frame.close()
    assert summed.tolist() == [3.0, 3.0]
    assert MACRO.Sum["float"](ROOT.RVecD([1.0, 2.0])) == 3.0


def test_a_booked_histogram_is_drawn_in_the_styles_colours_and_keeps_what_is_set_after():
    """``TH1``'s constructor gives ROOT's histograms ``gStyle``'s line colour, 602 by default:
    the first ``GetValue`` gives xrdroot's it, and a colour set after it stays."""
    booked = ROOT.RDataFrame(10).Define("x", "1.0 * rdfentry_").Histo1D(("h", "", 5, 0, 10), "x")
    h = booked.GetValue()
    assert h.GetLineColor() == 602
    h.SetLineColor(2)
    assert booked.GetValue().GetLineColor() == 2


def test_a_column_in_braces_is_the_one_name_they_make() -> None:
    frame = ROOT.RDataFrame(4).Define("x", "rdfentry_ + 1.0")
    assert frame.Sum["double"](["x"]).GetValue() == 10
    assert frame.Max["double"](["x"]).GetValue() == frame.Max("x").GetValue() == 4


def test_a_macro_using_roots_maths_still_finds_the_vectors_own_any():
    from xrdroot.pycint.runtime.root import RootProxy

    host = RootProxy()  # its own: what a macro says it uses, the session's host keeps
    host.use("Math")
    assert host.Any(ROOT.RVecB([0, 1])) and not host.Any(ROOT.RVecB([0, 0]))


def test_a_booked_graphs_axes_are_titled_with_the_columns_it_plots():
    """ROOT's graph action names each axis after the column it plots, which the engine's
    graph has no reason to know."""
    frame = _frame().Define("y", "2 * x")
    graph = frame.Graph("x", "y").GetValue()
    assert graph.GetXaxis().GetTitle() == "x" and graph.GetYaxis().GetTitle() == "y"
    assert graph.GetName() == "y_vs_x" and graph.GetTitle() == "y vs x"
    errors = frame.GraphAsymmErrors("x", "y", "1", "1", "1", "1").GetValue()
    assert errors.GetXaxis().GetTitle() == "x" and errors.GetYaxis().GetTitle() == "y"


def test_take_of_fixed_size_arrays_gives_a_row_each_in_the_container_asked_for():
    """``Take<RVec<float>>`` of a ``float arr[4]`` branch is a vector of rows - and
    ``Take<V, std::deque<V>>`` a deque of them, which a ``std::list`` of them is too."""
    df = ROOT.RDF.FromNumpy({"arr": np.arange(8.0).reshape(4, 2)})
    rows = df.Take["ROOT::VecOps::RVec<double>"]("arr").GetValue()
    assert [list(row) for row in rows] == [[0.0, 1.0], [2.0, 3.0], [4.0, 5.0], [6.0, 7.0]]
    for named in ("deque", "list"):
        outer = df.Take[("double", f"std::{named}<double>")]("arr").GetValue()
        assert type(outer).__name__.startswith(named)
        assert [list(row) for row in outer] == [[0.0, 1.0], [2.0, 3.0], [4.0, 5.0], [6.0, 7.0]]
        assert outer.begin() is not None


def test_a_take_of_an_rvec_names_each_row_an_rvec_that_compares_elementwise():
    """``Take<RVecF>`` is a ``std::vector<RVecF>``, and an ``RVec``'s ``==`` is elementwise."""
    df = ROOT.RDF.FromNumpy({"arr": np.arange(8.0).reshape(4, 2)})
    rows = df.Take["ROOT::VecOps::RVecF"]("arr").GetValue()
    assert type(rows.at(0)).__name__ == "ROOT::VecOps::RVec<double>"  # the column's own type
    compared = rows.at(0) == ROOT.RVecD([0.0, 1.0])
    assert all(compared) and len(compared) == 2


def test_a_function_of_one_entry_is_given_a_fixed_size_array_as_an_rvec():
    """ROOT's reader gives a C array's column as an ``RVec``, so ``row.size()`` is a call."""
    column = np.arange(6, dtype=np.float32).reshape(3, 2)
    assert entrywise(lambda row: row.size())(column).tolist() == [2, 2, 2]


def test_stats_refuses_a_weight_column_when_only_one_of_the_two_types_is_named():
    """ROOT's ``Stats`` takes both column types or neither: in the words of its own throw."""
    frame = _frame().Define("one", "1.")
    assert frame.Stats["double", "double"]("x", "one").GetValue().GetMean() == pytest.approx(
        frame.Stats("x").GetValue().GetMean()
    )
    with pytest.raises(RuntimeError, match="The value column type is explicit, while the weight "):
        frame.Stats["double"]("x", "one")


def test_a_graph_of_columns_of_different_shapes_is_refused_when_the_loop_reads_it():
    """ROOT's graph action throws a ``std::runtime_error`` when one entry's two columns hold
    different numbers of values - a graph has one point per value of each."""
    frame = ROOT.RDataFrame(1).Define("xx", "ROOT::RVecD{-0.22}")
    frame = frame.Define("yy", "ROOT::RVecD{1., 2.9}")
    booked = frame.Graph("xx", "yy")
    with pytest.raises(RuntimeError, match="RDataFrame::Graph: entry 0 holds 1 values"):
        booked.GetValue()


def _vector3_tree(path):
    """A tree of ROOT-9731's: a ``TVector3`` branch of each kind a branch of one can be."""
    from xrdroot.pyroot.core.vectors import TVector3

    with ROOT.TFile(str(path), "recreate"):
        tree = ROOT.TTree("t", "t")
        made = TVector3()
        tree.Branch("a", made)
        pointed = TVector3()
        tree.Branch("b", "TVector3", pointed, 32000, 0)
        for at in range(10):
            made.SetX(float(at))
            pointed.SetX(float(at))
            tree.Fill()
        tree.Write()
    return str(path)


def test_a_string_define_of_an_object_column_is_given_the_object_of_each_entry(tmp_path):
    """ROOT compiles ``a.X()`` with the column's own class, so the function's parameter is a
    ``TVector3``: the member access is no arithmetic on the members a branch is read as."""
    frame = ROOT.RDataFrame("t", _vector3_tree(tmp_path / "vector3.root"))
    assert frame.GetColumnType("a") == "TVector3"
    for column in ("a", "b"):
        values = frame.Define(f"{column}val", f"{column}.X()").AsNumpy([f"{column}val"])
        assert values[f"{column}val"].tolist() == [float(at) for at in range(10)]


def test_a_snapshot_writes_a_whole_vector3_branch_and_reads_it_back(tmp_path):
    """ROOT cannot split a ``TVector3``, so a branch of one is written whole, and the column
    a frame reads it back as is the object again - ROOT-9731's round trip."""
    source = _vector3_tree(tmp_path / "vector3.root")
    written = tmp_path / "snap_vector3.root"
    out = ROOT.RDataFrame("t", source).Snapshot("t", str(written), ["a", "b"]).GetValue()
    assert out.GetColumnType("a") == "TVector3" and out.GetColumnType("b") == "TVector3"
    assert out.Define("aval", "a.X()").Histo1D("aval").GetMean() == 4.5
    assert out.Define("bval", "b.X()").Histo1D("bval").GetMean() == 4.5


def test_a_function_already_called_an_entry_at_a_time_is_not_made_entrywise_again():
    """``functools.wraps`` keeps a translated function's ``__cint__`` module, so the frame's
    second making of it would read each entry's values as a column once more - which for an
    object, whose members are what it hands out, is no object any more."""
    once = entrywise(lambda row: row.size())
    assert entrywise(once) is once


def test_a_member_path_of_an_objects_alias_is_spelt_as_the_branchs_own_column():
    """ROOT expands ``alias.fCoordinates.fX`` to the coordinate's column of its own before it
    compiles anything (ROOT-11207), so the function takes the ``RVec`` of one coordinate."""
    from xrdroot.pyroot.core.genvector import XYZTVector

    tree = ROOT.TTree("t", "t")
    objects = ROOT.std.vector["ROOT::Math::XYZTVector"](
        [XYZTVector(0.0, 0.0, 0.0, 0.0), XYZTVector(1.0, 1.0, 1.0, 1.0)]
    )
    tree.Branch("topbranch", objects)
    for _ in range(3):
        tree.Fill()
    frame = ROOT.RDataFrame(tree)
    assert frame.HasColumn("topbranch.fCoordinates.fX")
    aliased = frame.Alias("alias", "topbranch")
    assert aliased.Filter("alias.fCoordinates.fX.size() == 2").Count().GetValue() == 3


def _one_leaf_branch(leaflist: str) -> Any:
    """A frame over a tree whose branch ``s`` holds the column of the leaf list ``leaflist``."""
    tree = ROOT.TTree("t", "t")
    values = np.zeros(1, np.float32)
    tree.Branch("s", values, leaflist)
    for value in (3.0, 40.0):
        values[0] = value
        tree.Fill()
    return ROOT.RDataFrame(tree)


def test_a_leafs_dotted_name_is_the_column_of_the_branch_it_hangs_from() -> None:
    """``Define("res", "s.a")`` reads the column ``s``, as ROOT 6.40.04's own jit does: the
    branch ``s`` has one leaf, ``a``, and RDF hands a compiled expression that leaf's column,
    which is the branch's own name whenever the leaf is alone on it."""
    frame = _one_leaf_branch("a/F")
    assert frame.GetColumnNames() == ["s"]
    assert frame.Define("res", "s.a").Max("res").GetValue() == 40.0
    assert frame.Filter("s.a > 5").Count().GetValue() == 1


def test_a_dotted_name_of_a_leaf_that_is_not_alone_on_its_branch_is_left_to_the_column() -> None:
    """A branch of two leaves names its columns ``s.a`` itself, so a path over them is a column
    already and nothing is rewritten; a member the one leaf does not carry is no leaf of it."""
    tree = ROOT.TTree("t", "t")
    a, b = np.zeros(1, np.float32), np.zeros(1, np.float32)
    tree.Branch("s", a, "a/F")
    tree.Branch("two", b, "c/F")
    tree.Fill()
    frame = ROOT.RDataFrame(tree)
    assert frame.GetColumnNames() == ["s", "two"]
    engine = frame._inner
    assert jitted.leaf_paths(engine, "s.a + 1") == "s + 1"
    assert jitted.leaf_paths(engine, "two.c + 1") == "two + 1"
    assert jitted.leaf_paths(engine, "two.d + 1") == "two.d + 1"  # no leaf of that name
    assert jitted.leaf_paths(engine, "s.a.b + 1") == "s.a.b + 1"  # a path, not a leaf
    assert jitted.leaf_paths(engine, "x * 2") == "x * 2"  # no column named at all
    made = frame.Define("y", lambda: 1)
    assert jitted.leaf_paths(made._inner, "y.a") == "y.a"  # no branch behind the column


def test_a_programs_using_namespaces_are_its_own_and_do_not_leak(tmp_path, capsys):
    """A program's ``using namespace`` directives are its own, as a C++ translation unit's
    are: what the macro above brought in by them is not in force once it has run, and the
    next one's names - ``ROOT::RVec`` among them - resolve as they did before it."""
    macro = tmp_path / "leak.C"
    macro.write_text(
        "using namespace ROOT::VecOps;\nusing namespace ROOT::Experimental;\n"
        'void leak() { RVec<int> v{0, 1}; printf("%d\\n", Any(v)); }\n'
    )
    cint.run(str(macro))
    assert capsys.readouterr().out == "1\n"
    frame = ROOT.RDataFrame(2).Define("v", "ROOT::RVec<float>(2, 41.)")
    assert all(row.tolist() == [41.0, 41.0] for row in frame.AsNumpy(["v"])["v"])


def test_a_defined_rvec_call_keeps_the_registered_rvec_type():
    """``Define("v", "ROOT::RVec<float>({1, 2, 3})")`` is a column of ROOT's registered
    ``ROOT::VecOps::RVec<float>``, not the ``double`` an empty probe of the values would say."""
    frame = ROOT.RDataFrame(1)
    for name, expression in (
        ("myVec", "ROOT::RVec<float>({1, 2, 3})"),
        ("fullVec", "ROOT::VecOps::RVec<float>({1, 2, 3})"),
    ):
        assert frame.Define(name, expression).GetColumnType(name) == "ROOT::VecOps::RVec<float>"
    assert frame.Define("plain", "std::sqrt(4.0)").GetColumnType("plain") == "double"
