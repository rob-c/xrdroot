"""``RResultHandle``, and what ROOT's ``operator==`` of an ``RResultPtr`` compares.

The messages, the type names and what does and does not run the loop are ROOT 6.40.04's,
printed by it for the same frames; its own ``dataframe_resptr.cxx`` states the rest.
"""

from __future__ import annotations

import copy

import pytest

import xrdroot.pyroot as ROOT

RResultHandle = ROOT.RDF.RResultHandle
RResultPtr = ROOT.RDF.RResultPtr


def _frame():
    return ROOT.RDataFrame(3).Define("x", "1.f").Define("i", "2")


def test_a_handle_is_made_without_running_the_loop_and_runs_it_once_for_all():
    """ROOT's ``TriggerRun`` and ``IsReady``: the value asked of one handle is the loop that
    readies every result booked with it."""
    frame = ROOT.RDataFrame(3)
    total, count = frame.Sum["ULong64_t"]("rdfentry_"), frame.Count()
    first, second = RResultHandle(total), RResultHandle(count)
    assert (frame.GetNRuns(), first.IsReady(), second.IsReady()) == (0, False, False)
    assert first.GetValue["ULong64_t"]() == 3 and frame.GetNRuns() == 1
    assert first.IsReady() and second.IsReady()
    assert (total.GetValue(), count.GetValue(), frame.GetNRuns()) == (3, 3, 1)
    assert second.GetPtr["ULong64_t"]() == count.GetPtr() == 3
    assert first.GetValue() == 3  # as PyROOT asks, naming no type


def test_handles_are_equal_when_they_are_of_one_result():
    frame = ROOT.RDataFrame(3)
    total, count = frame.Sum("rdfentry_"), frame.Count()
    first, other, again = RResultHandle(total), RResultHandle(count), RResultHandle(total)
    assert first == again and not first != again and first == first
    assert first != other and not first == other
    assert RResultHandle(first) == first and copy.deepcopy(first) is first
    assert first != 3 and len({first, again, other}) == 2
    assert repr(first) == "<RResultHandle of <Result of Sum, not yet computed>>"
    assert frame.GetNRuns() == 0  # no comparison has run the loop


def test_a_pointer_compared_with_a_handle_is_made_a_handle_first():
    """C++ converts the ``RResultPtr`` with the handle's constructor, so the two are equal
    when they are of one result - from either side, and without the loop being run."""
    frame = ROOT.RDataFrame(3)
    total, count = frame.Sum("rdfentry_"), frame.Count()
    first = RResultHandle(total)
    assert first == total and total == first
    assert not first != total and not total != first
    assert first != count and count != first
    assert not first == count and not count == first
    assert frame.GetNRuns() == 0


def test_a_handle_refuses_a_type_its_result_is_not_of_in_roots_words():
    """ROOT's ``CheckType``. The names are those ROOT's message gives: its typedef for a
    64-bit integer, however the program spelt it."""
    frame = _frame()
    wrong = "Got the type {} but the RResultHandle refers to a result of type {}."
    asked = [
        (frame.Sum["unsigned long long"]("rdfentry_"), "float", "ULong64_t"),
        (frame.Count(), "int", "ULong64_t"),
        (frame.Sum["float"]("x"), "double", "float"),
        (frame.Sum("x"), "float", "double"),
        (frame.Min("i"), "int", "double"),
        (frame.Max["int"]("i"), "Double_t", "int"),
        (frame.Mean("x"), "float", "double"),
        (frame.StdDev("x"), "float", "double"),
        (frame.Histo1D("x"), "TH1", "TH1D"),
        (frame.Histo1D("x"), "::TH1F", "TH1D"),
    ]
    for result, kind, known in asked:
        handle = RResultHandle(result)
        for method in (handle.GetValue, handle.GetPtr):
            with pytest.raises(RuntimeError) as why:
                method[kind]()
            assert str(why.value) == wrong.format(ROOT_NAMES.get(kind, kind), known)
    assert frame.GetNRuns() == 0  # a refusal has run nothing


#: The asked types above as ROOT's message names them, where not as they were spelt.
ROOT_NAMES = {"Double_t": "double", "::TH1F": "TH1F"}


def test_a_handle_gives_the_value_asked_for_as_its_own_type_however_spelt():
    frame = _frame()
    asked = [
        (frame.Sum["ULong64_t"]("rdfentry_"), "unsigned long long", 3),
        (frame.Count(), "ULong64_t", 3),
        (frame.Sum("x"), "double", 3.0),
        (frame.Min("i"), "Double_t", 2.0),
        (frame.Max["Int_t"]("i"), "int", 2),
        (frame.Mean("x"), "double", 1.0),
    ]
    for result, kind, value in asked:
        assert RResultHandle(result).GetValue[kind]() == value
    histogram = RResultHandle(frame.Histo1D("x")).GetPtr["::TH1D"]()
    assert histogram.GetEntries() == 3
    # a type that is not C++'s name for one is cppyy's to interpret, and is not checked;
    # nor is a result whose type the booking does not fix
    assert RResultHandle(frame.Count()).GetValue[int]() == 3
    assert list(RResultHandle(frame.Take["float"]("x")).GetValue["int"]()) == [1.0, 1.0, 1.0]


