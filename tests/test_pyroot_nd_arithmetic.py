"""``THnBase`` histograms added, merged, multiplied and divided, bin for bin as ROOT's are.

``data/thnbase_arithmetic.txt`` is what ROOT 6.40.04 printed on macOS ARM64 for the histograms
:func:`_results` makes: the entries and sums of each, then its bins that hold anything, each
with its squared error. Every digit is asserted, on every machine, with products and sums
fused as that one fuses them.
"""

from __future__ import annotations

from array import array
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import xrdroot.pyroot as R

REFERENCE = Path(__file__).parent / "data" / "thnbase_arithmetic.txt"
BINS, LOW, HIGH = array("i", [3, 2]), array("d", [0, -1]), array("d", [3, 1])


def _made(kind: Any, seed: int, count: int, top: float) -> Any:
    """``count`` fills drawn from ``seed``, some out of range: weighted up to ``top``, and
    with errors, where there is a ``top``."""
    made = kind("made", "made", 2, BINS, LOW, HIGH)
    random = R.TRandom3(seed)
    if top:
        made.Sumw2()
    for _ in range(count):
        at = array("d", [random.Uniform(-0.3, 3.2), random.Uniform(-1.2, 1.1)])
        made.Fill(at, random.Uniform(0.2, top) if top else 1.0)
    return made


def _operations(kind: Any, a: Callable[[], Any], b: Any) -> Iterator[tuple[str, Any]]:
    """The histogram ``a`` makes, after each operation with ``b``."""
    for name, change in {
        "mult": lambda h: h.Multiply(b),
        "func": lambda h: h.Multiply(R.TF2("f2", "0.3+x-y", 0.2, 2.7, -1, 1), 1.7),
        "div": lambda h: h.Divide(b),
        "quot": lambda h: h.Divide(a(), b, 1.0, 1.0, ""),
        "quot c": lambda h: h.Divide(a(), b, 1.3, 0.7, ""),
        "bin": lambda h: h.Divide(b, _sum(a(), b), 1.0, 1.0, "B"),
        "add": lambda h: h.Add(b, -0.37),
        "merge": lambda h: h.Merge([b, R.TNamed("nn", "x"), a()]),
    }.items():
        histogram = a()
        change(histogram)
        yield name, histogram
    other = kind("w", "w", 2, array("i", [2, 5]), array("d", [-1, -2]), array("d", [4, 2]))
    other.RebinnedAdd(b, 1.1)
    yield "rebinned", other
    flat = R.TH2D("flat", "", 3, 0, 3, 2, -1, 1)
    for given in ((0.5, 0.5, 2.5), (2.5, 0.5), (9, 9)):
        flat.Fill(*given)
    histogram = a()
    histogram.Add(flat, 1.3)
    yield "th2", histogram


def _sum(histogram: Any, other: Any) -> Any:
    histogram.Add(other, 2.0)
    return histogram


def _lines(title: str, h: Any) -> Iterator[list[Any]]:
    """A histogram's sums, then each bin of it that holds anything."""
    axes = range(h.GetNdimensions())
    sums = [(h.GetSumwx(d), h.GetSumwx2(d)) for d in axes] if h.GetCalculateErrors() else []
    count = [h.GetNbins()] if isinstance(h, R.THnSparse) else []
    weights = [h.GetSumw(), h.GetSumw2()]
    yield [*title.split(), *count, h.GetEntries(), h.GetCalculateErrors(), *weights,
           *(number for pair in sums for number in pair)]  # fmt: skip
    at = array("i", [0, 0])
    for bin in range(h.GetNbins()):
        value, error2 = h.GetBinContent(bin, at), h.GetBinError2(bin)
        if value or error2:
            yield [*at, value, error2]


def _results() -> Iterator[list[Any]]:
    for name, kind, errors in (
        ("SF", R.THnSparseF, (True, True)), ("SF", R.THnSparseF, (False, True)),
        ("D", R.THnD, (True, True)), ("D", R.THnD, (False, False)),
    ):  # fmt: skip
        mine, its = errors
        b = _made(kind, 5, 14, 2.3 if its else 0.0)
        a = lambda: _made(kind, 3, 25, 1.9 if mine else 0.0)  # noqa: B023, E731
        for operation, histogram in _operations(kind, a, b):
            yield from _lines(f"{name} {mine} {its} {operation}", histogram)


