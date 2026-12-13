"""Which of their member functions ROOT's classes offer in a context menu, and the lists of them.

A right click on an object in ROOT's canvas opens a menu of the member functions its header
marks ``*MENU*`` or ``*TOGGLE*``, its own first and then those of the classes it is made from.
``TClass::MakeCustomMenuList`` writes that menu out, one ``TClassMenuItem`` each, for a macro to
change. The marks are comments in ROOT's headers, so they are kept here as its dictionaries give
them: for each class the ones it is made from, then its functions in the order declared - ``!``
before one that is toggled, ``-`` before one declared again without the mark, which takes the
inherited one out of the menu.
"""

from __future__ import annotations

from typing import NamedTuple

from ...errors import UnsupportedFeatureError

__all__ = ["MENUS", "Entry", "entries"]


class Entry(NamedTuple):
    """One function of a menu: the class that marks it, its name, its arguments' types as
    ROOT spells them, and whether it is toggled."""

    owner: str
    name: str
    args: str
    toggled: bool = False

    @property
    def taken(self) -> int:
        """How many arguments it takes."""
        return len([one for one in self.args.split(",") if one])


#: The classes each is made from, and its functions: see above.
MENUS: dict[str, tuple[str, str]] = {
    "TObject": (
        "",
        "Delete(Option_t*);DrawClass();DrawClone(Option_t*);Dump();Inspect();"
        "SaveAs(const char*,Option_t*);SetDrawOption(Option_t*);",
    ),
    "TNamed": (
        "TObject",
        "SetName(const char*);SetTitle(const char*);",
    ),
    "TAttLine": (
        "",
        "SetLineAttributes();",
    ),
    "TAttFill": (
        "",
        "SetFillAttributes();",
    ),
    "TAttMarker": (
        "",
        "SetMarkerAttributes();",
    ),
    "TH1": (
        "TNamed TAttLine TAttFill TAttMarker",
        "DrawPanel();Fit(const char*,Option_t*,Option_t*,Double_t,Double_t);"
        "-Fit(TF1*,Option_t*,Option_t*,Double_t,Double_t);FitPanel();Normalize(Option_t*);"
        "Rebin(Int_t,const char*,const Double_t*);SaveAs(const char*,Option_t*);"
        "Scale(Double_t,Option_t*);!SetHighlight(Bool_t);SetMaximum(Double_t);"
        "SetMinimum(Double_t);SetName(const char*);SetStats(Bool_t);SetTitle(const char*);"
        "ShowBackground(Int_t,Option_t*);ShowPeaks(Double_t,Option_t*,Double_t);"
        "Smooth(Int_t,Option_t*);",
    ),
    "TArray": ("", ""),
    "TArrayC": ("TArray", ""),
    "TH1C": ("TH1 TArrayC", ""),
    "TArrayS": ("TArray", ""),
    "TH1S": ("TH1 TArrayS", ""),
    "TArrayI": ("TArray", ""),
    "TH1I": ("TH1 TArrayI", ""),
    "TArrayL64": ("TArray", ""),
    "TH1L": ("TH1 TArrayL64", ""),
    "TArrayF": ("TArray", ""),
    "TH1F": ("TH1 TArrayF", ""),
    "TArrayD": ("TArray", ""),
    "TH1D": ("TH1 TArrayD", ""),
    "TH2": (
        "TH1",
        "RebinX(Int_t,const char*);RebinY(Int_t,const char*);"
        "-Rebin(Int_t,const char*,const Double_t*);Rebin2D(Int_t,Int_t,const char*);"
        "ProfileX(const char*,Int_t,Int_t,Option_t*);"
        "ProfileY(const char*,Int_t,Int_t,Option_t*);"
        "ProjectionX(const char*,Int_t,Int_t,Option_t*);"
        "ProjectionY(const char*,Int_t,Int_t,Option_t*);SetShowProjectionX(Int_t);"
        "SetShowProjectionY(Int_t);SetShowProjectionXY(Int_t,Int_t);"
        "ShowPeaks(Double_t,Option_t*,Double_t);Smooth(Int_t,Option_t*);",
    ),
    "TH2C": ("TH2 TArrayC", ""),
    "TH2S": ("TH2 TArrayS", ""),
    "TH2I": ("TH2 TArrayI", ""),
    "TH2L": ("TH2 TArrayL64", ""),
    "TH2F": ("TH2 TArrayF", ""),
    "TH2D": ("TH2 TArrayD", ""),
    "TAtt3D": ("", ""),
    "TH3": (
        "TH1 TAtt3D",
        "FitSlicesZ(TF1*,Int_t,Int_t,Int_t,Int_t,Int_t,Option_t*);"
        "ProjectionX(const char*,Int_t,Int_t,Int_t,Int_t,Option_t*);"
        "ProjectionY(const char*,Int_t,Int_t,Int_t,Int_t,Option_t*);"
        "ProjectionZ(const char*,Int_t,Int_t,Int_t,Int_t,Option_t*);Project3D(Option_t*);"
        "Project3DProfile(Option_t*);SetShowProjection(const char*,Int_t);",
    ),
    "TH3C": ("TH3 TArrayC", ""),
    "TH3S": ("TH3 TArrayS", ""),
    "TH3I": ("TH3 TArrayI", ""),
    "TH3L": ("TH3 TArrayL64", ""),
    "TH3F": ("TH3 TArrayF", ""),
    "TH3D": ("TH3 TArrayD", ""),
    "TProfile": (
        "TH1D",
        "Add(const TH1*,const TH1*,Double_t,Double_t);"
        "Divide(const TH1*,const TH1*,Double_t,Double_t,Option_t*);"
        "Multiply(const TH1*,const TH1*,Double_t,Double_t,Option_t*);"
        "-Rebin(Int_t,const char*,const Double_t*);-Scale(Double_t,Option_t*);"
        "SetErrorOption(Option_t*);",
    ),
    "TProfile2D": (
        "TH2D",
        "Add(const TH1*,const TH1*,Double_t,Double_t);"
        "Divide(const TH1*,const TH1*,Double_t,Double_t,Option_t*);"
        "Multiply(const TH1*,const TH1*,Double_t,Double_t,Option_t*);"
        "ProfileX(const char*,Int_t,Int_t,Option_t*);"
        "ProfileY(const char*,Int_t,Int_t,Option_t*);-Rebin2D(Int_t,Int_t,const char*);"
        "-RebinX(Int_t,const char*);-RebinY(Int_t,const char*);-Scale(Double_t,Option_t*);"
        "SetErrorOption(Option_t*);",
    ),
    "TProfile3D": (
        "TH3D",
        "Project3DProfile(Option_t*);-Scale(Double_t,Option_t*);SetErrorOption(Option_t*);",
    ),
    "TH2Poly": (
        "TH2",
        "-Scale(Double_t,Option_t*);",
    ),
    "TProfile2Poly": ("TH2Poly", ""),
    "TGraph": (
        "TNamed TAttLine TAttFill TAttMarker",
        "DrawPanel();Fit(const char*,Option_t*,Option_t*,Axis_t,Axis_t);"
        "-Fit(TF1*,Option_t*,Option_t*,Axis_t,Axis_t);FitPanel();InsertPoint();RemovePoint();"
        "SaveAs(const char*,Option_t*);Scale(Double_t,Option_t*);!SetEditable(Bool_t);"
        "!SetHighlight(Bool_t);SetMaximum(Double_t);SetMinimum(Double_t);SetName(const char*);"
        "SetStats(Bool_t);SetTitle(const char*);",
    ),
    "TGraphErrors": (
        "TGraph",
        "Scale(Double_t,Option_t*);SetPointError(Double_t,Double_t);",
    ),
    "TGraphAsymmErrors": (
        "TGraph",
        "Scale(Double_t,Option_t*);SetPointError(Double_t,Double_t,Double_t,Double_t);",
    ),
    "TGraphBentErrors": (
        "TGraph",
        "Scale(Double_t,Option_t*);"
        "SetPointError(Double_t,Double_t,Double_t,Double_t,Double_t,Double_t,Double_t,Double_t);",
    ),
    "TGraphPolar": (
        "TGraphErrors",
        "SetMaxRadial(Double_t);SetMinRadial(Double_t);-SetMaximum(Double_t);"
        "-SetMinimum(Double_t);SetMaxPolar(Double_t);SetMinPolar(Double_t);",
    ),
    "TGraph2D": (
        "TNamed TAttLine TAttFill TAttMarker",
        "Fit(const char*,Option_t*,Option_t*);Fit(TF2*,Option_t*,Option_t*);FitPanel();"
        "Project(Option_t*);RemovePoint(Int_t);Scale(Double_t,Option_t*);SetMargin(Double_t);"
        "SetMarginBinsContent(Double_t);SetMaximum(Double_t);SetMinimum(Double_t);"
        "SetMaxIter(Int_t);SetName(const char*);SetNpx(Int_t);SetNpy(Int_t);"
        "SetPoint(Int_t,Double_t,Double_t,Double_t);SetTitle(const char*);",
    ),
    "TGraph2DErrors": (
        "TGraph2D",
        "RemovePoint(Int_t);Scale(Double_t,Option_t*);"
        "-SetPoint(Int_t,Double_t,Double_t,Double_t);",
    ),
    "TMultiGraph": (
        "TNamed",
        "FitPanel();",
    ),
    "THStack": (
        "TNamed",
        "SetMaximum(Double_t);SetMinimum(Double_t);",
    ),
    "TF1": (
        "TNamed TAttLine TAttFill TAttMarker",
        "DrawDerivative(Option_t*);DrawIntegral(Option_t*);SetMaximum(Double_t);"
        "SetMinimum(Double_t);SetNpx(Int_t);"
        "SetParameters(double,double,double,double,double,double,double,double,double,double,"
        "double);"
        "SetParNames(const char*,const char*,const char*,const char*,const char*,const char*,"
        "const char*,const char*,const char*,const char*,const char*);"
        "SetRange(Double_t,Double_t);SetTitle(const char*);",
    ),
    "TF2": (
        "TF1",
        "-DrawDerivative(Option_t*);-DrawIntegral(Option_t*);SetNpy(Int_t);"
        "-SetRange(Double_t,Double_t);SetRange(Double_t,Double_t,Double_t,Double_t);",
    ),
    "TF3": (
        "TF2",
        "-DrawDerivative(Option_t*);-DrawIntegral(Option_t*);SetClippingBoxOff();"
        "SetClippingBoxOn(Double_t,Double_t,Double_t);-SetRange(Double_t,Double_t);"
        "-SetRange(Double_t,Double_t,Double_t,Double_t);"
        "SetRange(Double_t,Double_t,Double_t,Double_t,Double_t,Double_t);",
    ),
    "TAttPad": ("", ""),
    "TQObject": ("", ""),
    "TVirtualPad": (
        "TObject TAttLine TAttFill TAttPad TQObject",
        "-SaveAs(const char*,Option_t*);",
    ),
    "TAttBBox2D": ("", ""),
    "TPad": (
        "TVirtualPad TAttBBox2D",
        "BuildLegend(Double_t,Double_t,Double_t,Double_t,const char*,Option_t*);cd(Int_t);"
        "Divide(Int_t,Int_t,Float_t,Float_t,Int_t);UseCurrentStyle();Pop();"
        "Range(Double_t,Double_t,Double_t,Double_t);SaveAs(const char*,Option_t*);"
        "SetBorderMode(Short_t);SetBorderSize(Short_t);!SetCrosshair(Int_t);"
        "-SetDrawOption(Option_t*);!SetEditable(Bool_t);!SetFixedAspectRatio(Bool_t);"
        "!SetGridx(Int_t);!SetGridy(Int_t);!SetLogx(Int_t);!SetLogy(Int_t);!SetLogz(Int_t);"
        "SetName(const char*);!SetTickx(Int_t);!SetTicky(Int_t);",
    ),
    "TCanvas": (
        "TPad",
        "-cd(Int_t);-Delete(Option_t*);DrawClone(Option_t*);DrawClonePad();UseCurrentStyle();"
        "-SetName(const char*);!SetFixedAspectRatio(Bool_t);!SetGrayscale(Bool_t);"
        "SetCanvasSize(UInt_t,UInt_t);SetRealAspectRatio(const Int_t);",
    ),
    "TBox": ("TObject TAttLine TAttFill TAttBBox2D", ""),
    "TPave": (
        "TBox",
        "SetBorderSize(Int_t);SetCornerRadius(Double_t);SetName(const char*);"
        "SetShadowColor(Int_t);",
    ),
    "TAttText": (
        "",
        "SetTextAttributes();",
    ),
    "TPaveText": (
        "TPave TAttText",
        "Clear(Option_t*);DeleteText();EditText();InsertLine();InsertText(const char*);"
        "ReadFile(const char*,Option_t*,Int_t,Int_t);"
        "SetAllWith(const char*,Option_t*,Double_t);SetLabel(const char*);SetMargin(Float_t);",
    ),
    "TVirtualPaveStats": ("", ""),
    "TPaveStats": (
        "TPaveText TVirtualPaveStats",
        "-DeleteText();-EditText();-InsertText(const char*);-InsertLine();"
        "-ReadFile(const char*,Option_t*,Int_t,Int_t);SaveStyle();"
        "-SetAllWith(const char*,Option_t*,Double_t);SetFitFormat(const char*);"
        "SetStatFormat(const char*);SetOptFit(Int_t);SetOptStat(Int_t);SetOption(Option_t*);"
        "-SetDrawOption(Option_t*);",
    ),
    "TPaveLabel": (
        "TPave TAttText",
        "SetLabel(const char*);",
    ),
    "TPavesText": (
        "TPaveText",
        "SetNpaves(Int_t);",
    ),
    "TLegend": (
        "TPave TAttText",
        "Clear(Option_t*);DeleteEntry();InsertEntry(const char*,const char*,Option_t*);"
        "SetColumnSeparation(Float_t);SetEntryLabel(const char*);SetEntryOption(Option_t*);"
        "SetEntrySeparation(Float_t);SetHeader(const char*,Option_t*);SetMargin(Float_t);"
        "SetNColumns(Int_t);",
    ),
    "TText": (
        "TNamed TAttText TAttBBox2D",
        "SetText(Double_t,Double_t,const char*);-SetText(Double_t,Double_t,const wchar_t*);"
        "SetX(Double_t);SetY(Double_t);",
    ),
    "TLatex": ("TText TAttLine", ""),
    "TMathText": ("TText TAttFill", ""),
    "TLine": (
        "TObject TAttLine TAttBBox2D",
        "!SetHorizontal(Bool_t);!SetVertical(Bool_t);",
    ),
    "TArrow": (
        "TLine TAttFill",
        "SetAngle(Float_t);SetArrowSize(Float_t);",
    ),
    "TWbox": (
        "TBox",
        "SetBorderMode(Short_t);SetBorderSize(Short_t);",
    ),
    "TFrame": (
        "TWbox",
        "UseCurrentStyle();",
    ),
    "TEllipse": (
        "TObject TAttLine TAttFill TAttBBox2D",
        "!SetNoEdges(Bool_t);SetPhimin(Double_t);SetPhimax(Double_t);SetR1(Double_t);"
        "SetR2(Double_t);SetTheta(Double_t);SetX1(Double_t);SetY1(Double_t);",
    ),
    "TArc": ("TEllipse", ""),
    "TCrown": ("TEllipse", ""),
    "TPolyLine": (
        "TObject TAttLine TAttFill",
        "SetNextPoint(Double_t,Double_t);SetPoint(Int_t,Double_t,Double_t);",
    ),
    "TPolyMarker": (
        "TObject TAttMarker",
        "SetNextPoint(Double_t,Double_t);SetPoint(Int_t,Double_t,Double_t);",
    ),
    "TMarker": (
        "TObject TAttMarker TAttBBox2D",
        "SetX(Double_t);SetY(Double_t);",
    ),
    "TGaxis": (
        "TLine TAttText",
        "SetLabelColor(Int_t);SetLabelFont(Int_t);SetLabelOffset(Float_t);"
        "SetLabelSize(Float_t);"
        "ChangeLabel(Int_t,Double_t,Double_t,Int_t,Int_t,Int_t,const TString&);"
        "ChangeLabelByValue(Double_t,Double_t,Double_t,Int_t,Int_t,Int_t,const TString&);"
        "SetName(const char*);SetNdivisions(Int_t);SetMoreLogLabels(Bool_t);"
        "SetNoExponent(Bool_t);SetDecimals(Bool_t);SetTickSize(Float_t);SetTitle(const char*);"
        "SetTitleOffset(Float_t);SetTitleSize(Float_t);SetTitleFont(Int_t);"
        "SetTitleColor(Int_t);-SetLabelColor(TColorNumber);",
    ),
    "TAttAxis": (
        "",
        "SetNdivisions(Int_t,Bool_t);SetAxisColor(Color_t,Float_t);"
        "SetLabelColor(Color_t,Float_t);SetLabelFont(Style_t);SetLabelOffset(Float_t);"
        "SetLabelSize(Float_t);SetMaxDigits(Int_t);SetTickLength(Float_t);"
        "SetTitleOffset(Float_t);SetTitleSize(Float_t);SetTitleColor(Color_t);"
        "SetTitleFont(Style_t);",
    ),
    "TAxis": (
        "TNamed TAttAxis",
        "-Delete(Option_t*);-DrawClone(Option_t*);LabelsOption(Option_t*);!RotateTitle(Bool_t);"
        "!SetDecimals(Bool_t);-SetDrawOption(Option_t*);"
        "ChangeLabel(Int_t,Double_t,Double_t,Int_t,Int_t,Int_t,const TString&);"
        "ChangeLabelByValue(Double_t,Double_t,Double_t,Int_t,Int_t,Int_t,const TString&);"
        "SetLimits(Double_t,Double_t);!SetMoreLogLabels(Bool_t);!SetNoExponent(Bool_t);"
        "SetRange(Int_t,Int_t);SetRangeUser(Double_t,Double_t);SetTicks(Option_t*);"
        "!SetTimeDisplay(Int_t);SetTimeFormat(const char*);UnZoom();ZoomOut(Double_t,Double_t);",
    ),
    "TTree": (
        "TNamed TAttLine TAttFill TAttMarker",
        "Delete(Option_t*);-Draw(const char*,const TCut&,Option_t*,Long64_t,Long64_t);"
        "Draw(const char*,const char*,Option_t*,Long64_t,Long64_t);"
        "Fit(const char*,const char*,const char*,Option_t*,Option_t*,Long64_t,Long64_t);"
        "Print(Option_t*);Process(const char*,Option_t*,Long64_t,Long64_t);"
        "-Process(TSelector*,Option_t*,Long64_t,Long64_t);"
        "Scan(const char*,const char*,Option_t*,Long64_t,Long64_t);"
        "SetDebug(Int_t,Long64_t,Long64_t);SetMaxEntryLoop(Long64_t);"
        "SetMaxVirtualSize(Long64_t);SetName(const char*);SetScanField(Int_t);StartViewer();",
    ),
    "TNtuple": ("TTree", ""),
    "TNtupleD": ("TTree", ""),
    "TChain": (
        "TTree",
        "-Draw(const char*,const TCut&,Option_t*,Long64_t,Long64_t);"
        "Draw(const char*,const char*,Option_t*,Long64_t,Long64_t);-Print(Option_t*);"
        "Process(const char*,Option_t*,Long64_t,Long64_t);"
        "-Process(TSelector*,Option_t*,Long64_t,Long64_t);"
        "Scan(const char*,const char*,Option_t*,Long64_t,Long64_t);-SetName(const char*);",
    ),
    "TPie": (
        "TNamed TAttText",
        "Draw(Option_t*);SetAngle3D(Float_t);SetFractionFormat(const char*);"
        "SetHeight(Double_t);SetLabelFormat(const char*);SetLabelsOffset(Float_t);"
        "SetPercentFormat(const char*);SetRadius(Double_t);SetValueFormat(const char*);"
        "SetX(Double_t);SetY(Double_t);",
    ),
    "TCutG": (
        "TGraph",
        "SetVarX(const char*);SetVarY(const char*);",
    ),
    "TDirectory": (
        "TNamed",
        "-Delete(const char*);-SetName(const char*);",
    ),
    "TDirectoryFile": (
        "TDirectory",
        "-Delete(const char*);",
    ),
    "TFile": (
        "TDirectoryFile",
        "Close(Option_t*);-Delete(const char*);DrawMap(const char*,Option_t*);"
        "MakeProject(const char*,const char*,Option_t*);Map(Option_t*);Map();",
    ),
    "TEfficiency": (
        "TNamed TAttLine TAttFill TAttMarker",
        "-SetName(const char*);-SetTitle(const char*);",
    ),
    "TPolyLine3D": (
        "TObject TAttLine TAtt3D",
        "SetNextPoint(Double_t,Double_t,Double_t);SetPoint(Int_t,Double_t,Double_t,Double_t);",
    ),
    "TPolyMarker3D": (
        "TObject TAttMarker TAtt3D",
        "SetName(const char*);SetPoint(Int_t,Double_t,Double_t,Double_t);"
        "SetNextPoint(Double_t,Double_t,Double_t);",
    ),
    "TCurlyLine": (
        "TPolyLine TAttBBox2D",
        "SetCurly();SetWavy();SetWaveLength(Double_t);SetAmplitude(Double_t);",
    ),
    "TCurlyArc": (
        "TCurlyLine",
        "SetCenter(Double_t,Double_t);SetRadius(Double_t);SetPhimin(Double_t);"
        "SetPhimax(Double_t);",
    ),
    "TButton": (
        "TPad TAttText",
        "-Divide(Int_t,Int_t,Float_t,Float_t,Int_t);"
        "-Range(Double_t,Double_t,Double_t,Double_t);-SetBorderMode(Short_t);-SetLogx(Int_t);"
        "-SetLogy(Int_t);SetMethod(const char*);-SetName(const char*);",
    ),
    "TSlider": (
        "TPad",
        "SetMethod(const char*);",
    ),
    "TGeoAtt": ("", ""),
    "TGeoVolume": (
        "TNamed TGeoAtt TAttLine TAttFill TAtt3D",
        "CheckOverlaps(Double_t,Option_t*);CheckOverlapsBySampling(Double_t,Int_t);"
        "CheckShape(Int_t,Int_t,Option_t*);Draw(Option_t*);DrawOnly(Option_t*);"
        "LegoPlot(Int_t,Double_t,Double_t,Int_t,Double_t,Double_t,Double_t,Double_t,Option_t*);"
        "Print(Option_t*);PrintVoxels();GrabFocus();InspectMaterial();InspectShape();"
        "OptimizeVoxels();RandomPoints(Int_t,Option_t*);"
        "RandomRays(Int_t,Double_t,Double_t,Double_t,const char*,Bool_t);!Raytrace(Bool_t);"
        "ResetTransparency(Char_t);SaveAs(const char*,Option_t*);!SetAsTopVolume();"
        "SetTransparency(Char_t);!SetVisibility(Bool_t);!SetVisContainers(Bool_t);"
        "!SetVisLeaves(Bool_t);!SetVisOnly(Bool_t);!VisibleDaughters(Bool_t);"
        "!InvisibleAll(Bool_t);Weight(Double_t,Option_t*);",
    ),
    "TGeoManager": (
        "TNamed",
        "cd(const char*);Edit(Option_t*);ClearAttributes();DefaultAngles();"
        "DefaultColors(const TGeoColorScheme*);OptimizeVoxels(const char*);SetClipping(Bool_t);"
        "SetExplodedView(Int_t);SetNsegments(Int_t);"
        "SetBombFactors(Double_t,Double_t,Double_t,Double_t);SetVisDensity(Double_t);"
        "SetVisLevel(Int_t);!ViewLeaves(Bool_t);SaveAttributes(const char*);"
        "RestoreMasterVolume();SetMaxVisNodes(Int_t);"
        "AnimateTracks(Double_t,Double_t,Int_t,Option_t*);CheckBoundaryErrors(Int_t,Double_t);"
        "CheckGeometryFull(Int_t,Double_t,Double_t,Double_t,Option_t*);"
        "CheckOverlaps(Double_t,Option_t*);"
        "CheckPoint(Double_t,Double_t,Double_t,Option_t*,Double_t);DrawCurrentPoint(Int_t);"
        "DrawTracks(Option_t*);PrintOverlaps();Test(Int_t,Option_t*);TestOverlaps(const char*);"
        "Weight(Double_t,Option_t*);SetRTmode(Int_t);",
    ),
}


