"""The unfolding classes - ``TUnfold`` and its family, ``TSVDUnfold`` - against ROOT's own.

``tests/data/unfold_reference.C`` drives every class through its interface and prints each
histogram, graph, scheme and document they answer with; ``unfold_edges.C`` takes the rarer
paths, and prints what is complained of. The ``.txt`` of each is what ROOT 6.40.04, configured
with ``unfold=ON``, printed on arm64; the macros are run here and held to that line by line.
"""

from __future__ import annotations

import contextlib
import io
import pathlib
import re

import pytest

from xrdroot.cint import run

DATA = pathlib.Path(__file__).parent / "data"

#: A number in a line of the output.
NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*(?:[eE][-+]?\d+)?|nan|inf)")

#: How far a number may be from ROOT's, as a part of the largest on its line. The results are
#: solutions of linear systems, which the inversion here and ROOT's sparse one round apart by
#: the systems' condition - up to some 1e6 - times the last place of a double.
CLOSE = 1e-9


def numbers(line: str) -> list[float]:
    """The numbers a line of the output holds."""
    return [float(found) for found in NUMBER.findall(line)]


@pytest.mark.parametrize(
    ("macro", "reference"),
    [("unfold_reference.C", "unfold-6.40.txt"), ("unfold_edges.C", "unfold-edges-6.40.txt")],
)
def test_the_unfolding_classes_answer_what_roots_do(macro, reference, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # the macros write files
    held = io.StringIO()
    with contextlib.redirect_stdout(held):
        run(DATA / macro)
    printed = held.getvalue().splitlines()
    expected = (DATA / reference).read_text(encoding="utf-8").splitlines()
    assert [NUMBER.sub("#", line) for line in printed] == [
        NUMBER.sub("#", line) for line in expected
    ]
    for ours, theirs in zip(printed, expected, strict=True):
        wanted = numbers(theirs)
        size = max(map(abs, wanted), default=0.0)
        assert numbers(ours) == pytest.approx(wanted, rel=0, abs=CLOSE * size), theirs
