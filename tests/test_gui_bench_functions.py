"""The function explorer's table, and the C++ an exported macro writes from it.

The table claims three things that a reader of a result card depends on: that ROOT's own name
for a shape is the name the macro says, that ROOT's names for its parameters are the names the
card lists, and that the shape itself is ROOT's. Each is checked against ``TFormula`` - the
engine's, which is ROOT's own text, statement for statement - so that a table entry cannot
quietly stop being the function ROOT fits.
"""

from __future__ import annotations

import pytest

from xrdroot.function import Function
from xrdroot.gui.bench import functions

#: What ROOT 6.40.04 itself answers for each shape's parameters, read from the oracle with
#: ``TF1 f(name, name); for (i) f.GetParName(i)``. ROOT *names* the parameters of a shape it
#: has words for and *numbers* the rest, which is why a Breit-Wigner's are ``p0`` to ``p2``
#: while the Gaussian's beside it are ``Constant``, ``Mean`` and ``Sigma``: the tile's name is
#: only right if it is this one, so this table is the one the workbench's is checked against.
ROOT_NAMES: dict[str, tuple[str, ...]] = {
    "gaus": ("Constant", "Mean", "Sigma"),
    "landau": ("Constant", "MPV", "Sigma"),
    "crystalball": ("Constant", "Mean", "Sigma", "Alpha", "N"),
    "breitwigner": ("p0", "p1", "p2"),
    "expo": ("Constant", "Slope"),
    "pol0": ("p0",),
    "pol1": ("p0", "p1"),
    "pol2": ("p0", "p1", "p2"),
    "pol3": ("p0", "p1", "p2", "p3"),
}


@pytest.mark.parametrize("shape", functions.FUNCTIONS, ids=lambda one: one.root)
def test_every_shape_lists_root_s_own_names_for_its_parameters(
    shape: functions.Function,
) -> None:
    """The names the result card lists are the ones ``TFormula`` answers, shape by shape."""
    assert shape.parameters == ROOT_NAMES[shape.root]


def test_the_table_holds_the_shapes_this_check_knows_and_no_other() -> None:
    """A tenth shape would be one whose names nothing here has ever read off ROOT."""
    assert {one.root for one in functions.FUNCTIONS} == set(ROOT_NAMES)


@pytest.mark.parametrize("shape", functions.FUNCTIONS, ids=lambda one: one.root)
def test_the_engine_reads_the_shape_the_table_says_it_is(
    shape: functions.Function,
) -> None:
    """ROOT's parameter names and ROOT's own formula, both read back out of ``TFormula``.

    The table is only a table: what a fit of ``gaus`` reports is the engine's reading of
    ROOT's own text, so the two have to agree on the names and on the shape itself.
    """
    root = Function(shape.root, shape.root, range=(0.0, 1.0))
    assert root.parameter_names == shape.parameters
    assert root.formula == shape.text


def test_the_table_offers_four_peaks_and_the_five_shapes_a_whole_distribution_is(
) -> None:
    """The tiles are the note's: four ways to be a resonance, and what it may stand on."""
    peaks = [one for one in functions.FUNCTIONS if one.kind == "peak"]
    smooth = [one for one in functions.FUNCTIONS if one.kind == "smooth"]
    assert [one.root for one in peaks] == ["gaus", "landau", "crystalball", "breitwigner"]
    assert [one.root for one in smooth] == ["expo", "pol0", "pol1", "pol2", "pol3"]


def test_a_peak_stands_on_a_background_root_writes_as_a_numbered_sum() -> None:
    """``gaus(0)+pol1(3)``: the peak owns p0..p2 and the line's own numbering starts at three."""
    assert functions.formula("Gaussian") == "gaus(0)+pol1(3)"
    assert functions.formula("Gaussian", "an exponential") == "gaus(0)+expo(3)"
    assert functions.formula("Gaussian", "a parabola") == "gaus(0)+pol2(3)"
    assert functions.formula("Crystal Ball", "a line") == "crystalball(0)+pol1(5)"


def test_a_peak_standing_on_nothing_is_the_peak_alone() -> None:
    """A background is a choice, and one of the choices is that there is not one."""
    assert functions.formula("Gaussian", "nothing") == "gaus"
    assert functions.formula("Landau", "") == "landau"


def test_a_smooth_function_has_nothing_to_stand_on() -> None:
    """A line is a description of the whole distribution, so a background under it is nonsense."""
    assert functions.formula("Exponential", "a line") == "expo"
    assert functions.formula("Cubic", "a parabola") == "pol3"


