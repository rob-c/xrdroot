"""How the workbench spells a fit's answer: a count, a parameter beside its error, a gap.

The rounding here is not decoration. A reader comparing two side-band studies assumes the last
figure printed is one the fit knows, so a card that says ``background 7885.7 ± 59.3189`` claims
three figures more than a fit's covariance supports, and the note's own sentence - "observed
36,285 · background 7,932 ± 59 · signal 28,353 ± 200" - is written the other way round on
purpose. These tests hold that sentence character for character.
"""

from __future__ import annotations

import pytest

from xrdroot.gui.bench import _format


def test_the_note_s_own_sentence_is_what_the_card_writes() -> None:
    """``observed 36,285 · background 7,932 ± 59 · signal 28,353 ± 200``, to the figure."""
    assert _format.estimate(36_285, 7_932.4, 59.3, 28_352.6, 199.4) == (
        "observed 36,285 · background 7,932 ± 59 · signal 28,353 ± 200"
    )


def test_a_count_is_a_whole_number_grouped_in_threes() -> None:
    """A background of 7,885.7 entries is 7,886 of them, and a reader reads the comma."""
    assert _format.as_count(7_885.7) == "7,886"
    assert _format.as_count(0) == "0"
    assert _format.as_count(1_234_567.0) == "1,234,567"


def test_a_count_smaller_than_ten_keeps_a_figure_after_the_point() -> None:
    """Three entries in a narrow gap is a measurement, and rounding it to one is a yes or no."""
    assert _format.as_count(3.2) == "3.2"
    assert _format.as_count(0.4) == "0.4"


def test_a_count_that_is_not_a_number_is_written_as_no_answer() -> None:
    """A gap whose integral never came out has nothing to group, and an em dash says so."""
    assert _format.as_count(float("nan")) == "—"
    assert _format.as_error(float("inf")) == "—"


@pytest.mark.parametrize(
    ("error", "written"),
    [
        (59.3189, "59"),
        (199.4, "200"),
        (0.44326, "0.44"),
        (4.3, "4.3"),
        (1_234.5, "1,200"),
        (8.27533e-05, "8.3e-05"),
    ],
)
def test_an_error_is_written_to_two_significant_figures(
    error: float, written: str
) -> None:
    """``59`` and not ``59.3189``, ``200`` and not ``199.4``: two figures, and no lost noughts."""
    assert _format.as_error(error) == written


def test_an_error_of_nothing_is_a_nought_and_not_a_blank() -> None:
    """A fit whose gradient is flat answers nought, which is a number and is written as one."""
    assert _format.as_error(0.0) == "0"
    assert _format.as_error(-59.3) == "59"


def test_a_parameter_is_listed_beside_the_error_the_fit_put_on_it() -> None:
    """A number without its error cannot be compared with another study's."""
    assert _format.with_error(5.00104, 0.00760469) == "5.00104 ± 0.00760469"
    assert _format.with_error(3_025.42, None) == "3025.42"


def test_a_peak_s_area_is_listed_as_the_count_it_is_and_not_as_a_parameter() -> None:
    """``Entries in the peak`` has no error, because no formula has an area for a parameter.

    It comes after the fit's own figures too, because it is not one of them: the parameters
    are what was fitted, the figures are what the fit thought of the bins, and the area is
    what the peak turned out to hold.
    """
    rows = _format.fit_rows(
        {"p1": 5.0, "p2": 0.25, "prob": 0.9, _format.ENTRIES: 3_000.0},
        {"p1": 0.01, "p2": 0.005},
    )
    assert rows == (
        ("p1", "5 ± 0.01"),
        ("p2", "0.25 ± 0.005"),
        ("prob", "0.9"),
        (_format.ENTRIES, "3000"),
    )


def test_a_sum_s_rows_carry_root_s_number_beside_the_shape_s_own_word() -> None:
    """``Mean (p1)``: ROOT numbers a sum's parameters, and the shape has a name for each.

    A shape fitted alone carries no bracket, because ROOT's own printout already names it and
    there is no second term for the number to be told apart from.
    """
    names = {"p1": _format.row_name("Mean", 1, True), "p4": _format.row_name("Slope", 4, True)}
    assert _format.fit_rows({"p1": 5.0, "p4": -0.4}, {"p1": 0.01, "p4": 0.003}, names) == (
        ("Mean (p1)", "5 ± 0.01"),
        ("Slope (p4)", "-0.4 ± 0.003"),
    )
    assert _format.row_name("Mean", 1, False) == "Mean"
    assert _format.row_name("p0", 3, True) == "p0 (p3)"
