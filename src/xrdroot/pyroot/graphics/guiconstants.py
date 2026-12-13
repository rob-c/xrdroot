"""The enumerators of ROOT's GUI headers: the layout hints, buttons, masks and messages.

A macro that builds an interface names them by the dozen, most of them global. The values
are those ROOT 6.40.04 prints for each name; nothing here is drawn with them, but a macro
adds them up, compares them and hands them back.
"""

from __future__ import annotations

from ..core.guienums import values

#: The global enumerators, by the enumeration - or the type of constant - each is of.
GLOBAL: dict[str, str] = {
    "EButtonState": (  # TGButton.h
        "kButtonUp=0 kButtonDown=1 kButtonEngaged=2 kButtonDisabled=3"
    ),
    "ESignals": (  # TSysEvtHandler.h
        "kSigBus=0 kSigSegmentationViolation=1 kSigSystem=2 kSigPipe=3 kSigIllegalInstruction=4 "
        "kSigAbort=5 kSigQuit=6 kSigInterrupt=7 kSigWindowChanged=8 kSigAlarm=9 kSigChild=10 "
        "kSigUrgent=11 kSigFloatingException=12 kSigTermination=13 kSigUser1=14 kSigUser2=15"
    ),
    "EDoubleSliderSize": (  # TGDoubleSlider.h
        "kDoubleSliderWidth=24 kDoubleSliderHeight=24"
    ),
    "EDoubleSliderScale": (  # TGDoubleSlider.h
        "kDoubleScaleNo=1 kDoubleScaleDownRight=2 kDoubleScaleBoth=4"
    ),
    "EFSSortMode": (  # TGFSContainer.h
        "kSortByName=0 kSortByType=1 kSortBySize=2 kSortByDate=3 kSortByOwner=4 kSortByGroup=5"
    ),
    "EFileDialogMode": (  # TGFileDialog.h
        "kFDOpen=0 kFDSave=1 kDOpen=2 kDSave=3"
    ),
    "ETextLayoutFlags": (  # TGFont.h
        "kTextWholeWords=1 kTextAtLeastOne=2 kTextPartialOK=4 kTextIgnoreTabs=8 "
        "kTextIgnoreNewlines=16"
    ),
    "EFontWeight": (  # TGFont.h
        "kFontWeightNormal=0 kFontWeightMedium=0 kFontWeightBold=1 kFontWeightLight=2 "
        "kFontWeightDemibold=3 kFontWeightBlack=4 kFontWeightUnknown=-1"
    ),
    "EFontSlant": (  # TGFont.h
        "kFontSlantRoman=0 kFontSlantItalic=1 kFontSlantOblique=2 kFontSlantUnknown=-1"
    ),
    "EFrameState": (  # TGFrame.h
        "kIsVisible=1 kIsMapped=1 kIsArranged=2"
    ),
    "EFrameCleanup": (  # TGFrame.h
        "kNoCleanup=0 kLocalCleanup=1 kDeepCleanup=-1"
    ),
    "EMWMHints": (  # TGFrame.h
        "kMWMFuncAll=1 kMWMFuncResize=2 kMWMFuncMove=4 kMWMFuncMinimize=8 kMWMFuncMaximize=16 "
        "kMWMFuncClose=32 kMWMInputModeless=0 kMWMInputPrimaryApplicationModal=1 "
        "kMWMInputSystemModal=2 kMWMInputFullApplicationModal=3 kMWMDecorAll=1 kMWMDecorBorder=2 "
        "kMWMDecorResizeH=4 kMWMDecorTitle=8 kMWMDecorMenu=16 kMWMDecorMinimize=32 "
        "kMWMDecorMaximize=64"
    ),
    "EDNDFlags": (  # TGFrame.h
        "kIsDNDSource=1 kIsDNDTarget=2"
    ),
    "EMdiResizerPlacement": (  # TGMdiDecorFrame.h
        "kMdiResizerTop=1 kMdiResizerBottom=2 kMdiResizerLeft=4 kMdiResizerRight=8"
    ),
    "EMdiResizingModes": (  # TGMdiMainFrame.h
        "kMdiOpaque=1 kMdiNonOpaque=2 kMdiDefaultResizeMode=1"
    ),
    "EMdiHints": (  # TGMdiMainFrame.h
        "kMdiClose=4 kMdiRestore=8 kMdiMove=16 kMdiSize=32 kMdiMinimize=64 kMdiMaximize=128 "
        "kMdiHelp=256 kMdiMenu=512 kMdiDefaultHints=748"
    ),
    "EMdiArrangementModes": (  # TGMdiMainFrame.h
        "kMdiTileHorizontal=1 kMdiTileVertical=2 kMdiCascade=3"
    ),
    "EMdiGeometryMask": (  # TGMdiMainFrame.h
        "kMdiClientGeometry=1 kMdiDecorGeometry=2 kMdiIconGeometry=4"
    ),
    "EMenuEntryState": (  # TGMenu.h
        "kMenuActiveMask=1 kMenuEnableMask=2 kMenuDefaultMask=4 kMenuCheckedMask=8 "
        "kMenuRadioMask=16 kMenuHideMask=32 kMenuRadioEntryMask=64"
    ),
    "EMenuEntryType": (  # TGMenu.h
        "kMenuSeparator=0 kMenuLabel=1 kMenuEntry=2 kMenuPopup=3"
    ),
    "EMsgBoxIcon": (  # TGMsgBox.h
        "kMBIconStop=0 kMBIconQuestion=1 kMBIconExclamation=2 kMBIconAsterisk=3"
    ),
    "EMsgBoxButton": (  # TGMsgBox.h
        "kMBYes=1 kMBNo=2 kMBOk=4 kMBApply=8 kMBRetry=16 kMBIgnore=32 kMBCancel=64 kMBClose=128 "
        "kMBDismiss=256 kMBYesAll=512 kMBNoAll=1024 kMBAppend=2048 kMBNewer=4096"
    ),
    "EScrollBarMode": (  # TGScrollBar.h
        "kSBHorizontal=0 kSBVertical=1"
    ),
    "ESliderSize": (  # TGSlider.h
        "kSliderWidth=24 kSliderHeight=24"
    ),
    "ESliderType": (  # TGSlider.h
        "kSlider1=1 kSlider2=2 kScaleNo=4 kScaleDownRight=8 kScaleBoth=16"
    ),
    "EHeaderType": (  # TGTableHeader.h
        "kColumnHeader=0 kRowHeader=1 kTableHeader=2"
    ),
    "ETableLayoutHints": (  # TGTableLayout.h
        "kLHintsShrinkX=256 kLHintsShrinkY=512 kLHintsFillX=1024 kLHintsFillY=2048"
    ),
    "ETextJustification": (  # TGWidget.h
        "kTextLeft=1 kTextRight=2 kTextCenterX=4 kTextTop=8 kTextBottom=16 kTextCenterY=32"
    ),
    "EWidgetStatus": (  # TGWidget.h
        "kWidgetWantFocus=1 kWidgetHasFocus=2 kWidgetIsEnabled=4"
    ),
    "ELayoutHints": (  # TGLayout.h
        "kLHintsNoHints=0 kLHintsLeft=1 kLHintsCenterX=2 kLHintsRight=4 kLHintsTop=8 "
        "kLHintsCenterY=16 kLHintsBottom=32 kLHintsExpandX=64 kLHintsExpandY=128 kLHintsNormal=9"
    ),
    "EListViewMode": (  # TGListView.h
        "kLVLargeIcons=0 kLVSmallIcons=1 kLVList=2 kLVDetails=3"
    ),
    "EGuiConstants": (  # GuiTypes.h
        "kNotUseful=0 kWhenMapped=1 kAlways=2 kIsUnmapped=0 kIsUnviewable=1 kIsViewable=2 "
        "kInputOutput=1 kInputOnly=2 kLineSolid=0 kLineOnOffDash=1 kLineDoubleDash=2 "
        "kCapNotLast=0 kCapButt=1 kCapRound=2 kCapProjecting=3 kJoinMiter=0 kJoinRound=1 "
        "kJoinBevel=2 kFillSolid=0 kFillTiled=1 kFillStippled=2 kFillOpaqueStippled=3 "
        "kEvenOddRule=0 kWindingRule=1 kClipByChildren=0 kIncludeInferiors=1 kArcChord=0 "
        "kArcPieSlice=1"
    ),
    "EGEventType": (  # GuiTypes.h
        "kGKeyPress=0 kKeyRelease=1 kButtonPress=2 kButtonRelease=3 kMotionNotify=4 "
        "kEnterNotify=5 kLeaveNotify=6 kFocusIn=7 kFocusOut=8 kExpose=9 kConfigureNotify=10 "
        "kMapNotify=11 kUnmapNotify=12 kDestroyNotify=13 kClientMessage=14 kSelectionClear=15 "
        "kSelectionRequest=16 kSelectionNotify=17 kColormapNotify=18 kButtonDoubleClick=19 "
        "kOtherEvent=20"
    ),
    "EGraphicsFunction": (  # GuiTypes.h
        "kGXclear=0 kGXand=1 kGXandReverse=2 kGXcopy=3 kGXandInverted=4 kGXnoop=5 kGXxor=6 "
        "kGXor=7 kGXnor=8 kGXequiv=9 kGXinvert=10 kGXorReverse=11 kGXcopyInverted=12 "
        "kGXorInverted=13 kGXnand=14 kGXset=15"
    ),
    "GuiTypes": (  # GuiTypes.h
        "kDefaultScrollBarWidth=16"
    ),
    "EMouseButton": (  # GuiTypes.h
        "kAnyButton=0 kButton1=1 kButton2=2 kButton3=3 kButton4=4 kButton5=5 kButton6=6 "
        "kButton7=7"
    ),
    "EXMagic": (  # GuiTypes.h
        "kNotifyNormal=0 kNotifyGrab=1 kNotifyUngrab=2 kNotifyPointer=5 kColormapUninstalled=0 "
        "kColormapInstalled=1"
    ),
    "EInitialState": (  # GuiTypes.h
        "kNormalState=1 kIconicState=2"
    ),
    "ECursor": (  # GuiTypes.h
        "kBottomLeft=0 kBottomRight=1 kTopLeft=2 kTopRight=3 kBottomSide=4 kLeftSide=5 "
        "kTopSide=6 kRightSide=7 kMove=8 kCross=9 kArrowHor=10 kArrowVer=11 kHand=12 kRotate=13 "
        "kPointer=14 kArrowRight=15 kCaret=16 kWatch=17 kNoDrop=18"
    ),
    "EFrameType": (  # GuiTypes.h
        "kChildFrame=0 kMainFrame=1 kVerticalFrame=2 kHorizontalFrame=4 kSunkenFrame=8 "
        "kRaisedFrame=16 kDoubleBorder=32 kFitWidth=64 kFixedWidth=128 kFitHeight=256 "
        "kFixedHeight=512 kFixedSize=640 kOwnBackground=1024 kTransientFrame=2048 "
        "kTempFrame=4096 kMdiMainFrame=8192 kMdiFrame=16384"
    ),
    "EWidgetMessageTypes": (  # WidgetMessageTypes.h
        "kC_COMMAND=1 kCM_MENU=1 kCM_MENUSELECT=2 kCM_BUTTON=3 kCM_CHECKBUTTON=4 "
        "kCM_RADIOBUTTON=5 kCM_LISTBOX=6 kCM_COMBOBOX=7 kCM_TAB=8 kC_HSCROLL=2 kC_VSCROLL=3 "
        "kSB_LINEUP=1 kSB_LINEDOWN=2 kSB_PAGEUP=3 kSB_PAGEDOWN=4 kSB_SLIDERTRACK=5 "
        "kSB_SLIDERPOS=6 kC_TEXTENTRY=4 kTE_TEXTCHANGED=1 kTE_ENTER=2 kTE_TAB=3 kTE_KEY=4 "
        "kC_CONTAINER=5 kCT_ITEMCLICK=1 kCT_ITEMDBLCLICK=2 kCT_SELCHANGED=3 kCT_KEY=4 "
        "kC_HSLIDER=6 kC_VSLIDER=7 kSL_POS=1 kSL_TRACK=2 kSL_PRESS=3 kSL_RELEASE=4 kSL_POINTER=5 "
        "kC_LISTTREE=8 kC_TEXTVIEW=9 kTXT_ISMARKED=1 kTXT_DATACHANGE=2 kTXT_CLICK2=3 "
        "kTXT_CLICK3=4 kTXT_F3=5 kTXT_OPEN=6 kTXT_CLOSE=7 kTXT_SAVE=8 kC_COLORSEL=10 "
        "kCOL_CLICK=1 kCOL_SELCHANGED=2 kC_PATTERNSEL=11 kPAT_CLICK=1 kPAT_SELCHANGED=2 "
        "kC_MARKERSEL=12 kMAR_CLICK=1 kMAR_SELCHANGED=2 kC_POPUP=13 kPOP_HIDE=1 kC_DOCK=14 "
        "kDOCK_DOCK=1 kDOCK_UNDOCK=2 kDOCK_SHOW=3 kDOCK_HIDE=4 kC_MDI=15 kMDI_CURRENT=1 "
        "kMDI_CREATE=2 kMDI_CLOSE=4 kMDI_RESTORE=8 kMDI_MOVE=16 kMDI_SIZE=32 kMDI_MINIMIZE=64 "
        "kMDI_MAXIMIZE=128 kMDI_HELP=256 kMDI_MENU=512 kC_USER=1001 kC_MSGMAX=10000"
    ),
    "Mask_t": (  # GuiTypes.h
        "kWABackPixmap=1 kWABackPixel=2 kWABorderPixmap=4 kWABorderPixel=8 kWABorderWidth=16 "
        "kWABitGravity=32 kWAWinGravity=64 kWABackingStore=128 kWABackingPlanes=256 "
        "kWABackingPixel=512 kWAOverrideRedirect=1024 kWASaveUnder=2048 kWAEventMask=4096 "
        "kWADontPropagate=8192 kWAColormap=16384 kWACursor=32768 kNoEventMask=0 kKeyPressMask=1 "
        "kKeyReleaseMask=2 kButtonPressMask=4 kButtonReleaseMask=8 kPointerMotionMask=16 "
        "kButtonMotionMask=32 kExposureMask=64 kStructureNotifyMask=128 kEnterWindowMask=256 "
        "kLeaveWindowMask=512 kFocusChangeMask=1024 kOwnerGrabButtonMask=2048 "
        "kColormapChangeMask=4096 kKeyShiftMask=1 kKeyLockMask=2 kKeyControlMask=4 "
        "kKeyMod1Mask=8 kKeyMod2Mask=16 kKeyMod3Mask=32 kKeyMod4Mask=64 kKeyMod5Mask=128 "
        "kButton1Mask=256 kButton2Mask=512 kButton3Mask=1024 kButton4Mask=2048 kButton5Mask=4096 "
        "kButton6Mask=8192 kButton7Mask=16384 kAnyModifier=32768 kGCFunction=1 kGCPlaneMask=2 "
        "kGCForeground=4 kGCBackground=8 kGCLineWidth=16 kGCLineStyle=32 kGCCapStyle=64 "
        "kGCJoinStyle=128 kGCFillStyle=256 kGCFillRule=512 kGCTile=1024 kGCStipple=2048 "
        "kGCTileStipXOrigin=4096 kGCTileStipYOrigin=8192 kGCFont=16384 kGCSubwindowMode=32768 "
        "kGCGraphicsExposures=65536 kGCClipXOrigin=131072 kGCClipYOrigin=262144 "
        "kGCClipMask=524288 kGCDashOffset=1048576 kGCDashList=2097152 kGCArcMode=4194304 "
        "kDoRed=1 kDoGreen=2 kDoBlue=4 kPAColormap=1 kPADepth=2 kPASize=4 kPAHotspot=8 "
        "kPAReturnPixels=16 kPACloseness=32 kPrimarySelection=1 kCutBuffer=9"
    ),
    "EKeySym": (  # KeySymbols.h
        "kKey_Escape=4096 kKey_Tab=4097 kKey_Backtab=4098 kKey_Backspace=4099 kKey_Return=4100 "
        "kKey_Enter=4101 kKey_Insert=4102 kKey_Delete=4103 kKey_Pause=4104 kKey_Print=4105 "
        "kKey_SysReq=4106 kKey_Home=4112 kKey_End=4113 kKey_Left=4114 kKey_Up=4115 "
        "kKey_Right=4116 kKey_Down=4117 kKey_Prior=4118 kKey_PageUp=4118 kKey_Next=4119 "
        "kKey_PageDown=4119 kKey_Shift=4128 kKey_Control=4129 kKey_Meta=4130 kKey_Alt=4131 "
        "kKey_CapsLock=4132 kKey_NumLock=4133 kKey_ScrollLock=4134 kKey_F1=4144 kKey_F2=4145 "
        "kKey_F3=4146 kKey_F4=4147 kKey_F5=4148 kKey_F6=4149 kKey_F7=4150 kKey_F8=4151 "
        "kKey_F9=4152 kKey_F10=4153 kKey_F11=4154 kKey_F12=4155 kKey_F13=4156 kKey_F14=4157 "
        "kKey_F15=4158 kKey_F16=4159 kKey_F17=4160 kKey_F18=4161 kKey_F19=4162 kKey_F20=4163 "
        "kKey_F21=4164 kKey_F22=4165 kKey_F23=4166 kKey_F24=4167 kKey_F25=4168 kKey_F26=4169 "
        "kKey_F27=4170 kKey_F28=4171 kKey_F29=4172 kKey_F30=4173 kKey_F31=4174 kKey_F32=4175 "
        "kKey_F33=4176 kKey_F34=4177 kKey_F35=4178 kKey_Space=32 kKey_Exclam=33 kKey_QuoteDbl=34 "
        "kKey_NumberSign=35 kKey_Dollar=36 kKey_Percent=37 kKey_Ampersand=38 kKey_Apostrophe=39 "
        "kKey_ParenLeft=40 kKey_ParenRight=41 kKey_Asterisk=42 kKey_Plus=43 kKey_Comma=44 "
        "kKey_Minus=45 kKey_Period=46 kKey_Slash=47 kKey_0=48 kKey_1=49 kKey_2=50 kKey_3=51 "
        "kKey_4=52 kKey_5=53 kKey_6=54 kKey_7=55 kKey_8=56 kKey_9=57 kKey_Colon=58 "
        "kKey_Semicolon=59 kKey_Less=60 kKey_Equal=61 kKey_Greater=62 kKey_Question=63 "
        "kKey_At=64 kKey_A=65 kKey_B=66 kKey_C=67 kKey_D=68 kKey_E=69 kKey_F=70 kKey_G=71 "
        "kKey_H=72 kKey_I=73 kKey_J=74 kKey_K=75 kKey_L=76 kKey_M=77 kKey_N=78 kKey_O=79 "
        "kKey_P=80 kKey_Q=81 kKey_R=82 kKey_S=83 kKey_T=84 kKey_U=85 kKey_V=86 kKey_W=87 "
        "kKey_X=88 kKey_Y=89 kKey_Z=90 kKey_BracketLeft=91 kKey_Backslash=92 "
        "kKey_BracketRight=93 kKey_AsciiCircum=94 kKey_Underscore=95 kKey_QuoteLeft=96 kKey_a=97 "
        "kKey_b=98 kKey_c=99 kKey_d=100 kKey_e=101 kKey_f=102 kKey_g=103 kKey_h=104 kKey_i=105 "
        "kKey_j=106 kKey_k=107 kKey_l=108 kKey_m=109 kKey_n=110 kKey_o=111 kKey_p=112 kKey_q=113 "
        "kKey_r=114 kKey_s=115 kKey_t=116 kKey_u=117 kKey_v=118 kKey_w=119 kKey_x=120 kKey_y=121 "
        "kKey_z=122 kKey_BraceLeft=123 kKey_Bar=124 kKey_BraceRight=125 kKey_AsciiTilde=126 "
        "kKey_Unknown=65535"
    ),
    "EEventType": (  # Buttons.h
        "kNoEvent=0 kButton1Down=1 kButton2Down=2 kButton3Down=3 kKeyDown=4 kWheelUp=5 "
        "kWheelDown=6 kButton1Shift=7 kButton1ShiftMotion=8 kButton1Up=11 kButton2Up=12 "
        "kButton3Up=13 kKeyUp=14 kButton1Motion=21 kButton2Motion=22 kButton3Motion=23 "
        "kKeyPress=24 kArrowKeyPress=25 kArrowKeyRelease=26 kButton1Locate=41 kButton2Locate=42 "
        "kButton3Locate=43 kESC=27 kMouseMotion=51 kMouseEnter=52 kMouseLeave=53 "
        "kButton1Double=61 kButton2Double=62 kButton3Double=63"
    ),
}

#: Every global enumerator and its number.
CONSTANTS: dict[str, int] = {
    name: number for listed in GLOBAL.values() for name, number in values(listed).items()
}
globals().update(CONSTANTS)
#: The enumerations themselves, which a macro declares a variable of: each is a whole number.
TYPES = [name for name in GLOBAL if name.startswith("E")]
globals().update(dict.fromkeys(TYPES, int))

__all__ = [*CONSTANTS, *TYPES]