def _declared(name: str) -> list[tuple[str, Entry]]:
    """The functions of the class ``name`` itself, each after its ``!``, ``-`` or nothing."""
    found = []
    for text in filter(None, MENUS[name][1].split(";")):
        mark = text[0] if text[0] in "!-" else ""
        called, _, args = text[len(mark) :].rstrip(")").partition("(")
        found.append((mark, Entry(name, called, args, mark == "!")))
    return found


def _gather(name: str, found: list[Entry]) -> None:
    """``TClass::GetMenuItems``: the classes it is made from first, the last of them foremost,
    and then its own functions put before theirs."""
    for base in reversed(MENUS[name][0].split()):
        _gather(base, found)
    for mark, one in reversed(_declared(name)):
        there = next((other for other in found if other.name == one.name), None)
        if mark != "-" and there is None:
            found.insert(0, one)
        elif mark == "-" and there is not None and there.taken == one.taken:
            found.remove(there)


def entries(name: str) -> list[Entry]:
    """The menu of the class ``name``, its own functions first."""
    if name not in MENUS:
        raise UnsupportedFeatureError(
            f"TClass::MakeCustomMenuList writes out the member functions ROOT's headers mark "
            f"*MENU*, and xrdroot knows those of ROOT's histograms, graphs, functions, pads and "
            f"the like, but not of {name}; GetMenuList()->Add a TClassMenuItem of each wanted"
        )
    found: list[Entry] = []
    _gather(name, found)
    return found
