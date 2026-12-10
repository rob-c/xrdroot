"""``Vary`` and ``variations_for``: a result with each systematic variation of its columns.

The keys, their order and the numbers are what ROOT 6.40.04 gives for the same frames -
``RDataFrame(10)`` with ``a = 1``, ``b = 2`` and ``c = 3``, each varied by one less and one
more - and for the cases of its own ``dataframe_vary.cxx``.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pytest

from xrdroot.rdf import RDataFrame, variations_for
from xrdroot.rdf.actions import Unvariable
from xrdroot.rdf.distributed import partial_of, trigger
from xrdroot.rdf.variations import ResultMap
from xrdroot.tree import Jagged


def _shifted(*shifts: int) -> Any:
    """A variation's expression: the column with each of ``shifts`` added, a value a tag."""

    def made(values: Any) -> Jagged:
        content = np.stack([values + shift for shift in shifts], axis=1).ravel()
        return Jagged(content, np.arange(len(values) + 1) * len(shifts))

    return made


def _varied() -> RDataFrame:
    """ROOT's frame of the header: ``b`` varied first, then ``a``, then ``c`` by a name."""
    frame = RDataFrame(10).Define("a", "1").Define("b", "2").Define("c", "3")
    frame = frame.Vary("b", _shifted(-1, 1), ["z", "a"], columns=["b"])
    frame = frame.Vary("a", _shifted(-1, 1), ["m", "k"], columns=["a"])
    return frame.Vary("c", _shifted(-1, 1), ["up", "down"], "aa", columns=["c"])


def test_a_varied_sum_is_the_sum_of_each_tags_values() -> None:
    frame = RDataFrame(10).Define("x", "1")
    varied = frame.Vary("x", lambda x: Jagged(np.stack([-x, 2 * x], 1).ravel(),
                                              np.arange(len(x) + 1) * 2),
                        nVariations=2, columns=["x"])  # fmt: skip
    sums = variations_for(varied.Sum("x"))
    assert isinstance(sums, ResultMap)
    assert sums.keys() == sums.GetKeys() == list(sums) == ["nominal", "x:0", "x:1"]
    assert (sums["nominal"], sums["x:0"], sums["x:1"]) == (10, -10, 20)
    assert sums.items() == [("nominal", 10), ("x:0", -10), ("x:1", 20)]
    assert len(sums) == 3 and "x:1" in sums and "x:2" not in sums
    assert repr(sums) == "<ResultMap of nominal, x:0, x:1>"
    with pytest.raises(KeyError, match="no variation called 'x:2'; it has nominal, x:0, x:1"):
        sums["x:2"]


def test_asking_for_the_variations_runs_nothing_and_one_loop_fills_them_all() -> None:
    frame = RDataFrame(10).Define("x", "1")
    varied = frame.Vary("x", _shifted(-1, 1), ["down", "up"], columns=["x"])
    booked = varied.Sum("x")
    sums = variations_for(booked)
    assert frame.GetNRuns() == 0
    assert (sums["x:down"], sums["nominal"], sums["x:up"]) == (0, 10, 20)
    assert frame.GetNRuns() == 1
    # Asked of a result that has been filled, they are booked for another loop.
    again = variations_for(booked)
    assert frame.GetNRuns() == 1
    assert again["x:up"] == 20 and frame.GetNRuns() == 2


def test_only_what_is_made_after_a_vary_follows_it() -> None:
    """A column defined from ``x`` before ``x`` is varied keeps the values ``x`` had, as in
    ROOT, where a ``Vary`` changes nothing upstream of it."""
    frame = RDataFrame(10).Define("x", "1").Define("before", "x * 2")
    varied = frame.Vary("x", _shifted(-1, 1), ["down", "up"], columns=["x"])
    after = varied.Define("after", "x * 2")
    assert variations_for(after.Sum("before")).keys() == ["nominal"]
    sums = variations_for(after.Sum("after"))
    assert sums.items() == [("nominal", 20), ("x:down", 0), ("x:up", 40)]