def test_a_shape_is_found_by_either_of_its_two_names() -> None:
    """The menu says "Crystal Ball" and the macro says ``crystalball``, and both are the shape."""
    assert functions.shape_of("Gaussian") is functions.FUNCTIONS[0]
    assert functions.shape_of("landau") is functions.FUNCTIONS[1]
    assert functions.shape_of("not a shape at all") is None


def test_a_background_is_found_by_the_menus_words_or_by_root_name() -> None:
    """``a line`` and ``pol1`` are one background, and no background at all is the first entry."""
    assert functions.stand_of("a line") is functions.STANDS[1]
    assert functions.stand_of("expo") is functions.STANDS[2]
    assert functions.stand_of("nothing") is functions.STANDS[0]
    assert functions.stand_of("something else") is None


def test_every_tile_is_a_shape_and_the_formula_that_makes_it() -> None:
    """A face draws nine tiles: each shape once, each standing on the same background."""
    offered = functions.offered("an exponential")
    assert len(offered) == len(functions.FUNCTIONS)
    assert offered[0] == (functions.FUNCTIONS[0], "gaus(0)+expo(3)")


def test_the_terms_of_a_numbered_sum_are_the_shapes_and_where_each_starts() -> None:
    """``gaus(0)+pol1(3)`` is two shapes, and the three is what the second term's numbering is."""
    found = functions.terms_of("gaus(0) + pol1(3)")
    assert found is not None
    assert [(one.root, at) for one, at in found] == [("gaus", 0), ("pol1", 3)]
    assert functions.terms_of("[0]*exp(-x/[1])") is None
    assert functions.terms_of("nonsense(0)+gaus(2)") is None


def test_a_parameter_past_a_peaks_three_starts_where_the_table_says() -> None:
    """A Crystal Ball's tail slope and power are not readable off a histogram, and nought is
    a value the shape is not defined at."""
    crystal = functions.shape_of("Crystal Ball")
    assert crystal is not None and crystal.beyond() == (1.5, 5.0)
    gaussian = functions.shape_of("Gaussian")
    assert gaussian is not None and gaussian.beyond() == ()


def test_root_formula_text_becomes_the_cpp_a_macro_rejects_the_gaps_with() -> None:
    """ROOT's ``[Name]`` becomes a parameter slot and its ``x`` the first coordinate."""
    assert functions.cpp_of("expo") == "exp(p[0]+p[1]*x[0])"
    assert functions.cpp_of("gaus(0)+pol1(3)") == (
        "p[0]*exp(-0.5*((x[0]-p[1])/p[2])*((x[0]-p[1])/p[2])) + (p[3]+p[4]*x[0])"
    )
    assert functions.cpp_of("crystalball(0)+pol1(5)") == (
        "p[0]*ROOT::Math::crystalball_function(x[0],p[3],p[4],p[2],p[1]) + (p[5]+p[6]*x[0])"
    )


def test_a_formula_a_reader_typed_becomes_the_same_cpp_by_its_own_numbering() -> None:
    """``[0]*exp(-x/[1]) + [2]`` is three parameters, and ROOT numbers them as they appear."""
    assert functions.cpp_of("[0]*exp(-x/[1]) + [2]") == "p[0]*exp(-x[0]/p[1])+p[2]"


def test_a_shape_whose_text_root_cannot_compile_is_not_translated() -> None:
    """A term the table does not know, and a formula with no parameters, are both ``None``.

    ``x`` is left alone where it is part of a longer name: ``exp`` is a function and ``x[0]``
    inside it would be a different one.
    """
    assert functions.cpp_of("nonsense(0)+gaus(2)") is None
    assert functions.cpp_of("x*x") is None
    assert functions.cpp_of("[0]*TMath::Exp(-x/[1])") == "p[0]*TMath::Exp(-x[0]/p[1])"


def test_a_formula_the_table_does_not_hold_is_offered_as_what_it_is() -> None:
    """A reader who typed a formula gets their formula back, which is how one is reachable."""
    assert functions.formula("[0]*exp(-x/[1])") == "[0]*exp(-x/[1])"


def test_a_shape_text_with_a_parameter_the_sum_does_not_number_is_not_translated() -> None:
    """A formula whose text names a parameter nothing supplies cannot become C++ at all."""
    assert functions._substituted("[Nope]*x", {}) is None
