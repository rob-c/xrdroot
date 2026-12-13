"""The enumerators the classes of ROOT's GUI declare: a number format's styles, a speedometer's
glow, and the rest, as ROOT 6.40.04 prints each."""

from __future__ import annotations

#: The enumerators of a class, by the class and then the enumeration; an unnamed one's is "".
SCOPED: dict[str, dict[str, str]] = {
    "TGCanvas": {
        "": (
            "kCanvasNoScroll=0 kCanvasScrollHorizontal=1 kCanvasScrollVertical=2 "
            "kCanvasScrollBoth=3"
        ),
    },
    "TGTransientFrame": {
        "EPlacement": (
            "kCenter=0 kLeft=1 kRight=2 kTop=3 kBottom=4 kTopRight=6 kBottomLeft=7 "
            "kBottomRight=8"
        ),
    },
    "TGGroupFrame": {
        "ETitlePos": (
            "kLeft=-1 kCenter=0 kRight=1"
        ),
    },
    "TGRegion": {
        "ERegionType": (
            "kRectangle=0"
        ),
    },
    "TGImageMap": {
        "ENavMode": (
            "kNavRegions=0 kNavGrid=1"
        ),
    },
    "TGMdiDecorFrame": {
        "": (
            "kMdiBorderWidth=5"
        ),
    },
    "TGNumberFormat": {
        "EStyle": (
            "kNESInteger=0 kNESRealOne=1 kNESRealTwo=2 kNESRealThree=3 kNESRealFour=4 kNESReal=5 "
            "kNESDegree=6 kNESMinSec=7 kNESHourMin=8 kNESHourMinSec=9 kNESDayMYear=10 "
            "kNESMDayYear=11 kNESHex=12 kNESMinSecCent=13"
        ),
        "EAttribute": (
            "kNEAAnyNumber=0 kNEANonNegative=1 kNEAPositive=2"
        ),
        "ELimit": (
            "kNELNoLimits=0 kNELLimitMin=1 kNELLimitMax=2 kNELLimitMinMax=3"
        ),
        "EStepSize": (
            "kNSSSmall=0 kNSSMedium=1 kNSSLarge=2 kNSSHuge=3"
        ),
    },
    "TGProgressBar": {
        "EBarType": (
            "kStandard=0 kFancy=1"
        ),
        "EFillType": (
            "kSolidFill=0 kBlockFill=1"
        ),
        "": (
            "kProgressBarStandardWidth=16 kProgressBarTextWidth=24 kBlockSize=8 kBlockSpace=2"
        ),
    },
    "TGSpeedo": {
        "EGlowColor": (
            "kNoglow=0 kGreen=1 kOrange=2 kRed=3"
        ),
    },
    "TGTextEdit": {
        "EInsertMode": (
            "kInsert=0 kReplace=1"
        ),
        "": (
            "kM_FILE_NEW=0 kM_FILE_OPEN=1 kM_FILE_CLOSE=2 kM_FILE_SAVE=3 kM_FILE_SAVEAS=4 "
            "kM_FILE_PRINT=5 kM_EDIT_CUT=6 kM_EDIT_COPY=7 kM_EDIT_PASTE=8 kM_EDIT_SELECTALL=9 "
            "kM_SEARCH_FIND=10 kM_SEARCH_FINDAGAIN=11 kM_SEARCH_GOTO=12"
        ),
    },
    "TGTextEntry": {
        "EEchoMode": (
            "kNormal=0 kNoEcho=1 kPassword=2"
        ),
        "EInsertMode": (
            "kInsert=0 kReplace=1"
        ),
    },
    "TGView": {
        "": (
            "kNoHSB=1 kNoVSB=2 kHorizontal=0 kVertical=1"
        ),
    },
    "TGWindow": {
        "EEditMode": (
            "kEditEnable=0 kEditDisable=1 kEditDisableEvents=2 kEditDisableGrab=4 "
            "kEditDisableLayout=8 kEditDisableResize=16 kEditDisableHeight=32 "
            "kEditDisableWidth=64 kEditDisableBtnEnable=128 kEditDisableKeyEnable=256"
        ),
        "EStatusBits": (
            "kIsHtmlView=16384"
        ),
    },
    "TGXYLayoutHints": {
        "ERubberFlag": (
            "kLRubberX=1 kLRubberY=2 kLRubberW=4 kLRubberH=8"
        ),
    },
    "TGListTree": {
        "EColorMarkupMode": (
            "kColorBox=2"
        ),
        "ECheckMode": (
            "kSimple=4 kRecursive=8"
        ),
    },
    "TRecEvent": {
        "ERecEventType": (
            "kCmdEvent=0 kGuiEvent=1 kExtraEvent=2"
        ),
    },
    "TRecGuiEvent": {
        "EConfigureNotifyType": (
            "kCNMove=0 kCNResize=1 kCNMoveResize=2 kCNFilter=3"
        ),
        "ERootAtoms": (
            "kWM_DELETE_WINDOW=10001 kROOT_MESSAGE=10002"
        ),
    },
    "TRecorder": {
        "EReplayModes": (
            "kRealtime=0"
        ),
        "ERecorderState": (
            "kInactive=0 kRecording=1 kPaused=2 kReplaying=3"
        ),
    },
    "TClassMenuItem": {
        "EClassMenuItemType": (
            "kPopupUserFunction=0 kPopupSeparator=1 kPopupStandardList=2"
        ),
        "": (
            "kIsExternal=0 kIsSelf=1"
        ),
    },
}


def values(listed: str) -> dict[str, int]:
    """``"kA=1 kB=2"`` as the names and their numbers."""
    return {name: int(number) for name, number in (one.split("=") for one in listed.split())}