def test_the_keys_are_in_roots_order() -> None:
    """ROOT gathers a result's variations from the filters, the nearest first, and then
    from its columns - each lot sorted by name, and none twice."""
    frame = _varied()
    assert variations_for(frame.Sum("a")).keys() == ["nominal", "a:k", "a:m"]
    filtered = variations_for(frame.Filter("b > 0").Sum("a"))
    assert filtered.keys() == ["nominal", "b:a", "b:z", "a:k", "a:m"]
    assert [filtered[key] for key in ("nominal", "b:z", "b:a", "a:m", "a:k")] == [10, 10, 10, 0, 20]
    twice = frame.Filter("c > 0").Filter("b > 0").Sum("a")
    assert variations_for(twice).keys() == [
        "nominal", "b:a", "b:z", "aa:down", "aa:up", "a:k", "a:m",
    ]  # fmt: skip
    every = frame.Define("d", "a + b + c").Sum("d")
    assert variations_for(every).keys() == [
        "nominal", "a:k", "a:m", "aa:down", "aa:up", "b:a", "b:z",
    ]  # fmt: skip
    weighted = frame.Filter("b > 0").Define("d", "a + b").Histo1D("d", weight="c")
    assert variations_for(weighted).keys() == [
        "nominal", "b:a", "b:z", "a:k", "a:m", "aa:down", "aa:up",
    ]  # fmt: skip


def test_a_column_defined_from_several_varied_ones_follows_each() -> None:
    sums = variations_for(_varied().Define("d", "a * 100 + b * 10 + c").Sum("d"))
    assert sums["nominal"] == 1230
    assert (sums["a:m"], sums["a:k"]) == (230, 2230)
    assert (sums["b:z"], sums["b:a"]) == (1130, 1330)
    assert (sums["aa:up"], sums["aa:down"]) == (1220, 1240)


def test_a_filter_on_a_varied_column_selects_again_in_each_universe() -> None:
    frame = RDataFrame(10).Define("x", "rdfentry_ * 1.0")
    varied = frame.Vary("x", _shifted(-5, 5), ["down", "up"], columns=["x"])
    counts = variations_for(varied.Filter("x > 7").Count())
    assert counts.items() == [("nominal", 2), ("x:down", 0), ("x:up", 7)]
    numbered = variations_for(varied.Define("d", "x + rdfentry_").Sum("d"))
    assert numbered.items() == [("nominal", 90.0), ("x:down", 40.0), ("x:up", 140.0)]
    fewer = variations_for(varied.Filter("x < 8").Count())
    assert fewer.items() == [("nominal", 8), ("x:down", 10), ("x:up", 3)]


def test_a_named_filter_made_again_is_counted_in_its_own_report() -> None:
    """ROOT's ``VaryReport``: each universe's report counts what passed its own filters."""
    frame = RDataFrame(10).Define("x", "rdfentry_ * 1.0")
    varied = frame.Vary("x", _shifted(-5, 5), ["down", "up"], columns=["x"])
    chosen = varied.Filter("x > 7", name="high")
    reports = variations_for(chosen.Report())
    passed = {key: [cut.GetPass() for cut in reports[key]] for key in reports}
    assert passed == {"nominal": [2], "x:down": [0], "x:up": [7]}
    # A loop run as a distributed task's counts each universe's filters too.
    again = variations_for(chosen.Report())
    trigger(chosen)
    counted = {key: partial_of(result).GetValue() for key, result in again.results.items()}
    assert {key: [cut.GetPass() for cut in found] for key, found in counted.items()} == passed


def test_a_range_is_taken_of_each_universes_own_entries() -> None:
    """A ``Range`` after a filter on the varied column is of what passes there; one before
    any filter is the same entries in every universe, and is not made again."""
    frame = RDataFrame(10).Define("x", "rdfentry_ * 1.0")
    varied = frame.Vary("x", _shifted(-5, 5), ["down", "up"], columns=["x"])
    after = variations_for(varied.Filter("x > 3").Range(0, 2).Sum("x"))
    assert after.items() == [("nominal", 9.0), ("x:down", 4.0), ("x:up", 11.0)]
    before = variations_for(varied.Range(0, 2).Sum("x"))
    assert before.items() == [("nominal", 1.0), ("x:down", -9.0), ("x:up", 11.0)]


def test_several_columns_are_varied_together_under_one_name() -> None:
    """ROOT's ``RVec<RVec<T>>``: a collection for each column, of a value for each tag."""
    frame = RDataFrame(10).Define("a", "1").Define("b", "2")

    def both(a: Any, b: Any) -> list[Any]:
        return [[[one - 1, one + 1], [two - 1, two + 1]] for one, two in zip(a, b, strict=True)]

    varied = frame.Vary(["a", "b"], both, ["lo", "hi"], "ab", columns=["a", "b"])
    sums = variations_for(varied.Define("d", "a * 10 + b").Sum("d"))
    assert sums.keys() == ["nominal", "ab:hi", "ab:lo"]
    assert (sums["nominal"], sums["ab:lo"], sums["ab:hi"]) == (120, 10, 230)
    assert repr(varied.variations()[0]) == "<Variation ab of a, b: lo, hi>"


