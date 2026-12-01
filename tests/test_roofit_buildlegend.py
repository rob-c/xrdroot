"""``RooPlot::BuildLegend``: a legend of everything drawn on the frame, as ROOT builds one.

ROOT's own legend is unfilled and borderless at ``(0.5, 0.7, 0.9, 0.9)``, an entry per item
the frame holds, labelled by each item's title - a plotted density's curve is titled
``Projection of <its title>``, so that is what the legend says, and rs302 draws exactly
this legend on its prior. The engine's stand-in records the same; the kit's ``TLegend``
draws it.
"""

from __future__ import annotations

from typing import Any

import pytest

from xrdroot.roofit.pdfs.basic import RooUniform
from xrdroot.roofit.plot.frame import LEGEND, Legend, set_legend
from xrdroot.roofit.variables import RooRealVar

#: What a plotted density's curve is titled, as ``RooCurve`` titles its projections.
CURVE_TITLE = "Projection of a uniform density"


def framed() -> tuple[Any, Any]:
    """A frame with a uniform density drawn on it, over ``x``."""
    x = RooRealVar("x", "x", 0.0, 1.0)
    frame = x.frame()
    pdf = RooUniform("u", "a uniform density", x)
    pdf.plotOn(frame)
    return frame, pdf


def test_the_stand_in_records_the_legend_a_frame_builds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the kit, ``BuildLegend`` is the corners, one entry per item, unfilled.

    The test sets the stand-in itself: the kit installs its own legend at import,
    and a whole suite's run has imported it long before this file ran.
    """
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr("xrdroot.roofit.plot.frame.LEGEND", [Legend])
    frame, _pdf = framed()
    legend = frame.BuildLegend()
    assert isinstance(legend, Legend)
    assert legend.corners == (0.5, 0.7, 0.9, 0.9)
    assert legend.attributes == {"BorderSize": 0, "FillStyle": 0}
    assert [entry[1] for entry in legend.entries] == [CURVE_TITLE]
    legend.Draw()  # the stand-in draws nothing
    with pytest.raises(AttributeError):
        legend.GetListOfPrimitives()  # a stand-in only answers the words that dress it


def test_the_kits_legend_carries_the_frames_entries_by_title() -> None:
    """``import ROOT`` and the legend the frame builds is a ``TLegend``."""
    import xrdroot.pyroot.roofit  # noqa: F401 - installs the kit's TLegend as the legend
    from xrdroot.pyroot.roofit import _legend

    set_legend(_legend())  # the import wires it once; a suite's run needs it wired now
    frame, _pdf = framed()
    legend = frame.BuildLegend()
    entries = legend.GetListOfPrimitives()
    assert legend.ClassName() == "TLegend"
    assert [entry.GetLabel() for entry in entries] == [CURVE_TITLE]
    assert legend.members["fBorderSize"] == 0 and legend.members["fFillStyle"] == 0


def test_a_replaced_legend_maker_is_what_buildlegend_builds_with() -> None:
    """``set_legend`` decides what a legend is, as the kit installs its own."""

    class Box:
        def __init__(self, *corners: float) -> None:
            self.corners = tuple(corners)

        def __getattr__(self, name: str) -> Any:
            if name.startswith("Set"):
                return lambda value: None
            raise AttributeError(name)

        def AddEntry(self, *_args: Any) -> None:
            """An entry, which a box with no drawing says nothing of."""

    frame, _pdf = framed()
    installed = LEGEND[0]
    set_legend(Box)
    try:
        assert frame.BuildLegend().corners == (0.5, 0.7, 0.9, 0.9)
    finally:
        set_legend(installed)
