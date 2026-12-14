"""ROOT's graphics, in batch mode: canvases, pads, styles, colours, text, shapes and legends.

    >>> import xrdroot.pyroot as ROOT                                   # doctest: +SKIP
    >>> c = ROOT.TCanvas("c", "c", 800, 600)                            # doctest: +SKIP
    >>> c.Divide(2, 1); c.cd(1); h.Draw("E1")                           # doctest: +SKIP
    >>> ROOT.gStyle.SetOptStat(0); c.SaveAs("c.png")                    # doctest: +SKIP

A pad drawn here is kept as a saved one is read, and drawn by the same
code, :mod:`xrdroot.canvas`, as a canvas ROOT saved: what it holds, by the
option each was drawn with, and what ROOT adds when it paints - frame,
title, stats box - made from ``gStyle`` as ``THistPainter`` makes them.
Importing this installs the hook ``TObject::Draw`` calls, so drawing any
object puts it on the current pad.
"""

from __future__ import annotations

import atexit
from typing import Any

from ...image import Image
from ..core.wrapping import register
from . import alone as alone  # teaches the kit a drawing in a file of its own
from . import hook
from . import padfile as padfile  # teaches the writer what a pad is written as
from . import padread as padread  # and the reader what a canvas read is
from .canvas import TCanvas
from .colors import PALETTE_NUMBERS, TColor
from .compare import compare_images
from .contextmenu import TContextMenu
from .curly import TCurlyArc, TCurlyLine
from .decorations import TFrame
from .gllights import TGLLightSet
from .globjects import TGLParametricEquation, TGLTH3Composition, TGLVertex3
from .glviewer import (
    TGLAutoRotator,
    TGLCamera,
    TGLClip,
    TGLClipSet,
    TGLFaceSet,
    TGLOrthoCamera,
    TGLPerspectiveCamera,
    TGLRnrCtx,
    TGLUtil,
    TGLViewer,
    TViewer3DPad,
)
from .glwindows import TGLEmbeddedViewer, TGLSAViewer
from .gradients import TColorGradient, TLinearGradient, TRadialGradient
from .graphtime import TGraphTime
from .guinames import TFitPanel, TRootCanvas, TStructViewer
from .legend import TLegend, TLegendEntry
from .multierrors import TGraphMultiErrors
from .output import close_books
from .pads import TPad, gPad
from .painters import THistPainter
from .paletteaxis import TPaletteAxis
from .paves import TDiamond, TPave, TPaveLabel, TPaveStats, TPavesText, TPaveText
from .pie import TPie, TPieSlice
from .postscript import TPDF, TSVG, TPostScript, TVirtualPS, close_devices
from .rootbrowser import TBrowserPlugin, TRootBrowser
from .shapes import (
    TArc,
    TArrow,
    TBox,
    TCrown,
    TEllipse,
    TLine,
    TMarker,
    TPolyLine,
    TPolyMarker,
    TWbox,
)
from .signals import TPyDispatcher, TQObjSender
from .style import TStyle, get_style, gStyle, set_style
from .text import TAnnotation, TGaxis, TLatex, TMathText, TText
from .virtualx import TVirtualX, gVirtualX
from .webcanvas import TWebCanvas

__all__ = [
    "TVirtualX",
    "gVirtualX",
    # the windows ROOT opens, recorded rather than drawn
    "TRootCanvas", "TRootBrowser", "TFitPanel", "TStructViewer", "TBrowserPlugin",
    "TContextMenu",
    # the OpenGL viewer
    "TGLViewer", "TGLSAViewer", "TGLEmbeddedViewer", "TGLRnrCtx", "TGLUtil", "TGLClip",
    "TGLClipSet", "TGLFaceSet", "TGLLightSet", "TGLCamera", "TGLOrthoCamera",
    "TGLPerspectiveCamera", "TPyDispatcher", "TQObjSender",
    "TGLAutoRotator", "TViewer3DPad",
    "TGLTH3Composition", "TGLParametricEquation", "TGLVertex3",
    # pads
    "TCanvas", "TPad", "gPad", "TFrame",
    # styles and colours
    "TStyle", "gStyle", "TColor", "TColorGradient", "TLinearGradient", "TRadialGradient",
    # text and paves
    "TGraphTime", "TText", "TLatex", "TAnnotation", "TMathText", "TPave", "TPaveText", "TPavesText",
    "TPaveLabel", "TPaveStats",
    "TDiamond", "TCurlyLine", "TCurlyArc",
    "TLegend", "TLegendEntry", "TGaxis", "TPaletteAxis", "THistPainter",
    # shapes
    "TLine", "TArrow", "TBox", "TWbox", "TEllipse", "TArc", "TCrown", "TMarker",
    "TPolyLine", "TPolyMarker", "TPie", "TPieSlice",
    # a graph whose y errors come in a layer per kind of uncertainty
    "TGraphMultiErrors",
    # the devices that write a pad to a file, and the web canvas's batch pictures
    "TVirtualPS", "TPostScript", "TPDF", "TSVG", "TWebCanvas",
    # the palettes by name
    *PALETTE_NUMBERS,
    # for the harness and gROOT
    "compare_images", "set_style", "get_style",
]  # fmt: skip

globals().update(PALETTE_NUMBERS)


def _picture(image: Any) -> Any:
    """A ``TASImage`` read from a file; the pictures' own module is loaded for the first one."""
    from .images import read

    return read(image)


hook.install()
register(kind=Image, factory=_picture)
atexit.register(close_books)
atexit.register(close_devices)