def _word(word: Any) -> str:
    """A word, or a number to its last digit: a whole one the same counted or measured."""
    try:
        return repr(float(word))
    except ValueError:
        return str(word)


def test_every_operation_makes_the_bins_errors_and_sums_root_makes(fused):
    plain = str.maketrans("", "", "'()[],")
    expected = [
        [_word({"True": 1, "False": 0}.get(word, word)) for word in line.translate(plain).split()]
        for line in REFERENCE.read_text().splitlines()
    ]
    found = [[_word({"True": 1, "False": 0}.get(word, word)) for word in line]
             for line in _results()]  # fmt: skip
    assert found == expected


def test_an_efficiency_of_one_has_no_error():
    every = _made(R.THnSparseD, 3, 25, 1.9)
    made = _made(R.THnSparseD, 5, 3, 0.0)
    made.Divide(every, every, 1.0, 1.0, "B")
    assert made.GetNbins() == every.GetNbins()
    assert {made.GetBinContent(bin) for bin in range(made.GetNbins())} == {1.0}
    assert {made.GetBinError(bin) for bin in range(made.GetNbins())} == {0.0}


def test_a_division_by_nothing_is_zero_and_warned_of_once(capfd):
    every, some = _made(R.THnSparseD, 3, 25, 0.0), _made(R.THnSparseD, 5, 3, 0.0)
    every.Divide(some)
    made = _made(R.THnD, 3, 5, 0.0)
    made.Divide(_made(R.THnD, 3, 25, 0.0), _made(R.THnD, 5, 3, 0.0))
    made.Divide(some, some, 1.0, 0.0)
    empty = "has empty bins - division by zero! Setting bin to 0."
    assert capfd.readouterr().err.splitlines() == [
        f"Warning in <THnSparseT<TArrayD>::Divide(h)>: Histogram h {empty}",
        f"Warning in <THnT<double>::Divide(h1, h2)>: Histogram h2 {empty}",
        "Error in <THnT<double>::Divide>: Coefficient of dividing histogram cannot be zero",
    ]


def test_histograms_of_other_axes_are_left_out_with_roots_warning(capfd):
    made = _made(R.THnD, 3, 5, 0.0)
    line = R.THnD("o", "o", 1, array("i", [3]), array("d", [0]), array("d", [1]))
    finer = R.THnD("o", "o", 2, array("i", [3, 9]), array("d", [0, 0]), array("d", [1, 1]))
    made.Divide(line)
    made.RebinnedAdd(line)
    made.Multiply(line)
    made.Divide(made, finer)
    made.Add(None)
    assert made.GetEntries() == 5
    dimensions = "Different number of dimensions, cannot carry out operation on the histograms"
    bins = "Different number of bins on axis 1, cannot carry out operation on the histograms"
    assert capfd.readouterr().err.splitlines() == [
        f"Warning in <THnT<double>::Divide>: {dimensions}",
        f"Warning in <THnT<double>::RebinnedAdd>: {dimensions}",
        f"Warning in <THnT<double>::Multiply>: {dimensions}",
        f"Warning in <THnT<double>::Divide>: {bins}",
        "Error in <THnBase::Add>: Input parameter `hist` is null, no histogram was provided",
    ]


def test_a_merge_answers_the_entries_and_no_list_answers_none(capfd):
    made = _made(R.THnSparseD, 3, 25, 0.0)
    assert made.Merge(R.TList()) == 25
    assert made.Merge(None) == 0
    assert made.Merge([R.TNamed("nn", "x"), _made(R.THnSparseD, 5, 14, 0.0)]) == 39
    assert capfd.readouterr().err == (
        "Error in <THnSparseT<TArrayD>::Merge>: Object named nn is not THnBase! Skipping it.\n"
    )


def test_a_function_says_whether_a_point_is_in_its_range():
    line = R.TF1("f1", "x", 0, 1)
    solid = R.TF3("f3", "x+y+z", 0, 1, 0, 2, 0, 3)
    assert line.IsInside([1.0])
    assert not line.IsInside([1.01])
    assert solid.IsInside([0.5, 1, 3])
    assert not solid.IsInside([0.5, 1, 3.1])
    assert not solid.IsInside([0.5, -0.1, 1])