def test_a_null_handle_is_not_ready_and_refuses_its_contents_in_roots_words():
    null = RResultHandle()
    assert not null and not null.IsReady() and null == RResultHandle() and null != 0
    assert RResultHandle(RResultPtr()) == null and repr(null) == "<RResultHandle null>"
    assert RResultHandle(ROOT.RDataFrame(1).Count()) != null and len({null, RResultHandle()}) == 1
    for method in (null.GetValue["int"], null.GetPtr, lambda: ROOT.RDF.RunGraphs([null])):
        with pytest.raises(RuntimeError) as why:
            method()
        assert str(why.value) == "Trying to access the contents of a null RResultHandle."


def test_a_handle_of_a_result_map_is_of_its_nominal_result():
    """ROOT's constructor from an ``RResultMap``, which is not the handle of the nominal
    result alone: ROOT compares the variations a handle was made with too."""
    frame = ROOT.RDataFrame(4).Define("x", "1").Vary("x", "ROOT::RVecI{0, 2}", ["down", "up"])
    total = frame.Sum["int"]("x")
    sums = ROOT.RDF.Experimental.VariationsFor(total)
    varied, nominal = RResultHandle(sums), RResultHandle(total)
    assert bool(varied) and not varied.IsReady() and frame.GetNRuns() == 0
    assert varied.GetValue["int"]() == 4 and frame.GetNRuns() == 1
    assert varied == RResultHandle(sums) and varied == RResultHandle(varied)
    assert varied != nominal and nominal.GetValue["int"]() == 4
    assert varied == sums and varied != total and nominal == total and nominal != sums
    assert len({varied, nominal, RResultHandle(sums)}) == 2


def test_handles_are_what_run_graphs_runs_together():
    first, second = ROOT.RDataFrame(2), ROOT.RDataFrame(5)
    handles = [RResultHandle(first.Count()), RResultHandle(second.Count())]
    assert ROOT.RDF.RunGraphs(handles) == 2
    assert [each.IsReady() for each in handles] == [True, True]
    assert [each.GetValue["ULong64_t"]() for each in handles] == [2, 5]
    assert (first.GetNRuns(), second.GetNRuns()) == (1, 1)


def test_result_pointers_compare_as_pointers_without_running_the_loop():
    """ROOT's ``operator==`` of two ``RResultPtr``s is whether they are at one result, and
    with ``nullptr`` whether there is one: ``CopyCtor`` and ``ImplConv`` of its tests."""
    frame = ROOT.RDataFrame(1)
    mean, other = frame.Mean("rdfentry_"), frame.Mean("rdfentry_")
    copied = RResultPtr["double"](mean)
    assert copied == mean and mean == copied and not copied != mean
    assert mean != other and not mean == other
    assert mean != None and not mean == None  # noqa: E711 - ROOT's comparison with nullptr
    assert frame.GetNRuns() == 0
    assert copied.GetValue() == 0.0 and mean.IsReady() and frame.GetNRuns() == 1
    assert mean == 0.0 and not mean != 0.0 and mean != 1.0  # the value, as ``*mean == 0``


def test_a_copied_pointer_hands_out_the_one_object_its_original_does():
    histogram = ROOT.RDataFrame(4).Histo1D("rdfentry_")
    base = RResultPtr["TH1"](histogram)
    assert base.GetPtr() is histogram.GetPtr() and base.GetEntries() == 4
    taken = ROOT.RDataFrame(2).Take["ULong64_t"]("rdfentry_")
    assert RResultPtr(taken).GetValue() is taken.GetValue() and list(taken) == [0, 1]


def test_a_null_pointer_is_null_to_every_question_and_refuses_its_value():
    """ROOT's ``DefCtor`` and ``NullResultPtr``: asking for the pointer is no error, asking
    for what it points at is ROOT's ``std::runtime_error``."""
    null, other = RResultPtr["TH1D"](), RResultPtr()
    assert null == None and not null != None and null == other  # noqa: E711
    assert null.GetPtr() is None and null.GetSharedPtr() is None
    assert not null.IsReady() and not null and null != ROOT.RDataFrame(1).Count()
    looked_at = lambda: null.OnPartialResult(1, print)  # noqa: E731
    for method in (null.GetValue, lambda: null.GetEntries(), looked_at):
        with pytest.raises(RuntimeError) as why:
            method()
        assert str(why.value) == "Trying to access the contents of a null RResultPtr."


def test_what_a_pointer_points_at_is_written_through_it(capsys):
    """``std::sort(taken->begin(), taken->end())`` sorts the ``Take``'s own vector, as it
    does in C++ - ROOT 6.40.04 prints ``04 0`` for this macro."""
    from xrdroot.pycint.execute import run_source

    macro = """
    void sorted() {
       ROOT::RDataFrame df(5);
       auto taken = df.Define("x", "4 - rdfentry_").Take<ULong64_t>("x");
       std::sort(taken->begin(), taken->end());
       std::cout << (*taken)[0] << taken->at(4) << " " << taken.GetValue()[0] << std::endl;
    }
    """
    run_source(macro, "sorted.C")
    assert capsys.readouterr().out == "04 0\n"
    taken = ROOT.RDataFrame(3).Define("x", "rdfentry_").Take("x")
    taken[1] = 7
    assert list(taken) == list(taken.GetValue()) == [0, 7, 2]
