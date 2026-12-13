"""When PyROOT has cling run a line for itself: as it first binds a class with such members.

cling flushes ``std::cout`` and C's ``stdout`` after every line it executes, whoever asked for
the line. A script's ``ProcessLine`` asks for one, and so does cppyy as it makes the Python
class of a C++ one: for the type of each enumeration, and for the address of a static member
that has none yet. So the first ``ROOT.TFile`` of a script sends out what a ``Print`` before
it left in the buffer, and the second does not (:mod:`xrdroot.stdio` has the two buffers).
"""

from __future__ import annotations

from typing import Any

from .. import stdio

__all__ = ["bind", "bind_result", "handlers"]

#: The classes cppyy has a line run for, each for members of its own and not of a base. Found
#: by binding every class of this namespace in ROOT 6.40.04, bases first, and noting each
#: ``fflush`` cling made. ``RDataFrame`` has its line run as it is first made.
MEMBERS = frozenset(
    """
    RDataFrame RooAbsArg RooAbsData RooAbsPdf RooAbsReal RooBCPEffDecay RooBCPGenDecay RooBDecay
    RooBMixDecay RooCurve RooDecay RooFFTConvPdf RooKeysPdf RooMinimizer RooMomentMorphFuncND
    RooMultiPdf RooNDKeysPdf RooPrintable TApplication TAttImage TAxis TBackCompFitter
    TBinIterator TBranchElement TBrowser TBuffer TBuffer3D TBuffer3DTypes TBufferIO TCandle
    TChain TClassMenuItem TClonesArray TColorGradient TDirectoryFile TEfficiency TEnum
    TEveBoxSet TEveCaloLego TEveDigitSet TEveElement TEveFrameBox TEveGridStepper
    TEvePointSelectorConsumer TEveProjection TEveProjectionAxes TEveQuadSet TEveRGBAPalette
    TEveSelection TEveTrack TEveTrackPropagator TF1 TFITSHDU TFile TFileCollection TFileInfo
    TFileInfoMeta TFileMerger TFormula TGGroupFrame TGImageMap TGLCamera TGLCameraOverlay
    TGLClip TGLLockable TGLLogicalShape TGLOverlayElement TGLPhysicalShape TGLRnrCtx TGLSAViewer
    TGLTH3Composition TGLUtil TGLViewer TGListTree TGNumberFormat TGProgressBar TGRegion
    TGSpeedo TGTextEdit TGTextEntry TGTextViewostream TGTransientFrame TGWindow TGXYLayoutHints
    TGeoAtt TGeoBoolNode TGeoDecayChannel TGeoElementTable TGeoManager TGeoMaterial TGeoMatrix
    TGeoMedium TGeoOpticalSurface TGeoShape TGeoVolume TGraph TGraphMultiErrors TH1 TImage TKDE
    TLeaf TMatrix TMatrixD TMatrixDSparse TMatrixDSym TMatrixFSparse TMatrixFSym
    TMemberInspector TMethodCall TMonitor TMultiDimFit TMultiLayerPerceptron TNeuron
    TNotifyLinkBase TPaletteAxis TParallelCoord TParallelCoordRange TParallelCoordVar
    TRadialGradient TRealData TRefCnt TRefTable TRegexp TRootBrowser TSQLServer TSchemaRule
    TSchemaRuleSet TSelector TSocket TStdExceptionHandler TStreamerElement TStyle TThread TTree
    TTreeCache TTreeReader TTreeViewer TVirtualCollectionProxy TVirtualGeoPainter
    TVirtualPadPainter TVirtualPerfStats TVirtualStreamerInfo TVirtualX TXMLNode TXMLSetup
    """.split()
)

#: The actions of a frame whose result is a ``double`` whatever the column holds, unless the
#: call names a type: ``SumReturnType_t<RInferredType>`` and its kin.
DOUBLES = frozenset({"Sum", "Min", "Max", "Mean", "StdDev"})


def bind(klass: Any, name: str = "") -> None:
    """``klass`` is in the script's hands, by ``name`` if it was looked up: cling has run its
    lines, and its bases', if this is the first time. ``TFormula`` is no base of ROOT's
    ``TF1``, as it is here, so the first of each has lines of its own run."""
    if not stdio.active() or not isinstance(klass, type):
        return
    for each in (name, *(base.__name__ for base in klass.__mro__)):
        if each in MEMBERS and (each != "TFormula" or klass.__name__ == each):
            stdio.executed(each)


def bind_result(action: str, types: tuple[str, ...]) -> None:
    """A frame's ``action`` gave an ``RResultPtr<T>``. The pointer has a static member, so each
    new ``T`` is a line: a first ``Mean`` has one run, and a ``Max`` after it does not. Of the
    rest each action has a ``T`` of its own, and ``Take<V>`` one for each ``V``."""
    if action in DOUBLES:
        value = ", ".join(types) or "double"
    else:
        value = f"{action} {', '.join(types)}" if action == "Take" else action
    stdio.executed(f"RResultPtr<{value}>")


def handlers(base: str) -> None:
    """A plugin for ``base`` is wanted. ROOT's plugin manager looks for one by running the
    macros of that base's directory, once for each base, and a macro is run by cling."""
    stdio.executed(f"the plugin handlers of {base}")
