"""The response matrix, as a histogram of migrations gives it, and the conditions put on the truth.

A migration histogram counts simulated events by where they were generated and where they were
measured, with what was not measured at all in the flow bins of the measured axis. Dividing each
truth bin's row by its sum makes the probabilities an unfolding works with. A truth bin no event
was measured from cannot be unfolded, so it is left out, and every histogram's bin number is
translated to the matrix's and back.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import cached_property
from itertools import groupby

import numpy as np

from .inversion import Matrix, Report, quiet
from .systematics import MatrixErrors

__all__ = ["CURVATURE", "DERIVATIVE", "MIXED", "NO_CONDITIONS", "SIZE", "Conditions", "Response"]

#: What the conditions hold down: nothing, the truth's size, its slope, its curvature, or a mix.
NO_CONDITIONS, SIZE, DERIVATIVE, CURVATURE, MIXED = range(5)


def _ranges(bins: Sequence[int]) -> str:
    """Bin numbers as a message lists them, runs of neighbours joined: `` 0 4-7``."""
    text = ""
    for _, run in groupby(enumerate(bins), lambda pair: pair[1] - pair[0]):
        members = [number for _, number in run]
        text += f" {members[0]}" + (f"-{members[-1]}" if len(members) > 1 else "")
    return text


def _flow_note(under: bool, over: bool) -> str:
    """What the count of truth bins says about the flow bins among them."""
    if under and over:
        return " (includes 2 underflow/overflow bins)"
    if under or over:
        return f" (includes 1 {'under' if under else 'over'}flow bin)"
    return ""


class Response:
    """A migration histogram as probabilities, with its truth bins' numbers and its errors."""

    def __init__(self, counts: Matrix, squares: Matrix, report: Report = quiet) -> None:
        """Read ``counts`` and the squares of their errors.

        Both have a row for each measured bin and a column for each truth bin, flow bins
        included along both.
        """
        seen = (counts[1:-1] != 0.0).any(axis=0)
        #: The histogram bin of each truth bin that can be unfolded.
        self.bins = np.flatnonzero(seen)
        #: The truth bin of each histogram bin, ``-1`` for those that cannot be.
        self.index = np.full(len(seen), -1)
        self.index[self.bins] = np.arange(len(self.bins))
        kept, self._squares = counts[:, self.bins], squares[:, self.bins]
        #: What was generated in each truth bin, measured or not.
        self.totals = kept[1:-1].sum(axis=0) + (kept[0] + kept[-1])
        #: The migrations to below and above the measured range.
        self.outside = kept[[0, -1]]
        self.matrix = kept[1:-1] / self.totals
        self._describe(report)

    @property
    def measured(self) -> int:
        """How many measured bins there are."""
        return len(self.matrix)

    @property
    def truths(self) -> int:
        """How many truth bins can be unfolded."""
        return len(self.bins)

    def _describe(self, report: Report) -> None:
        """Say which truth bins are left out, and whether there are data enough for the rest."""
        missing = np.flatnonzero(self.index < 0).tolist()
        under, over = bool(self.index[0] >= 0), bool(self.index[-1] >= 0)
        if missing and len(missing) == 2 - under - over:
            report("Info", "TUnfold", "underflow and overflow bin do not depend on the input data")
        elif missing:
            report("Warning", "TUnfold", f"{len(missing)} output bins do not depend on the input "
                                         f"data {_ranges(missing)}")  # fmt: skip
        ny, nx = self.measured, self.truths
        report("Info", "TUnfold", f"{ny} input bins and {nx} output bins{_flow_note(under, over)}")
        if ny <= nx:
            report("Error" if ny < nx else "Warning", "TUnfold",
                   f"too few (ny={ny}) input bins for nx={nx} output bins")  # fmt: skip

    @cached_property
    def errors(self) -> MatrixErrors | None:
        """The matrix's statistical errors, unless the histogram has none."""
        relative = self._squares / self.totals**2
        if not (relative[1:-1] > 0.0).any():
            return None
        return MatrixErrors(relative[1:-1], relative.sum(axis=0))

    def changed(self, counts: Matrix, shift: bool = False, relative: bool = False) -> Matrix:
        """How far the probabilities move for another histogram of the same migrations.

        ``counts`` is that histogram itself, or - ``shift`` - what is added to this one, or -
        ``relative`` - what fraction of this one is.
        """
        given = counts[:, self.bins]
        if shift or relative:
            own = np.vstack([self.outside[:1], self.matrix * self.totals, self.outside[1:]])
            given = own * (1.0 + given) if relative else given + own
        sums = given.sum(axis=0)
        usable = sums > 0.0
        shares = given[1:-1] / np.where(usable, sums, 1.0)
        return np.asarray(np.where(usable, shares - self.matrix, 0.0))


class Conditions:
    """The rows of the matrix ``L`` whose product with the truth the regularisation holds down."""

    def __init__(self, response: Response, report: Report = quiet) -> None:
        self._response = response
        self._report = report
        self._rows: list[Matrix] = []
        self.mode = NO_CONDITIONS

    @property
    def matrix(self) -> Matrix:
        """``L``: a row for each condition, and one that is empty where there are none."""
        return np.array(self._rows or [np.zeros(self._response.truths)])

    def add(self, terms: Sequence[tuple[int, float]]) -> bool:
        """One more condition, of histogram bins and their factors: whether it could be put.

        It cannot where one of its bins is not unfolded. A negative bin number is no bin.
        """
        row = np.zeros(self._response.truths)
        for number, factor in terms:
            if number < 0:
                continue
            at = self._response.index[self._checked(number)]
            if at < 0:
                return False
            row[at] = factor
        self._rows.append(row)
        return True

    def _checked(self, number: int) -> int:
        """A histogram bin there is - which for one past the end is the first, as it is to the
        checked array ROOT looks it up in."""
        size = len(self._response.index)
        if number < size:
            return number
        self._report("Error", "operator[]", f"index {number} out of bounds (size: {size})")
        return 0

    def _hold(self, mode: int, terms: Sequence[tuple[int, float]]) -> int:
        """A condition of one kind, remembered for :attr:`mode`: one if it was refused."""
        if self.mode not in (NO_CONDITIONS, mode):
            self.mode = MIXED
        elif self.mode == NO_CONDITIONS:
            self.mode = mode
        return 0 if self.add(terms) else 1

    def size(self, number: int, scale: float = 1.0) -> int:
        """Hold down one bin."""
        return self._hold(SIZE, [(number, scale)])

    def derivative(self, left: int, right: int, scale: float = 1.0) -> int:
        """Hold down the difference of two bins."""
        return self._hold(DERIVATIVE, [(left, -scale), (right, scale)])

    def curvature(self, left: int, centre: int, right: int, below: float = 1.0,
                  above: float = 1.0) -> int:  # fmt: skip
        """Hold down the difference of two differences."""
        return self._hold(
            CURVATURE, [(left, -below), (centre, below + above), (right, -above)]
        )

    def row(self, start: int, step: int, count: int, mode: int) -> int:
        """One kind of condition along ``count`` bins ``step`` apart: how many were refused."""
        holds: dict[int, Callable[..., int]] = {
            SIZE: self.size, DERIVATIVE: self.derivative, CURVATURE: self.curvature
        }  # fmt: skip
        hold = holds[mode]
        reach = mode - SIZE
        return sum(
            hold(*(start + step * (at + ahead) for ahead in range(reach + 1)))
            for at in range(count - reach)
        )
