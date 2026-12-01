"""TPaletteAxis: the colour bar beside a COLZ histogram, which hist022 builds by hand."""

from __future__ import annotations

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.graphics.text import TPaletteAxis


def _histogram(name: str = "h", high: float = 5.0):
    made = ROOT.TH2F(name, name, 4, 0.0, 4.0, 4, 0.0, 4.0)
    made.SetBinContent(1, 1, high)
    return made


def test_the_bar_graduates_over_the_histograms_z_range():
    """ROOT's own constructor call: new TPaletteAxis(4.05, -15, 4.5, 15, h)."""
    histogram = _histogram()
    axis = TPaletteAxis(4.05, -15.0, 4.5, 15.0, histogram)
    assert axis.ClassName() == "TPaletteAxis"
    assert axis.GetHistogram() is histogram
    assert (axis.GetHmin(), axis.GetHmax()) == (0.0, 5.0)
    assert (axis.members["fWmin"], axis.members["fWmax"]) == (0.0, 5.0)
    assert (axis.members["fX1"], axis.members["fY2"]) == (4.05, 15.0)


def test_another_histogram_regraduates_the_bar():
    axis = TPaletteAxis(0.0, 0.0, 1.0, 1.0, _histogram())
    axis.SetHistogram(_histogram("other", 7.0))
    assert axis.GetHistogram().GetName() == "other"
    assert (axis.GetHmin(), axis.GetHmax()) == (0.0, 7.0)
    assert (axis.members["fWmin"], axis.members["fWmax"]) == (0.0, 7.0)


def test_a_flat_histogram_is_widened_so_the_bar_has_a_range():
    """A histogram whose z values are all zero has no range to graduate; it gets one."""
    flat = ROOT.TH2F("flat", "flat", 2, 0.0, 2.0, 2, 0.0, 2.0)
    axis = TPaletteAxis(0.0, 0.0, 1.0, 1.0, flat)
    assert (axis.GetHmin(), axis.GetHmax()) == (0.0, 1.0)


def test_a_bar_with_no_histogram_graduates_zero_to_one():
    axis = TPaletteAxis(0.0, 0.0, 1.0, 1.0)
    assert axis.GetHistogram() is None
    assert (axis.GetHmin(), axis.GetHmax()) == (0.0, 1.0)


def test_the_bar_is_in_the_root_namespace_and_is_an_axis():
    assert ROOT.TPaletteAxis is TPaletteAxis
    assert issubclass(TPaletteAxis, ROOT.TGaxis)
    assert hasattr(ROOT.TGaxis, "SetTitleColor")
