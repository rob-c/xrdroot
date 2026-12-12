"""``TF1Convolution`` as ROOT 6.40.04 has it: its ranges, parameters, messages and both ways.

The numbers are what a macro printed of the same functions. The transforms are FFTW's in ROOT
and NumPy's here, which round differently in the last place or two, so they are to 1e-13.
"""

from __future__ import annotations

import math

import pytest

import xrdroot.pyroot as ROOT

REL = 1e-13


@pytest.fixture
def bells():
    first = ROOT.TF1("g1", "exp(-x*x)", -5, 5)
    second = ROOT.TF1("g2", "[0]*exp(-[1]*x*x)", -5, 5)
    second.SetParameters(2, 1)
    return first, second


@pytest.mark.parametrize(
    ("fft", "values", "later"),
    [
        (False, [5.4027851586732698, 4.7914005783691245, 1.5064172034190477], 4766.8124312791688),
        (True, [5.6145426968032455, 4.7986094977037972, 2.582031199633823], 4136.8071072416651),
    ],
)
def test_an_exponential_is_smeared_by_a_gaussian_both_ways(fft, values, later) -> None:
    made = ROOT.TF1Convolution("expo", "gaus", -1, 6, fft)
    assert [made.GetParName(i) for i in range(made.GetNpar())] == [
        "Constant", "Slope", "Mean", "Sigma",
    ]  # fmt: skip
    made.SetNofPointsFFT(1000)
    made.SetNofPointsFFT(-3)  # which is no count, and leaves the last
    found = [made([x], [1, -0.3, 0, 1]) for x in (0.0, 1.234, 4.9)]
    assert found == pytest.approx(values, rel=REL)
    assert made([0.0], [7.3, 0.07, -2.2, 1.1]) == pytest.approx(later, rel=REL)


def test_a_range_is_widened_for_a_transform_unless_two_names_gave_it(bells) -> None:
    assert ROOT.TF1Convolution(*bells).GetRange() == (-6, 6)
    assert ROOT.TF1Convolution(*bells, False).GetRange() == (-5, 5)
    assert ROOT.TF1Convolution(*bells, -5, 5).GetRange() == (-6, 6)
    assert ROOT.TF1Convolution(*bells, -5, 5, useFFT=False).GetRange() == (-5, 5)
    assert ROOT.TF1Convolution("expo*gaus", -5, 5).GetRange() == (-6, 6)
    made = ROOT.TF1Convolution("expo", "gaus", -5, 5)
    low, high = [0.0], [0.0]
    made.GetRange(low, high)
    assert (low, high) == ([-5.0], [5.0])
    made.SetExtraRange(-1)
    made.SetExtraRange(0.5)
    assert (made.GetXmin(), made.GetXmax()) == (-10, 10)


def test_the_widening_is_set_for_every_one_made_afterwards(bells) -> None:
    assert ROOT.TF1Convolution.SetDefaultExtraRange(0.2) == 0.1
    try:
        assert ROOT.TF1Convolution(*bells).GetRange() == (-7, 7)
    finally:
        assert ROOT.TF1Convolution.SetDefaultExtraRange(0.1) == 0.2


def test_the_whole_line_is_integrated_over_but_not_transformed(bells, capsys) -> None:
    whole = ROOT.TF1Convolution(*bells, 3.0, 1.0, False)
    assert whole.GetRange() == (-math.inf, math.inf)
    assert whole([0.5]) == pytest.approx(2.2120916882928263, rel=REL)
    made = ROOT.TF1Convolution("expo", "gaus")
    assert made.GetRange() == pytest.approx((-1.2, 1.2), rel=1e-15)
    half = ROOT.TF1Convolution(*bells)
    half.SetRange(-math.inf, 3)
    assert half.GetRange() == pytest.approx((-5.8, 3.8), rel=1e-15)
    half.SetRange(2, 1)
    begun = (
        "Info in <TF1Convolution::TF1Convolution>: Using default range [-inf, inf] for "
        "TF1Convolution"
    )
    replaced = (
        "Warning in <TF1Convolution::TF1Convolution::SetRange()>: In FFT mode, range can not be "
        "infinite. Infinity has been replaced by range of first function plus a bufferzone to "
        "avoid spillover."
    )
    refused = "Warning in <TF1Convolution::SetRange>: Invalid range: 2.000000 >= 1.000000"
    said = capsys.readouterr().err.splitlines()
    assert said == [begun, begun, replaced, replaced, refused]


def test_the_samples_are_made_again_when_their_number_or_a_parameter_changes() -> None:
    made = ROOT.TF1Convolution("gaus * gaus", -3, 3)
    assert (made.GetNpar(), made.GetParName(0), made.GetParName(4)) == (5, "Constant", "Sigma")
    assert made([0.5], [1, 0, 1, 0, 1]) == pytest.approx(1.6647528191163712, rel=REL)
    made.SetNofPointsFFT(501)
    assert made.Eval(0.5) == pytest.approx(1.6617304805600046, rel=REL)
    made.SetParameters(2, 0, 1, 0, 1)
    made.Update()
    assert made.Eval([0.5, 0.5]).tolist() == pytest.approx([2 * 1.6617304805600046] * 2, rel=REL)


def test_formulas_root_does_not_know_by_name_are_functions_of_their_own() -> None:
    made = ROOT.TF1Convolution("[0]*x", "exp(-[0]*x)", 0, 2, False)
    assert [made.GetParName(0), made.GetParName(1)] == ["p0", "p0"]
    assert made([0.5], [2, 0.5]) == pytest.approx(6.230406264571239, rel=REL)
    held = ROOT.TF1("held", made, 0.0, 2.0, made.GetNpar())
    held.SetParameters(1.0, 2.0)
    assert held.Eval(0.5) == pytest.approx(15.156122552683611, rel=REL)


def test_one_function_is_not_convolved(bells) -> None:
    for given in ((), ("expo",), (bells[0],), (bells[0], 1.0, 2.0)):
        with pytest.raises(ValueError, match="needs two functions"):
            ROOT.TF1Convolution(*given)
