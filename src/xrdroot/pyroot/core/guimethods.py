"""The classes of ROOT's GUI library: each with the classes it is made from and the member
functions it adds to theirs, as ROOT 6.40.04's dictionaries list them.

A recorded window answers these and no others: a name ROOT's class has not is still an error.
"""

from __future__ import annotations

#: Each class, after those it is made from: their names, and its own public member functions.
CLASSES: dict[str, tuple[str, str]] = {
    "FontAttributes_t": (
        "",
        "",
    ),
    "FontMetrics_t": (
        "",
        "",
    ),
    "TDNDData": (
        "",
        "",
    ),
    "TGObject": (
        "",
        "GetClient GetId Hash IsEqual SaveAs",
    ),
    "TGWindow": (
        "TGObject",
        "DestroySubwindows DestroyWindow GetCounter GetEditDisabled GetMainFrame GetName "
        "GetParent HandleEvent HandleExpose HandleIdleEvent HandleTimer IconifyWindow IsEditable "
        "IsMapSubwindows IsMapped LowerWindow MapRaised MapSubwindows MapWindow Move MoveResize "
        "MustCleanup Print RaiseWindow ReparentWindow RequestFocus Resize SetBackgroundColor "
        "SetBackgroundPixmap SetEditDisabled SetEditable SetMapSubwindows SetName SetWindowName "
        "UnmapWindow",
    ),
    "TGFrame": (
        "TGWindow",
        "Activate AddInput ChangeBackground ChangeOptions Contains Delete DeleteWindow DrawBorder "
        "DrawClass DrawClone DrawCopy Dump GetBackground GetBckgndGC GetBlackGC GetBlackPixel "
        "GetBorderWidth GetDNDData GetDefaultFrameBackground GetDefaultHeight "
        "GetDefaultSelectedBackground GetDefaultSize GetDefaultWidth GetDragType GetDropType "
        "GetEventMask GetForeground GetFrameElement GetFrameFromPoint GetHeight GetHilightGC "
        "GetMaxHeight GetMaxWidth GetMinHeight GetMinWidth GetOptions GetShadowGC GetSize "
        "GetWhiteGC GetWhitePixel GetWidth GetX GetY HandleButton HandleClientMessage "
        "HandleColormapChange HandleConfigureNotify HandleCrossing HandleDNDDrop HandleDNDEnter "
        "HandleDNDFinished HandleDNDLeave HandleDNDPosition HandleDoubleClick HandleDragDrop "
        "HandleDragEnter HandleDragLeave HandleDragMotion HandleFocusChange HandleKey "
        "HandleMotion HandleSelection HandleSelectionClear HandleSelectionRequest Inspect "
        "IsActive IsComposite IsDNDSource IsDNDTarget IsLayoutBroken Layout ProcessMessage "
        "ProcessedConfigure ProcessedEvent ReallyDelete RemoveInput SaveUserColor SendMessage "
        "SetCleanup SetDNDSource SetDNDTarget SetDragType SetDrawOption SetDropType "
        "SetForegroundColor SetFrameElement SetHeight SetLayoutBroken SetMaxHeight SetMaxWidth "
        "SetMinHeight SetMinWidth SetSize SetWidth SetX SetY",
    ),
    "TGCompositeFrame": (
        "TGFrame",
        "AddFrame ChangeSubframesBackground Cleanup FindFrameElement GetLayoutManager GetList "
        "GetState HideFrame IsArranged IsVisible RemoveAll RemoveFrame SavePrimitiveSubframes "
        "SetLayoutManager ShowFrame TranslateCoordinates",
    ),
    "TG16ColorSelector": (
        "TGCompositeFrame",
        "GetActive SetActive",
    ),
    "TGApplication": (
        "",
        "GetOptions",
    ),
    "TGWidget": (
        "",
        "Associate GetCommand HasFocus IsEnabled SetCommand WantFocus WidgetId",
    ),
    "TGButton": (
        "TGFrame TGWidget",
        "AllowStayDown Clicked GetDefaultGC GetGroup GetHibckgndGC GetNormGC GetState GetStyle "
        "GetToolTip GetUserData IsDown IsExclusiveToggle IsOn IsToggleButton Pressed Released "
        "SetDown SetEnabled SetGroup SetOn SetState SetStyle SetToolTipText SetUserData Toggle "
        "Toggled",
    ),
    "TGGroupFrame": (
        "TGCompositeFrame",
        "GetDefaultFontStruct GetDefaultGC GetFontStruct GetNormGC GetTitle GetTitlePos "
        "HasOwnFont Rename SetTextColor SetTextFont SetTitle SetTitlePos",
    ),
    "TGButtonGroup": (
        "TGGroupFrame",
        "ButtonClicked ButtonPressed ButtonReleased Clicked Find GetButton GetCount Hide Insert "
        "IsBorderDrawn IsEnabled IsExclusive IsRadioButtonExclusive Pressed ReleaseButtons "
        "Released Remove SetBorderDrawn SetButton SetExclusive SetLayoutHints "
        "SetRadioButtonExclusive SetState Show",
    ),
    "TGCanvas": (
        "TGFrame",
        "AddFrame ClearViewPort GetContainer GetHScrollbar GetHsbPosition GetScrolling "
        "GetVScrollbar GetViewPort GetVsbPosition SetContainer SetHsbPosition SetScrolling "
        "SetVsbPosition",
    ),
    "TGTextButton": (
        "TGButton",
        "ChangeText GetBottomMargin GetDefaultFontStruct GetFontStruct GetLeftMargin "
        "GetRightMargin GetString GetText GetTextJustify GetTitle GetTopMargin GetWrapLength "
        "HasOwnFont SetBottomMargin SetFont SetLeftMargin SetMargins SetRightMargin SetText "
        "SetTextColor SetTextJustify SetTitle SetTopMargin SetWrapLength",
    ),
    "TGCheckButton": (
        "TGTextButton",
        "IsDisabledAndSelected SetDisabledAndSelected",
    ),
    "TGMainFrame": (
        "TGCompositeFrame",
        "BindKey CloseWindow DontCallClose GetBindList GetClassHints GetIconName GetIconPixmap "
        "GetMWMHints GetWMPosition GetWMSize GetWMSizeHints GetWMState GetWindowName RemoveBind "
        "SaveFrameAsCodeOrImage SaveSource SendCloseMessage SetClassHints SetIconName "
        "SetIconPixmap SetMWMHints SetWMPosition SetWMSize SetWMSizeHints SetWMState",
    ),
    "TGTransientFrame": (
        "TGMainFrame",
        "CenterOnParent GetMain",
    ),
    "TGColorDialog": (
        "TGTransientFrame",
        "AlphaColorSelected ColorSelected DoPreview GetCustomPalette GetPalette SetColorInfo "
        "SetCurrentColor",
    ),
    "TGColorFrame": (
        "TGFrame",
        "GetColor SetActive",
    ),
    "TGColorPalette": (
        "TGFrame TGWidget",
        "ColorSelected GetColorByIndex GetCurrentColor SetCellSize SetColor SetColors "
        "SetCurrentCellColor",
    ),
    "TGColorPick": (
        "TGFrame TGWidget",
        "ColorSelected GetCurrentColor SetColor",
    ),
    "TGColorPopup": (
        "TGCompositeFrame",
        "EndPopup PlacePopup PreviewAlphaColor PreviewColor",
    ),
    "TGColorSelect": (
        "TGCheckButton",
        "AlphaColorSelected ColorSelected Disable Enable GetColor Rename SetAlphaColor SetColor",
    ),
    "TGLayoutManager": (
        "",
        "GetDefaultSize IsModified Layout SetDefaultHeight SetDefaultWidth SetModified",
    ),
    "TGVerticalLayout": (
        "TGLayoutManager",
        "",
    ),
    "TGRowLayout": (
        "TGVerticalLayout",
        "",
    ),
    "TGColumnLayout": (
        "TGRowLayout",
        "",
    ),
    "TGComboBox": (
        "TGCompositeFrame TGWidget",
        "AddEntry Changed EnableTextInput FindEntry GetListBox GetNumberOfEntries GetSelected "
        "GetSelectedEntry GetTextEntry InsertEntry IsTextInputEnabled NewEntry RemoveEntries "
        "RemoveEntry ReturnPressed Select Selected SetEnabled SetTopEntry SortByName",
    ),
    "TGComboBoxPopup": (
        "TGCompositeFrame",
        "EndPopup KeyPressed PlacePopup SetListBox",
    ),
    "TGCommandPlugin": (
        "TGMainFrame",
        "CheckRemote GetHistAdd HandleArrows HandleCommand HandleTab HandleTextChanged SetHistAdd "
        "ToggleTimer",
    ),
    "TGContainer": (
        "TGCompositeFrame",
        "AdjustPosition Associate ClearViewPort Clicked CurrentChanged DoubleClicked DrawRegion "
        "End FindFrame FindFrameByName FindItem GetCanvas GetHScrollbar GetLastActive "
        "GetMessageWindow GetNextSelected GetObjPicture GetPageDimension GetPagePosition "
        "GetVScrollbar Home InvertSelection KeyPressed LineDown LineLeft LineRight LineUp "
        "NumItems NumSelected OnMouseOver PageDown PageUp RemoveItem ReturnPressed Search "
        "SelectAll SetDragPixmap SetHsbPosition SetPageDimension SetPagePosition SetVsbPosition "
        "SpacePressed UnSelectAll",
    ),
    "TGDNDManager": (
        "",
        "Drag Drop EndDrag GetDNDActionAsk GetDNDActionCopy GetDNDActionDescrip GetDNDActionLink "
        "GetDNDActionList GetDNDActionMove GetDNDActionPrivate GetDNDAware GetDNDDrop GetDNDEnter "
        "GetDNDFinished GetDNDLeave GetDNDPosition GetDNDProxy GetDNDSelection GetDNDStatus "
        "GetDNDTypeList GetDNDVersion GetMainFrame GetSource GetTarget GetTypeList GetXCDNDData "
        "HandleClientMessage HandleSelection HandleSelectionRequest HandleTimer IsDragging "
        "RemoveRootProxy SetDragPixmap SetMainFrame SetRootProxy StartDrag",
    ),
    "TGDimension": (
        "",
        "",
    ),
    "TGDockButton": (
        "TGButton",
        "",
    ),
    "TGDockHideButton": (
        "TGDockButton",
        "SetAspectRatio",
    ),
    "TGDockableFrame": (
        "TGCompositeFrame TGWidget",
        "DockContainer Docked EnableHide EnableUndock GetContainer GetUndocked HideContainer "
        "IsFixedSize IsHidden IsUndocked SetFixedSize ShowContainer UndockContainer Undocked",
    ),
    "TGDoubleSlider": (
        "TGFrame TGWidget",
        "GetMaxPosition GetMaxPositionD GetMaxPositionL GetMinPosition GetMinPositionD "
        "GetMinPositionL GetPosition PositionChanged Pressed Released SetPosition SetRange "
        "SetScale",
    ),
    "TGDoubleHSlider": (
        "TGDoubleSlider",
        "",
    ),
    "TGDoubleVSlider": (
        "TGDoubleSlider",
        "",
    ),
    "TGDragWindow": (
        "TGFrame",
        "GetInputId HasWindow",
    ),
    "TGEventHandler": (
        "",
        "Activate DeActivate HandleButton HandleColormapChange HandleConfigureNotify "
        "HandleCrossing HandleDoubleClick HandleEvent HandleFocusChange HandleKey HandleMotion "
        "HandleSelection HandleSelectionClear HandleSelectionRequest IsActive ProcessMessage "
        "ProcessedEvent Repaint SendMessage",
    ),
    "TGFSComboBox": (
        "TGComboBox",
        "Update",
    ),
    "TGFileBrowser": (
        "TGMainFrame",
        "Add AddFSDirectory AddKey AddRemoteFile ApplyFilter BrowseObj Chdir CheckFiltered "
        "CheckRemote CheckSorted Checked Clicked DirName DoubleClicked FormatFileInfo "
        "FullPathName GetDrawOption GetFilePictures GetListTree GetNewBrowser GetObjPicture "
        "GetRootDir GotoDir PadModified RecursiveRemove Refresh RequestFilter Selected "
        "SetNewBrowser Show ToggleSort Update XXExecuteDefaultAction",
    ),
    "TGLVContainer": (
        "TGContainer",
        "AddItem GetHeader GetListView GetMaxItemSize GetMaxSubnameWidth GetMultipleSelection "
        "GetSelectedEntries GetSelectedItems GetViewMode RemoveItemWithData SelectEntry "
        "SetColHeaders SetColumns SetDefaultHeaders SetHeader SetHeaders SetListView "
        "SetMultipleSelection SetViewMode",
    ),
    "TGFileContainer": (
        "TGLVContainer",
        "AddFile AddRemoteFile ChangeDirectory DisplayDirectory GetDirectory GetDisplayStat "
        "GetFilePictures SetDisplayStat SetFilter Sort StartRefreshTimer StopRefreshTimer",
    ),
    "TGFileDialog": (
        "TGTransientFrame",
        "",
    ),
    "TGFileInfo": (
        "",
        "DeleteFileNamesList SetFilename SetIniDir SetMultipleSelection",
    ),
    "TGLVEntry": (
        "TGFrame",
        "GetItemName GetPicture GetSubname GetSubnameWidth GetSubnames GetTitle GetUserData "
        "GetViewMode SetCheckedEntry SetColumns SetItemName SetPictures SetSubnames SetTitle "
        "SetUserData SetViewMode",
    ),
    "TGFileItem": (
        "TGLVEntry",
        "GetDNDdata GetGid GetModTime GetType GetUid IsSymLink SetDNDData SetDNDObject",
    ),
    "TGFont": (
        "",
        "ComputeTextLayout DrawChars DrawCharsExp GetFontAttributes GetFontHandle GetFontMetrics "
        "GetFontStruct MeasureChars PostscriptFontName Print TextHeight TextWidth UnderlineChars "
        "XTextWidth",
    ),
    "TGFontDialog": (
        "TGTransientFrame",
        "AlignSelected ColorSelected EnableAlign FontSelected SetAlign SetColor SetFont "
        "UpdateStyleSize",
    ),
    "TGFontPool": (
        "TGObject",
        "FindFont FindFontByHandle FreeAttributeInfo FreeFont FreeFontFamilies GetAttributeInfo "
        "GetFont GetFontFamilies NameOfFont ParseFontName Print",
    ),
    "TGFontTypeComboBox": (
        "TGComboBox",
        "",
    ),
    "TGFrameElement": (
        "",
        "Print ls",
    ),
    "TGFrameElementPack": (
        "TGFrameElement",
        "",
    ),
    "TGGC": (
        "",
        "GetArcMode GetAttributes GetBackground GetCapStyle GetClipMask GetClipXOrigin "
        "GetClipYOrigin GetDashLen GetDashOffset GetDashes GetFillRule GetFillStyle GetFont "
        "GetForeground GetFunction GetGC GetGraphicsExposures GetJoinStyle GetLineStyle "
        "GetLineWidth GetMask GetPlaneMask GetStipple GetSubwindowMode GetTile GetTileStipXOrigin "
        "GetTileStipYOrigin Print SetArcMode SetAttributes SetBackground SetCapStyle SetClipMask "
        "SetClipXOrigin SetClipYOrigin SetDashList SetDashOffset SetFillRule SetFillStyle SetFont "
        "SetForeground SetFunction SetGraphicsExposures SetJoinStyle SetLineStyle SetLineWidth "
        "SetPlaneMask SetStipple SetSubwindowMode SetTile SetTileStipXOrigin SetTileStipYOrigin",
    ),
    "TGGCPool": (
        "TGObject",
        "FindGC FreeGC GetGC Print",
    ),
    "TGGotoDialog": (
        "TGTransientFrame",
        "",
    ),
    "TGHButtonGroup": (
        "TGButtonGroup",
        "",
    ),
    "TGProgressBar": (
        "TGFrame",
        "Format GetBarColor GetBarType GetDefaultFontStruct GetDefaultGC GetFillType "
        "GetFontStruct GetFormat GetMax GetMin GetNormGC GetPosition GetShowPos GetValueFormat "
        "Increment Percent Reset SetBarColor SetBarType SetFillType SetMax SetMin SetPosition "
        "SetRange ShowPos UsePercent",
    ),
    "TGHProgressBar": (
        "TGProgressBar",
        "ShowPosition",
    ),
    "TGScrollBar": (
        "TGFrame TGWidget",
        "GetBckgndPixmap GetHead GetPageSize GetPosition GetRange GetScrollBarWidth GetSlider "
        "GetSmallIncrement GetTail GrabPointer IsAccelerated PageSizeChanged PositionChanged "
        "RangeChanged SetAccelerated SetDragging SetPosition SetRange SetSmallIncrement",
    ),
    "TGHScrollBar": (
        "TGScrollBar",
        "",
    ),
    "TGSlider": (
        "TGFrame TGWidget",
        "ChangeSliderPic GetMaxPosition GetMinPosition GetPosition GetScale PositionChanged "
        "Pressed Released SetEnabled SetPosition SetRange SetScale SetState",
    ),
    "TGHSlider": (
        "TGSlider",
        "",
    ),
    "TGSplitter": (
        "TGFrame",
        "DragStarted GetExternalHandler Moved SetExternalHandler SetFrame",
    ),
    "TGHSplitter": (
        "TGSplitter",
        "GetAbove GetFrame IsAbove",
    ),
    "TGHorizontalFrame": (
        "TGCompositeFrame",
        "",
    ),
    "TGHeaderFrame": (
        "TGHorizontalFrame",
        "SetColumnsInfo",
    ),
    "TGHorizontal3DLine": (
        "TGFrame",
        "",
    ),
    "TGHorizontalLayout": (
        "TGVerticalLayout",
        "",
    ),
    "TGString": (
        "",
        "Draw DrawWrapped GetLength GetLines GetString SetString",
    ),
    "TGHotString": (
        "TGString",
        "GetHotChar GetHotPos",
    ),
    "TGIcon": (
        "TGFrame",
        "ChangeBackgroundColor GetImage GetPicture Reset SetImage SetImagePath SetPicture",
    ),
    "TGLBEntry": (
        "TGFrame",
        "EntryId Toggle Update",
    ),
    "TGTextLBEntry": (
        "TGLBEntry",
        "GetDefaultFontStruct GetDefaultGC GetFontStruct GetNormGC GetText GetTitle SetText "
        "SetTitle",
    ),
    "TGIconLBEntry": (
        "TGTextLBEntry",
        "GetPicture SetPicture",
    ),
    "TGIdleHandler": (
        "",
        "HandleEvent",
    ),
    "TGPictureButton": (
        "TGButton",
        "GetDisabledPicture GetPicture SetDisabledPicture SetPicture",
    ),
    "TGImageMap": (
        "TGPictureButton",
        "AddRegion CreatePopup DoubleClicked GetNavMode GetPopup OnMouseOut OnMouseOver "
        "RegionClicked SetCursor",
    ),
    "TGInputDialog": (
        "TGTransientFrame",
        "",
    ),
    "TGInsets": (
        "",
        "",
    ),
    "TGLBContainer": (
        "TGContainer",
        "ActivateItem AddEntry AddEntrySort GetListBox GetMultipleSelections GetPos GetSelected "
        "GetSelectedEntries GetSelectedEntry GetSelection InsertEntry RemoveEntries RemoveEntry "
        "Select SetListBox SetMultipleSelections",
    ),
    "TGLabel": (
        "TGFrame",
        "ChangeText Disable Enable Get3DStyle GetBottomMargin GetDefaultFontStruct GetDefaultGC "
        "GetFont GetFontStruct GetLeftMargin GetNormGC GetRightMargin GetText GetTextJustify "
        "GetTitle GetTopMargin GetWrapLength HasOwnFont IsDisabled Set3DStyle SetMargins SetText "
        "SetTextColor SetTextFont SetTextJustify SetTitle SetWrapLength",
    ),
    "TGLayoutHints": (
        "",
        "GetLayoutHints GetPadBottom GetPadLeft GetPadRight GetPadTop Print SetLayoutHints "
        "SetPadBottom SetPadLeft SetPadRight SetPadTop ls",
    ),
    "TGLineLBEntry": (
        "TGTextLBEntry",
        "GetLineGC GetLineStyle GetLineWidth SetLineStyle SetLineWidth",
    ),
    "TGLineStyleComboBox": (
        "TGComboBox",
        "",
    ),
    "TGLineWidthComboBox": (
        "TGComboBox",
        "",
    ),
    "TGListBox": (
        "TGCompositeFrame TGWidget",
        "AddEntry AddEntrySort DoubleClicked FindEntry GetContainer GetEntry GetItemVsize "
        "GetMultipleSelections GetNumberOfEntries GetScrollBar GetSelected GetSelectedEntries "
        "GetSelectedEntry GetSelection GetVScrollbar GetViewPort InsertEntry IntegralHeight "
        "NewEntry RemoveEntries RemoveEntry Select Selected SelectionChanged "
        "SetMultipleSelections SetTopEntry SortByName",
    ),
    "TGTileLayout": (
        "TGLayoutManager",
        "",
    ),
    "TGListDetailsLayout": (
        "TGTileLayout",
        "",
    ),
    "TGListLayout": (
        "TGTileLayout",
        "",
    ),
    "TGListTree": (
        "TGContainer",
        "AddItem AddRoot CheckAllChildren CheckItem Checked ClearHighlighted CloseItem "
        "DataDropped DeleteChildren DeleteItem DeleteSelected DisableOpen DrawActive DrawOutline "
        "FindChildByData FindChildByName FindItemByObj FindItemByPathname FindSiblingByData "
        "FindSiblingByName FontAscent FontHeight GetBelowMouse GetCheckMode GetChecked "
        "GetCheckedChildren GetCheckedPic GetClosedPic GetColorMode GetCurrent GetFirstItem "
        "GetOpenPic GetPathnameFromItem GetSelected GetUncheckedPic HasUserControl "
        "HighlightChildren HighlightItem IsEventHandled MouseOver OpenItem RecursiveDeleteItem "
        "RenameItem RenameSelected Reparent ReparentChildren SetAutoCheckBoxPic SetAutoTips "
        "SetCanvas SetCheckBox SetCheckMode SetColorMode SetEventHandled SetSelected "
        "SetToolTipItem SetToolTipText SetUserControl Sort SortChildren SortSiblings TextWidth "
        "ToggleItem UnselectAll",
    ),
    "TGListTreeItem": (
        "",
        "CheckAllChildren CheckChildren CheckItem ClearColor GetActiveColor GetCheckBoxPicture "
        "GetColor GetFirstChild GetLastChild GetNextSibling GetParent GetPicWidth GetPicture "
        "GetPrevSibling GetText GetTextLength GetTipText GetTipTextLength GetUserData HandleDrag "
        "HandleDrop HandlesDragAndDrop HasCheckBox HasCheckedChild HasColor HasUnCheckedChild "
        "IsActive IsChecked IsDNDSource IsDNDTarget IsOpen Rename SetActive SetCheckBox "
        "SetCheckBoxPictures SetColor SetDNDSource SetDNDTarget SetOpen SetPictures SetText "
        "SetTipText SetUserData Toggle UpdateState",
    ),
    "TGListTreeItemStd": (
        "TGListTreeItem",
        "",
    ),
    "TGListView": (
        "TGCanvas",
        "AdjustHeaders Clicked DoubleClicked GetHeader GetHeaderButtons GetMaxItemSize "
        "GetNumColumns GetViewMode LayoutHeader ResizeColumns ScrollHeader SelectionChanged "
        "SetDefaultColumnWidth SetDefaultHeaders SetHeader SetHeaders SetIncrements SetViewMode",
    ),
    "TGLongPosition": (
        "",
        "",
    ),
    "TGMatrixLayout": (
        "TGLayoutManager",
        "",
    ),
    "TGMdiButtons": (
        "TGCompositeFrame",
        "GetButton",
    ),
    "TGMdiContainer": (
        "TGFrame",
        "",
    ),
    "TGMdiWinResizer": (
        "TGFrame TGWidget",
        "SetMinSize SetResizeMode",
    ),
    "TGMdiCornerWinResizer": (
        "TGMdiWinResizer",
        "",
    ),
    "TGMdiDecorFrame": (
        "TGCompositeFrame",
        "CloseWindow GetLeftVR GetLowerHR GetLowerLeftCR GetLowerRightCR GetMdiButtons "
        "GetMdiFrame GetMinUserPlacement GetMinimizedX GetMinimizedY GetPreResizeHeight "
        "GetPreResizeWidth GetPreResizeX GetPreResizeY GetRightVR GetTitleBar GetUpperHR "
        "GetUpperLeftCR GetUpperRightCR GetWindowIcon GetWindowName IsCurrent IsMaximized "
        "IsMinimized Maximize Minimize SetCurrent SetDecorBorderWidth SetMdiButtons "
        "SetMinUserPlacement SetMinimizedX SetMinimizedY SetPreResizeHeight SetPreResizeWidth "
        "SetPreResizeX SetPreResizeY SetResizeMode SetWindowIcon",
    ),
    "TGMdiFrame": (
        "TGCompositeFrame",
        "CloseWindow DontCallClose GetMdiHints GetWindowIcon GetWindowName Help SetMdiHints "
        "SetWindowIcon",
    ),
    "TGMdiFrameList": (
        "",
        "GetCycleNext GetCyclePrev GetDecorFrame GetFrameId GetNext GetPrev SetCycleNext "
        "SetCyclePrev SetDecorFrame SetFrameId SetNext SetPrev",
    ),
    "TGMdiGeometry": (
        "",
        "",
    ),
    "TGMdiHorizontalWinResizer": (
        "TGMdiWinResizer",
        "",
    ),
    "TGMdiMainFrame": (
        "TGCanvas",
        "ArrangeFrames ArrangeMinimized Cascade CirculateDown CirculateUp Close CloseAll "
        "ConfigureWindow ContextHelp FrameClosed FrameCreated FrameMaximized FrameMinimized "
        "FrameRestored FramesArranged FreeMove FreeSize GetBBox GetCurrent GetMdiFrame GetMenu "
        "GetMinimizedBBox GetNumberOfFrames GetWinListMenu GetWindowGeometry GetWindowList "
        "IsMaximized IsMinimized Maximize Minimize Restore SetCurrent SetResizeMode "
        "TileHorizontal TileVertical UpdateMdiButtons",
    ),
    "TGMdiMenuBar": (
        "TGCompositeFrame",
        "AddPopup GetMenuBar",
    ),
    "TGMdiTitleBar": (
        "TGCompositeFrame",
        "GetButtons GetWinIcon GetWinName GetX0 GetY0 IsLeftButPressed IsMidButPressed "
        "IsRightButPressed SetLeftButPressed SetMidButPressed SetRightButPressed "
        "SetTitleBarColors SetX0 SetY0",
    ),
    "TGMdiTitleIcon": (
        "TGIcon",
        "GetPopup",
    ),
    "TGMdiVerticalWinResizer": (
        "TGMdiWinResizer",
        "",
    ),
    "TGMenuBar": (
        "TGHorizontalFrame",
        "AddPopup AddTitle GetCurrent GetLastOnLeft GetPopup GetTitles PopupConnection "
        "RemovePopup",
    ),
    "TGMenuEntry": (
        "",
        "GetEh GetEntryId GetEw GetEx GetEy GetLabel GetName GetPic GetPopup GetShortcut "
        "GetShortcutText GetStatus GetType GetUserData",
    ),
    "TGMenuTitle": (
        "TGFrame",
        "DoSendMessage GetDefaultFontStruct GetDefaultGC GetDefaultSelectedGC GetHotKeyCode "
        "GetMenu GetState GetTextColor SetState SetTextColor",
    ),
    "TGMime": (
        "",
        "",
    ),
    "TGMimeTypes": (
        "",
        "AddType GetAction GetIcon GetType HasChanged Print SaveMimes",
    ),
    "TGMsgBox": (
        "TGTransientFrame",
        "",
    ),
    "TGNumberFormat": (
        "",
        "",
    ),
    "TGNumberEntry": (
        "TGCompositeFrame TGWidget TGNumberFormat",
        "GetButtonDown GetButtonUp GetDate GetHexNumber GetIntNumber GetNumAttr GetNumLimits "
        "GetNumMax GetNumMin GetNumStyle GetNumber GetNumberEntry GetTime IncreaseNumber "
        "IsLogStep Modified SetButtonToNum SetDate SetFormat SetHexNumber SetIntNumber "
        "SetLimitValues SetLimits SetLogStep SetNumAttr SetNumLimits SetNumStyle SetNumber "
        "SetState SetText SetTime ValueChanged ValueSet",
    ),
    "TGTextEntry": (
        "TGFrame TGWidget",
        "AppendText Backspace Clear CursorLeft CursorOutDown CursorOutLeft CursorOutRight "
        "CursorOutUp CursorRight CursorWordBackward CursorWordForward Cut Del Deselect "
        "DoubleClicked End GetAlignment GetBuffer GetCursorPosition GetDefaultFontStruct "
        "GetDefaultGC GetDisplayText GetEchoMode GetFontStruct GetInsertMode GetMarkedText "
        "GetMaxLength GetText GetTextColor GetTitle GetToolTip HasMarkedText HasOwnFont Home "
        "Insert InsertText IsEdited IsFrameDrawn MarkWord MaxMark MinMark NewMark Remove "
        "RemoveText ReturnPressed SelectAll SetAlignment SetCursorPosition SetDefaultSize "
        "SetEchoMode SetEdited SetEnabled SetFocus SetFont SetFrameDrawn SetInsertMode "
        "SetMaxLength SetState SetText SetTextColor SetTitle SetToolTipText ShiftTabPressed "
        "TabPressed TextChanged",
    ),
    "TGNumberEntryField": (
        "TGTextEntry TGNumberFormat",
        "GetCharWidth GetDate GetHexNumber GetIntNumber GetNumAttr GetNumLimits GetNumMax "
        "GetNumMin GetNumStyle GetNumber GetTime IncreaseNumber InvalidInput IsLogStep SetDate "
        "SetFormat SetHexNumber SetIntNumber SetLimits SetLogStep SetNumber SetTime",
    ),
    "TGNumberEntryLayout": (
        "TGLayoutManager",
        "",
    ),
    "TGPack": (
        "TGCompositeFrame",
        "AddFrameWithWeight DeleteFrame EqualizeFrames GetUseSplitters GetVertical "
        "HandleSplitterResize HandleSplitterStart SetUseSplitters SetVertical",
    ),
    "TGPasswdDialog": (
        "",
        "CloseWindow DoClose ReturnPressed",
    ),
    "TGPicture": (
        "",
        "Draw GetHeight GetMask GetName GetPicture GetWidth Hash HashName IsScaled Print",
    ),
    "TGPicturePool": (
        "",
        "FreePicture GetPath GetPicture GetPictureOrEmpty Print",
    ),
    "TGPopupMenu": (
        "TGFrame",
        "Activated AddEntry AddLabel AddPopup AddSeparator Associate CheckEntry CheckEntryByData "
        "DefaultEntry DeleteEntry DisableEntry EnableEntry EndMenu GetCurrent GetEntry "
        "GetEntrySep GetListOfEntries GetMenuBar HideEntry Highlighted IsEntryChecked "
        "IsEntryEnabled IsEntryHidden IsEntryRChecked PlaceMenu PoppedDown PoppedUp RCheckEntry "
        "SetEntrySep SetMenuBar UnCheckEntries UnCheckEntry UnCheckEntryByData",
    ),
    "TGPosition": (
        "",
        "",
    ),
    "TGPrintDialog": (
        "TGTransientFrame",
        "GetPrinters",
    ),
    "TGRadioButton": (
        "TGTextButton",
        "IsDisabledAndSelected SetDisabledAndSelected",
    ),
    "TGRectMap": (
        "",
        "Contains",
    ),
    "TGRectangle": (
        "",
        "Area Contains Empty Intersects IsEmpty LeftTop Merge RightBottom Size",
    ),
    "TGRedirectOutputGuard": (
        "",
        "Update",
    ),
    "TGRegion": (
        "",
        "Contains Eor GetDimension GetPosition Intersect IsEmpty IsNull Subtract Unite",
    ),
    "TGRegionWithId": (
        "TGRegion",
        "DisplayPopup GetId GetPopup GetToolTipText SetPopup SetToolTipText",
    ),
    "TGResourcePool": (
        "TGObject",
        "GetBlackColor GetBlackGC GetCheckeredBitmap GetCheckeredPixmap GetClipboard "
        "GetDefaultColormap GetDefaultCursor GetDefaultFont GetDocumentBckgndGC "
        "GetDocumentBckgndPicture GetDocumentBgndColor GetDocumentFgndColor GetDocumentFixedFont "
        "GetDocumentGC GetDocumentPropFont GetFocusHiliteGC GetFontPool GetFrameBckgndGC "
        "GetFrameBckgndPicture GetFrameBgndColor GetFrameFgndColor GetFrameGC GetFrameHiliteColor "
        "GetFrameHiliteGC GetFrameShadowColor GetFrameShadowGC GetGCPool GetGrabCursor "
        "GetHighLightColor GetIconFont GetMenuFont GetMenuHiliteFont GetMimeTypes GetPicturePool "
        "GetSelectedBckgndGC GetSelectedBgndColor GetSelectedFgndColor GetSelectedGC "
        "GetStatusFont GetTextCursor GetTipBgndColor GetTipFgndColor GetTipGC GetWaitCursor "
        "GetWhiteColor GetWhiteGC",
    ),
    "TGScrollBarElement": (
        "TGFrame",
        "IsEnabled SetEnabled SetState",
    ),
    "TGSearchDialog": (
        "TGTransientFrame",
        "GetType IsClose SearchDialog SetClose TextEntered",
    ),
    "TGSearchType": (
        "",
        "",
    ),
    "TGSelectedPicture": (
        "TGPicture",
        "",
    ),
    "TGShapedFrame": (
        "TGCompositeFrame",
        "GetImage GetPicture",
    ),
    "TGShutter": (
        "TGCompositeFrame",
        "AddItem AddPage EnableItem GetItem GetSelectedItem RemoveItem RemovePage RenamePage "
        "Selected SetDefaultSize SetSelectedItem",
    ),
    "TGVerticalFrame": (
        "TGCompositeFrame",
        "",
    ),
    "TGShutterItem": (
        "TGVerticalFrame TGWidget",
        "GetButton GetContainer Selected",
    ),
    "TGTable": (
        "TGCompositeFrame TGWidget",
        "FindCell GetCHdrFrame GetCanvas GetCell GetColumn GetColumnHeader GetCurrentRange "
        "GetHeaderBackground GetInterface GetNDataCells GetNDataColumns GetNDataRows "
        "GetNTableCells GetNTableColumns GetNTableRows GetRHdrFrame GetRow GetRowBackground "
        "GetRowHeader GetTableHeader Goto GotoTableRange MoveTable NextChunk PreviousChunk "
        "ScrollCHeaders ScrollRHeaders SetDefaultColors SetEvenRowBackground SetHeaderBackground "
        "SetOddRowBackground Show Update UpdateView UserRangeChange",
    ),
    "TGSimpleTable": (
        "TGTable",
        "",
    ),
    "TGSimpleTableInterface": (
        "",
        "GetColumnHeader GetNColumns GetNRows GetRowHeader GetValue GetValueAsString",
    ),
    "TGSpeedo": (
        "TGFrame TGWidget",
        "Build DisableMeanMark DisablePeakMark DisableThreshold EnableMeanMark EnablePeakMark "
        "EnableThreshold GetImage GetMean GetOdoVal GetPeakVal GetPicture GetScaleMax GetScaleMin "
        "Glow IsThresholdActive LedClicked OdoClicked ResetPeakVal SetBufferSize SetDisplayText "
        "SetLabelText SetMeanValue SetMinMaxScale SetOdoValue SetScaleValue SetThresholdColors "
        "SetThresholds StepScale",
    ),
    "TGSplitButton": (
        "TGTextButton",
        "HandleMenu IsSplit ItemClicked MBClicked MBPressed MBReleased SetMBState SetSplit",
    ),
    "TGSplitFrame": (
        "TGCompositeFrame",
        "Close CloseAndCollapse Docked ExtractFrame GetFirst GetFrame GetHRatio GetSecond "
        "GetSplitTool GetSplitter GetTopFrame GetUndocked GetWRatio HSplit MapToSPlitTool "
        "OnSplitterClicked SetHRatio SetWRatio SplitHor SplitHorizontal SplitVer SplitVertical "
        "SwallowBack SwitchFrames SwitchToMain UnSplit Undocked VSplit",
    ),
    "TGSplitTool": (
        "TGCompositeFrame",
        "AddRectangle DoRedraw Hide Reset SetPosition Show",
    ),
    "TGStatusBar": (
        "TGHorizontalFrame",
        "AddText Draw3DCorner GetBarPart GetText SetParts SetText",
    ),
    "TGTab": (
        "TGCompositeFrame TGWidget",
        "AddTab CloseTab GetContainer GetCurrent GetCurrentContainer GetCurrentTab "
        "GetDefaultFontStruct GetDefaultGC GetNumberOfTabs GetTabContainer GetTabHeight GetTabTab "
        "IsScrollingEnabled NewTab RemoveTab Removed Selected SetEnabled SetScrollingEnabled "
        "SetTab SetText",
    ),
    "TGTabElement": (
        "TGFrame",
        "GetString GetText IsCloseShown IsEnabled SetActive SetEnabled SetText ShowClose",
    ),
    "TGTabLayout": (
        "TGLayoutManager",
        "",
    ),
    "TGTableCell": (
        "TGFrame",
        "GetColumn GetDefaultFontStruct GetDefaultGC GetImage GetLabel GetRow GetTextJustify "
        "Select SelectColumn SelectRow SetFont SetImage SetLabel SetTextJustify",
    ),
    "TGTableFrame": (
        "",
        "DrawRegion GetFrame HandleMouseWheel SetCanvas",
    ),
    "TGTableHeader": (
        "TGTableCell",
        "GetType SetDefaultLabel SetPosition Sort UpdatePosition",
    ),
    "TGTableHeaderFrame": (
        "TGCompositeFrame",
        "DrawRegion",
    ),
    "TGTableLayout": (
        "TGLayoutManager",
        "",
    ),
    "TGTableLayoutHints": (
        "TGLayoutHints",
        "GetAttachBottom GetAttachLeft GetAttachRight GetAttachTop",
    ),
    "TGText": (
        "",
        "AddText Append AsString BreakLine Clear ColCount DelChar DelLine DelText GetChar "
        "GetCurrentLine GetFileName GetLine GetLineLength GetLongestLine InsChar InsLine InsText "
        "IsSaved Load LoadBuffer ReTab Replace RowCount Save Search",
    ),
    "TGTextBuffer": (
        "",
        "AddText Clear GetBufferLength GetString GetTextLength RemoveText",
    ),
    "TGView": (
        "TGCompositeFrame TGWidget",
        "Clear DrawRegion GetCanvas GetScrollPosition GetScrollValue GetViewWhiteGC "
        "GetVirtualSize ScrollCanvas ScrollDown ScrollLeft ScrollRight ScrollToPosition ScrollUp "
        "SetVisibleStart ToPhysical ToVirtual UpdateBackgroundStart",
    ),
    "TGHtml": (
        "TGView",
        "AppendArglist ButtonClicked CellSpacing CheckToggled Clear DrawRegion DumpToken "
        "ElementCoords EncodeText FindEndNest FormAction FormCreate GetBaseUri GetFont "
        "GetFontName GetHref GetImage GetInputElement GetMap GetMarginHeight GetMarginWidth "
        "GetRulePadding GetRuleRelief GetTableRelief GetText GetTokenName GotoAnchor "
        "HandleButton HandleFocusChange HandleHtmlInput HandleIdleEvent HandleMenu HandleMotion "
        "HandleRadioButton HandleTimer InArea InputSelected IsVisited ItemLayout ListTokens "
        "LoadImage MouseDown MouseOver MoveVertically ParseText PrintList ProcessApplet "
        "ProcessFrame ProcessMessage ProcessScript ProcessToken RadioChanged ResetBlocks "
        "ResolveUri SaveFileAs SavePrimitive SetBaseUri SetRuleRelief SetTableRelief "
        "SubmitClicked TableDimensions TableText UnderlineLinks",
    ),
    "TGTextView": (
        "TGView",
        "AddLine AddLineFast AddText AdjustWidth Clicked Copy DataChanged DataDropped "
        "DoubleClicked GetText IsMarked IsReadOnly IsSaved LoadBuffer LoadFile Marked "
        "ReturnHeighestColHeight ReturnLineCount ReturnLineLength ReturnLongestLine "
        "ReturnLongestLineWidth Search SelectAll SetBackground SetFont SetHsbPosition SetReadOnly "
        "SetSBRange SetSelectBack SetSelectFore SetText SetVsbPosition ShowBottom ShowTop "
        "ToObjXCoord ToObjYCoord ToScrXCoord ToScrYCoord Update",
    ),
    "TGTextEdit": (
        "TGTextView",
        "BreakLine Closed Cut DelChar EnableCursorWithoutFocus EnableMenu End FindAgain "
        "GetCurrentPos GetHistory GetInsertMode GetMenu Goto Home InsChar "
        "IsCursorEnabledithoutFocus IsMenuEnabled LineDown LineUp NextChar Opened Paste PrevChar "
        "Replace SaveFile Saved SavedAs ScreenDown ScreenUp SetCurrent SetFocus SetInsertMode",
    ),
    "TGTextEditor": (
        "TGMainFrame",
        "About AddLine AddLineFast AddText ClearText CompileMacro DataChanged DataDropped "
        "ExecuteMacro GetText Goto InterruptMacro IsSaved LoadBuffer LoadFile PrintText SaveFile "
        "SaveFileAs Search SetText",
    ),
    "TGTextLayout": (
        "",
        "CharBbox DistanceToText DrawText IntersectText PointToChar ToPostscript UnderlineChar",
    ),
    "TGTextLine": (
        "",
        "Clear DelChar DelText GetChar GetLineLength GetText GetWord InsChar InsText",
    ),
    "TGTextViewStreamBuf": (
        "",
        "",
    ),
    "TGTextViewostream": (
        "TGTextView",
        "",
    ),
    "TGToolBar": (
        "TGCompositeFrame",
        "AddButton ButtonClicked ButtonPressed ButtonReleased ChangeIcon Clicked GetButton "
        "Pressed Released SetId",
    ),
    "TGToolTip": (
        "TGCompositeFrame",
        "GetText Hide Reset SetDelay SetPosition SetText Show",
    ),
    "TGTreeLBEntry": (
        "TGLBEntry",
        "GetDefaultFontStruct GetDefaultGC GetPath GetPicture GetText",
    ),
    "TGTripleHSlider": (
        "TGDoubleHSlider",
        "DrawPointer GetPointerPosition GetPointerPositionD GetPointerPositionL "
        "PointerPositionChanged SetConstrained SetPointerPosition SetRelative",
    ),
    "TGTripleVSlider": (
        "TGDoubleVSlider",
        "DrawPointer GetPointerPosition GetPointerPositionD GetPointerPositionL "
        "PointerPositionChanged SetConstrained SetPointerPosition SetRelative",
    ),
    "TGUndockedFrame": (
        "TGTransientFrame",
        "FixSize",
    ),
    "TGUnknownWindowHandler": (
        "",
        "HandleEvent",
    ),
    "TGVButtonGroup": (
        "TGButtonGroup",
        "",
    ),
    "TGVSplitter": (
        "TGSplitter",
        "GetFrame GetLeft IsLeft",
    ),
    "TGVFileSplitter": (
        "TGVSplitter",
        "ButtonPressed ButtonReleased DoubleClicked LayoutHeader LayoutListView",
    ),
    "TGVProgressBar": (
        "TGProgressBar",
        "",
    ),
    "TGVScrollBar": (
        "TGScrollBar",
        "",
    ),
    "TGVSlider": (
        "TGSlider",
        "",
    ),
    "TGVertical3DLine": (
        "TGFrame",
        "",
    ),
    "TGViewFrame": (
        "TGCompositeFrame",
        "",
    ),
    "TGViewPort": (
        "TGCompositeFrame",
        "GetContainer GetHPos GetVPos SetContainer SetHPos SetPos SetVPos",
    ),
    "TGXYLayout": (
        "TGLayoutManager",
        "NewSize",
    ),
    "TGXYLayoutHints": (
        "TGLayoutHints",
        "GetFlag GetH GetW GetX GetY SetFlag SetH SetW SetX SetY",
    ),
    "TGuiBldAction": (
        "",
        "",
    ),
    "TGuiBuilder": (
        "",
        "AddAction AddSection ExecuteAction GetAction Hide Instance IsExecutable SetAction Show",
    ),
    "TRootApplication": (
        "",
        "Client Hide Iconify Init IsCmdThread Lower Open Raise Show",
    ),
    "TRootBrowser": (
        "TGMainFrame",
        "Add BrowseObj Checked CloneBrowser CloseTab CloseTabs CreateBrowser DoTab DoubleClicked "
        "EventInfo ExecPlugin ExecuteDefaultAction GetActBrowser GetActFrame GetDrawOption "
        "GetStatusBar GetTab GetTabBottom GetTabLeft GetTabRight GetToolbarFrame HandleMenu "
        "InitPlugins IsCloseTabShown IsWebGUI NewBrowser RecursiveRemove RecursiveReparent "
        "Refresh RemoveTab SetActBrowser SetStatusText SetTab SetTabTitle Show ShowCloseTab "
        "ShowMenu StartEmbedding StopEmbedding SwitchMenus",
    ),
    "TRootBrowserLite": (
        "TGMainFrame",
        "Add AddCheckBox AddToBox AddToTree BrowseObj CheckObjectItem Checked CloseTabs "
        "DoubleClicked ExecMacro ExecuteDefaultAction GetDrawOption GetIconBox GetListTree "
        "GetMenuBar GetStatusBar GetToolBar Iconify InterruptMacro NewBrowser RecursiveRemove "
        "Refresh RemoveCheckBox ResizeBrowser SetDefaults SetSortMode SetStatusText Show "
        "ShowStatusBar ShowToolBar",
    ),
    "TRootCanvas": (
        "TGMainFrame",
        "Activated AdjustSize Close EventInfo FitCanvas ForceUpdate GetCheight GetCwidth "
        "GetMenuBar GetMenuBarItemLayout GetStatusBar GetToolDock GetWindowGeometry HasEditor "
        "HasMenuBar HasStatusBar HasToolBar HasToolTips Iconify InitWindow PrintCanvas "
        "SetCanvasSize SetStatusText SetWindowPosition SetWindowSize SetWindowTitle Show "
        "ShowEditor ShowMenuBar ShowStatusBar ShowToolBar ShowToolTips UpdateViewWithMenu",
    ),
    "TRootContextMenu": (
        "TGPopupMenu",
        "Dialog DisplayPopup DrawEntry GetDialog OnlineHelp RecursiveRemove",
    ),
    "TRootControlBar": (
        "TGMainFrame",
        "Create GetWidgets Hide SetButtonState SetButtonWidth SetFont SetTextColor Show",
    ),
    "TRootDialog": (
        "TGTransientFrame",
        "Add GetParameters Popup TabPressed",
    ),
    "TRootEmbeddedCanvas": (
        "TGCanvas",
        "AdoptCanvas GetAutoFit GetCanvas GetCanvasWindowId SetAutoFit",
    ),
    "TRootGuiFactory": (
        "",
        "CreateApplicationImp CreateBrowserImp CreateCanvasImp CreateContextMenuImp "
        "CreateControlBarImp",
    ),
    "TRootHelpDialog": (
        "TGTransientFrame",
        "AddText Popup SetText",
    ),
    "TTableRange": (
        "",
        "Print",
    ),
    "TViewTimer": (
        "",
        "Notify",
    ),
    "TVirtualDragManager": (
        "",
        "Cancel Drop EndDrag GetEDragType GetEndDragX GetEndDragY GetFrameUnder GetPasteFrame "
        "GetSource GetStrartDragX GetStrartDragY GetTarget HandleEvent HandleTimerEvent "
        "IgnoreEvent Instance IsDragging IsDropping IsMoveWaiting IsPasting SetEditable "
        "SetPasteFrame SetSource SetTarget StartDrag",
    ),
    "ToolBarData_t": (
        "",
        "",
    ),
    "TGClient": (
        "",
        "AddIdleHandler AddUnknownWindowHandler CancelRedraw ForceRedraw FreeColor FreeFont "
        "FreeGC FreePicture GetColorByName GetDefaultColormap GetDefaultRoot GetDisplayHeight "
        "GetDisplayWidth GetFont GetFontByName GetFontPool GetGC GetGCPool GetHilite "
        "GetListOfPopups GetListOfWindows GetMimeTypeList GetPicture GetPictureOrEmpty "
        "GetPicturePool GetResourcePool GetRoot GetShadow GetStyle GetWaitForEvent "
        "GetWaitForWindow GetWindowById GetWindowByName HandleEvent HandleInput HandleMaskEvent "
        "Instance IsEditDisabled IsEditable NeedRedraw ProcessEventsFor ProcessLine "
        "ProcessedEvent RegisterPopup RegisterWindow RegisteredWindow RemoveIdleHandler "
        "RemoveUnknownWindowHandler ResetWaitFor SetEditDisabled SetRoot SetStyle "
        "SetWaitForWindow UnregisterPopup UnregisterWindow WaitFor WaitForUnmap",
    ),
    "TRecorder": (
        "",
        "Browse GetState ListCmd ListGui Pause PrevCanvases Replay ReplayStop Resume Start Stop",
    ),
}