def test_a_wrong_number_of_values_is_refused_in_roots_words() -> None:
    frame = RDataFrame(4).Define("x", "1")
    wrong = 'The evaluation of the expression for variation "x" resulted in 2 values, but 3 were'
    together = frame.Vary("x", _shifted(-1, 1), ["a", "b", "c"], columns=["x"])
    with pytest.raises(RuntimeError, match=wrong):
        variations_for(together.Sum("x"))["x:a"]
    each = frame.Vary("x", lambda x: [[1, 2] for _ in x], ["a", "b", "c"], columns=["x"])
    with pytest.raises(RuntimeError, match=wrong):
        variations_for(each.Sum("x"))["x:a"]


def test_a_varied_column_is_of_the_type_it_was_and_says_what_varies_it() -> None:
    frame = RDataFrame(4).Define("x", "1.5").Define("alone", "2")
    varied = frame.Vary("x", _shifted(-1, 1), ["down", "up"], columns=["x"])
    twice = varied.Define("y", "x * 2")
    assert varied.GetColumnType("x") == frame.GetColumnType("x") == "double"
    assert varied.Describe().AsString() == frame.Describe().AsString()
    assert twice.varying("y") == twice.varying("x") == ["x:down", "x:up"]
    assert twice.varying("alone") == []
    assert [each.keys() for each in twice.variations()] == [["x:down", "x:up"]]
    assert frame.variations() == []


def test_a_varied_column_is_not_redefined_and_an_alias_is_not_varied() -> None:
    """ROOT refuses both; a column redefined *before* it is varied is the usual order."""
    frame = RDataFrame(4).Define("x", "1").Redefine("x", "25")
    varied = frame.Vary("x", _shifted(-1, 1), ["down", "up"], columns=["x"])
    assert variations_for(varied.Sum("x")).items() == [
        ("nominal", 100), ("x:down", 96), ("x:up", 104),
    ]  # fmt: skip
    with pytest.raises(ValueError, match="cannot replace 'x', which depends on the variations"):
        varied.Redefine("x", "3")
    with pytest.raises(ValueError, match="cannot replace 'y', which depends on"):
        varied.Define("y", "x + 1").Redefine("y", "3")
    named = frame.Alias("also", "x")
    assert (named.alias_of("also"), named.alias_of("x")) == ("x", None)
    with pytest.raises(ValueError, match="'also', which is another name for the column 'x'"):
        named.Vary("also", _shifted(-1, 1), ["down", "up"], columns=["x"])


def test_an_alias_made_before_a_vary_follows_the_column_it_names() -> None:
    frame = RDataFrame(10).Define("x", "1").Alias("also", "x")
    varied = frame.Vary("x", _shifted(-1, 1), ["down", "up"], columns=["x"])
    assert variations_for(varied.Sum("also")).items() == [
        ("nominal", 10), ("x:down", 0), ("x:up", 20),
    ]  # fmt: skip


def test_vary_says_what_it_needs_when_it_is_not_given_it() -> None:
    frame = RDataFrame(1).Define("x", "1").Define("y", "2")
    with pytest.raises(ValueError, match="it has none called 'z': Define it before varying it"):
        frame.Vary("z", _shifted(1), ["up"], columns=["x"])
    with pytest.raises(ValueError, match="needs the tags of its variations"):
        frame.Vary("x", _shifted(1), columns=["x"])
    with pytest.raises(ValueError, match="given a column more than once: x, x"):
        frame.Vary(["x", "x"], _shifted(1), ["up"], "both", columns=["x"])
    with pytest.raises(ValueError, match="needs a name for the variation"):
        frame.Vary(["x", "y"], _shifted(1), ["up"], columns=["x"])


class _Tally:
    """A program's own action, as ROOT's ``RActionImpl``: told each entry, and - with a
    ``MakeNew`` - able to be made again for a variation."""

    def __init__(self, result: list[int] | None = None) -> None:
        self.result = [0] if result is None else result
        self.seen = 0

    def Initialize(self) -> None:
        self.seen = 0

    def Exec(self, slot: int, value: float) -> None:
        self.seen += int(value > 7)

    def Finalize(self) -> None:
        self.result[0] = self.seen

    def GetResultPtr(self) -> list[int]:
        return self.result


class _Remade(_Tally):
    """One that says which variations it was asked for another of itself for."""

    def __init__(self, result: list[int] | None = None, asked: list[str] | None = None) -> None:
        super().__init__(result)
        self.asked: list[str] = [] if asked is None else asked

    def MakeNew(self, result: list[int], variation: str) -> _Remade:
        self.asked.append(variation)
        return _Remade(result, self.asked)


class _Named(_Tally):
    def GetActionName(self) -> str:
        return "Tally"


def test_a_programs_own_action_is_made_again_by_its_make_new() -> None:
    frame = RDataFrame(10).Define("x", "rdfentry_ * 1.0")
    varied = frame.Vary("x", _shifted(-5, 5), ["down", "up"], columns=["x"])
    helper = _Remade()
    tallies = variations_for(varied.Book(helper, ["x"]))
    assert helper.asked == ["x:down", "x:up"]
    assert [found[0] for _, found in tallies.items()] == [2, 0, 7]


def test_an_action_that_cannot_be_made_again_says_so_when_it_has_variations() -> None:
    frame = RDataFrame(10).Define("x", "rdfentry_ * 1.0")
    varied = frame.Vary("x", _shifted(-5, 5), ["down", "up"], columns=["x"])
    for helper, called in ((_Tally(), "_Tally"), (_Named(), "Tally")):
        with pytest.raises(Unvariable, match=f"the result of {called} cannot be varied") as told:
            variations_for(varied.Book(helper, ["x"]))
        assert (told.value.helper, told.value.lacking) == (called, "MakeNew")
    with pytest.raises(Unvariable, match="the result of Display cannot be varied"):
        variations_for(varied.Display(["x"]))
    # With no variation to make it again for, nothing is asked of it.
    assert variations_for(frame.Display(["x"])).keys() == ["nominal"]
    assert variations_for(frame.Book(_Tally(), ["x"]))["nominal"] == [2]


class _Batches:
    """What ``Book`` fills a batch at a time, as RooFit's helpers are filled."""

    def __init__(self) -> None:
        self.total = 0.0

    def fill_columns(self, columns: dict[str, Any]) -> None:
        self.total += float(np.sum(columns["x"]))

    def result(self) -> float:
        return self.total


def test_a_batch_filled_helper_and_a_snapshot_are_not_varied(tmp_path: Any) -> None:
    frame = RDataFrame(10).Define("x", "rdfentry_ * 1.0")
    varied = frame.Vary("x", _shifted(-5, 5), ["down", "up"], columns=["x"])
    with pytest.raises(Unvariable, match="the result of _Batches cannot be varied"):
        variations_for(varied.Book(_Batches(), ["x"]))
    written = varied.Snapshot("t", str(tmp_path / "varied.root"), ["x"], lazy=True)
    with pytest.raises(Unvariable, match="the result of Snapshot cannot be varied"):
        variations_for(written)


class _Kept:
    """An object given to ``Fill``: it keeps what it is filled with, and can be emptied."""

    def __init__(self) -> None:
        self.values: list[float] = []

    def Fill(self, value: float) -> None:
        self.values.append(float(value))

    def Reset(self) -> None:
        self.values.clear()


class _NeverEmptied:
    def Fill(self, value: float) -> None:
        """Takes a value and has no way to give it up."""


def test_an_object_filled_is_copied_and_emptied_for_each_variation() -> None:
    """ROOT copies the result for each variation and calls its ``Reset``, since the copy
    may be of an object the nominal loop filled already."""
    frame = RDataFrame(3).Define("x", "rdfentry_ * 1.0")
    varied = frame.Vary("x", _shifted(-5, 5), ["down", "up"], columns=["x"])
    booked = varied.Fill(_Kept(), ["x"])
    assert booked.GetValue().values == [0.0, 1.0, 2.0]
    filled = variations_for(booked)
    assert filled["x:down"].values == [-5.0, -4.0, -3.0]
    assert filled["x:up"].values == [5.0, 6.0, 7.0]
    assert filled["nominal"].values == [0.0, 1.0, 2.0]
    with pytest.raises(Unvariable, match="needs a Reset method") as told:
        variations_for(varied.Fill(_NeverEmptied(), ["x"]))
    assert (told.value.helper, told.value.lacking) == ("Fill", "Reset")


def test_histograms_and_graphs_of_a_varied_column_are_each_their_own() -> None:
    frame = RDataFrame(10).Define("x", "rdfentry_ * 1.0")
    varied = frame.Vary("x", _shifted(-1, 1), ["down", "up"], columns=["x"])
    histograms = variations_for(varied.Histo1D("x", model=("h", "h", 40, -10.0, 30.0)))
    assert [found.mean() for _, found in histograms.items()] == [4.5, 3.5, 5.5]
    assert len({id(found) for _, found in histograms.items()}) == 3
    graphs = variations_for(varied.Graph("x", "x"))
    assert [float(np.mean(found.x)) for _, found in graphs.items()] == [4.5, 3.5, 5.5]
