"""ROOT's GUI and Eve classes: recorded, because every one of them needs a display.

A ``TGButton`` paints into a window and an ``TEveArrow`` into a 3D viewer. Neither exists here,
so the classes record what a macro asks of them - the text set, the frames added, the state
toggled - and answer for it afterwards. Nothing is refused: a macro that builds an interface and
queries it works; one that expects pixels finds none, which is the honest outcome.

Every name below is one ROOT declares. The surface they share is ``TGObject``'s and
``TGCompositeFrame``'s, which is what a macro calls without looking at the concrete class.
"""

from __future__ import annotations

from typing import Any

from ...errors import UnsupportedFeatureError
from .strings import TString

#: The ROOT names this module records, in the order the coverage report lists them.
NAMES = (
"TEve3DProjection", "TEveArrow", "TEveArrowEditor", "TEveArrowGL", "TEveBox", "TEveBoxGL",
"TEveBoxProjected", "TEveBoxProjectedGL", "TEveBoxSet", "TEveBoxSetGL", "TEveBrowser",
"TEveCalo2D", "TEveCalo2DGL", "TEveCalo3D", "TEveCalo3DEditor", "TEveCalo3DGL", "TEveCaloData",
"TEveCaloDataHist", "TEveCaloDataVec", "TEveCaloLego", "TEveCaloLegoEditor", "TEveCaloLegoGL",
"TEveCaloLegoOverlay", "TEveCaloViz", "TEveCaloVizEditor", "TEveChunkManager",
"TEveCompositeFrame", "TEveCompositeFrameInMainFrame", "TEveCompositeFrameInPack",
"TEveCompositeFrameInTab", "TEveCompound", "TEveCompoundProjected", "TEveContextMenu",
"TEveDigitSet", "TEveDigitSetEditor", "TEveDigitSetGL", "TEveElement", "TEveElementEditor",
"TEveElementList", "TEveElementListProjected", "TEveEventManager", "TEveException",
"TEveFrameBox", "TEveFrameBoxGL", "TEveGDoubleValuator", "TEveGListTreeEditorFrame",
"TEveGTriVecValuator", "TEveGValuator", "TEveGValuatorBase", "TEveGedEditor", "TEveGedNameFrame",
"TEveGedNameTextButton", "TEveGeoManagerHolder", "TEveGeoNode", "TEveGeoNodeEditor",
"TEveGeoPolyShape", "TEveGeoShape", "TEveGeoShapeExtract", "TEveGeoShapeProjected",
"TEveGeoTopNode", "TEveGeoTopNodeEditor", "TEveGridStepper", "TEveGridStepperEditor",
"TEveGridStepperSubEditor", "TEveJetCone", "TEveJetConeEditor", "TEveJetConeGL",
"TEveJetConeProjected", "TEveJetConeProjectedGL", "TEveLegoEventHandler", "TEveLine",
"TEveLineEditor", "TEveLineGL", "TEveLineProjected", "TEveListTreeItem", "TEveMacro",
"TEveMagField", "TEveMagFieldConst", "TEveMagFieldDuo", "TEveManager", "TEvePad", "TEvePadHolder",
"TEveParamList", "TEveParamListEditor", "TEvePlot3D", "TEvePlot3DGL", "TEvePointSelector",
"TEvePointSelectorConsumer", "TEvePointSet", "TEvePointSetArray", "TEvePointSetArrayEditor",
"TEvePointSetProjected", "TEvePolygonSetProjected", "TEvePolygonSetProjectedGL",
"TEveProjectable", "TEveProjected", "TEveProjection", "TEveProjectionAxes",
"TEveProjectionAxesEditor", "TEveProjectionAxesGL", "TEveProjectionManager",
"TEveProjectionManagerEditor", "TEveQuadSet", "TEveQuadSetGL", "TEveRGBAPalette",
"TEveRGBAPaletteEditor", "TEveRGBAPaletteOverlay", "TEveRGBAPaletteSubEditor",
"TEveRPhiProjection", "TEveRefBackPtr", "TEveRefCnt", "TEveRhoZProjection",
"TEveScalableStraightLineSet", "TEveScene", "TEveSceneInfo", "TEveSceneList",
"TEveSecondarySelectable", "TEveSelection", "TEveSelectorToEventList", "TEveShape",
"TEveShapeEditor", "TEveStraightLineSet", "TEveStraightLineSetEditor", "TEveStraightLineSetGL",
"TEveStraightLineSetProjected", "TEveText", "TEveTextEditor", "TEveTextGL", "TEveTrack",
"TEveTrackEditor", "TEveTrackGL", "TEveTrackList", "TEveTrackListEditor",
"TEveTrackListProjected", "TEveTrackProjected", "TEveTrackProjectedGL", "TEveTrackPropagator",
"TEveTrackPropagatorEditor", "TEveTrackPropagatorSubEditor", "TEveTrans", "TEveTransEditor",
"TEveTransSubEditor", "TEveTriangleSet", "TEveTriangleSetEditor", "TEveTriangleSetGL", "TEveUtil",
"TEveVSD", "TEveViewer", "TEveViewerList", "TEveViewerListEditor", "TEveWindow",
"TEveWindowEditor", "TEveWindowFrame", "TEveWindowManager", "TEveWindowPack", "TEveWindowSlot",
"TEveWindowTab", "TEveXZProjection", "TEveYZProjection", "TEveZXProjection", "TEveZYProjection",
)

#: How the names end of what a window system numbers - a colour's pixel, a graphics context -
#: which are all 0 where there is none, as in ROOT's batch mode.
OF_A_SCREEN = ("Pixel", "Background", "Foreground", "GC")

__all__ = [*NAMES, "gEve"]

#: The event display there is: none, as in ROOT until ``TEveManager::Create`` has made one, which
#: it does not in batch mode.
gEve = None


class _Widget:
    """What every recorded ROOT GUI or Eve object answers: text, state, size, children."""

    ClassName = "TGObject"

    def __init__(self, *given: Any, **named: Any) -> None:
        #: What the constructor was handed, kept so ``GetArgs`` can describe it.
        self._given = given
        self._named = named
        #: The text, name, state and value a macro sets and reads back.
        self._text = next((str(one) for one in given if isinstance(one, (str, TString))), "")
        self._name = ""
        #: The frame it is built in, which is the first thing most are given.
        self._within = next((one for one in given if isinstance(one, _Widget)), None)
        self._state = False
        self._value = 0
        self._width = 0
        self._height = 0
        #: The children ``AddFrame`` was given, in order, and any pad embedded here.
        self._children: list[Any] = []
        self._canvas: Any = None

    def __call__(self, *given: Any, **named: Any) -> Any:
        """ROOT's connect keeps a callable; here the object itself is the callable."""
        return self

    def MapWindow(self, *given: Any) -> None:
        """Show the window: nothing draws, so this is recorded as done."""
        return None
    UnmapWindow = Hide = Show = Draw = Layout = Resize = SetCleanup = SetLayoutManager = MapWindow

    def SetCanvas(self, canvas: Any) -> None:
        """Embed a pad or a canvas in this widget, as ``TGCanvas`` and ``TRootCanvas`` do."""
        self._canvas = canvas
        return None

    def GetCanvas(self) -> Any:
        """The pad or canvas embedded here, ``None`` until ``SetCanvas``."""
        return self._canvas

    def Render(self, path: str, backend: str | None = None) -> str:
        """Draw this widget and everything inside it into ``path``; returns the path written.

        The layout is what ``AddFrame`` recorded, so this is the picture of what a macro built,
        drawn by Qt when it is installed and by the HTML backend otherwise.
        """
        from ...gui import render as _render

        return str(_render(self, path, backend))

    def Destroy(self, *given: Any) -> None:
        """Forget the children, as destroying a composite frame destroys them."""
        self._children.clear()

    def AddFrame(self, frame: Any, *given: Any) -> Any:
        """Take a child frame, returning it as ROOT's ``AddFrame`` returns the frame."""
        self._children.append(frame)
        return frame

    def GetFrame(self, index: int = 0) -> Any:
        """One child frame."""
        return self._children[index]

    def GetNumberOfFrames(self) -> int:
        """How many children were added."""
        return len(self._children)

    def SetText(self, text: str) -> None:
        """Set the text ROOT would paint."""
        self._text = str(text)

    def GetText(self) -> str:
        """The text last set."""
        return self._text

    def SetName(self, name: str) -> None:
        """Set the object's name."""
        self._name = str(name)

    def GetName(self) -> str:
        """The name last set."""
        return self._name

    def SetEnabled(self, state: bool = True) -> None:
        """Enable or disable the widget."""
        self._state = bool(state)

    def IsEnabled(self) -> bool:
        """Whether it was enabled."""
        return self._state

    def SetState(self, state: Any, *given: Any) -> None:
        """Set a button's or a viewer's state - on, off or the object it selects."""
        self._value = state

    def GetState(self) -> Any:
        """The state last set."""
        return self._value

    def SetOn(self, *given: Any) -> None:
        """Turn a toggle on."""
        self._value = True

    def SetOff(self, *given: Any) -> None:
        """Turn a toggle off."""
        self._value = False

    def IsOn(self) -> bool:
        """Whether the toggle is on."""
        return bool(self._value)

    def SetValue(self, value: Any, *given: Any) -> None:
        """Set a slider's or a number entry's value."""
        self._value = value

    def GetValue(self) -> Any:
        """The value last set."""
        return self._value

    def SetPosition(self, *given: Any) -> None:
        """Position the window: recorded, never painted."""

    def SetSize(self, width: int, height: int, *given: Any) -> None:
        """Ask for a size; the size is what ``GetWidth`` and ``GetHeight`` answer with."""
        self._width, self._height = int(width), int(height)

    Move = SetToolTipText = Connect = Disconnect = AddInput = RemoveInput = SetPosition
    SetBackgroundColor = SetForegroundColor = SetTextFont = SetTextColor = SetPosition
    ChangeOptions = SetButton = Emit = Select = DeselectAll = SelectAll = SetPosition
    SetMin = SetMax = SetRange = AddText = SetTitle = SetIcon = SetPicture = SetPosition
    SetCursor = SetState2 = SetPosition

    def GetWidth(self) -> int:
        """The width asked for, 0 until ``SetSize`` is called with one."""
        return self._width

    def GetHeight(self) -> int:
        """The height asked for."""
        return self._height

    def GetId(self) -> int:
        """ROOT's window id; nothing is mapped, so the id is 0."""
        return 0

    def GetMainFrame(self) -> Any:
        """The frame a widget lives in: the widget itself, which is the only one there is."""
        return self

    def GetParent(self) -> Any:
        """The parent frame: the one it was built in, or itself when it was given none."""
        return self if self._within is None else self._within

    def _asked(self, name: str, *given: Any) -> Any:
        """What the member function ``name`` does here: a ``Set`` keeps what it is given for its
        ``Get``, and an action is written down - nothing is drawn by it, as in batch mode."""
        kept = self.__dict__.setdefault("_kept", {})
        verb = next((verb for verb in ("Set", "Get", "Is", "Has") if name.startswith(verb)), "")
        about = name[len(verb):]
        if verb == "Set":
            kept[about] = given[0] if len(given) == 1 else given
        elif not verb:
            self.__dict__.setdefault("calls", []).append(name)
        elif about in kept:
            return kept[about]
        elif about.endswith(OF_A_SCREEN):
            return 0
        else:
            raise UnsupportedFeatureError(
                f"{self.ClassName}::{name} has no answer here: xrdroot records what a macro asks "
                f"of ROOT's windows and draws none of them, so it tells only what was set, and "
                f"nothing has set this"
            )
        return None


class _Eve(_Widget):
    """A recorded Eve element: a position, a colour and a size, which is what 3D drawing needs."""

    ClassName = "TEveElement"

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        #: The position, the main colour and the extents a macro sets on an Eve element.
        self._v = (0.0, 0.0, 0.0)
        self._color = 0
        self._length = 0.0
        self._radius = 0.0

    def SetV(self, x: float, y: float, z: float) -> None:
        """Place the element at ``(x, y, z)``."""
        self._v = (float(x), float(y), float(z))
        return None

    def GetV(self) -> tuple[float, float, float]:
        """Where the element was placed."""
        return self._v

    def SetMainColor(self, color: int = 0, *given: Any) -> None:
        """Set the colour index the element is drawn with."""
        self._color = color
        return None

    def GetMainColor(self) -> int:
        """The colour index last set."""
        return int(self._color)

    def SetLength(self, length: float) -> None:
        """Set how long an arrow or a box is."""
        self._length = float(length)
        return None

    def GetLength(self) -> float:
        """The length last set."""
        return self._length

    def SetRadius(self, radius: float) -> None:
        """Set how wide an arrow or a point is."""
        self._radius = float(radius)
        return None

    def GetRadius(self) -> float:
        """The radius last set."""
        return self._radius


class _EveDigitSet(_Eve):
    """A recorded Eve digit set: the points a macro fills, which a 3D view draws as markers."""

    ClassName = "TEveDigitSet"

    def __init__(self, *given: Any, **named: Any) -> None:
        super().__init__(*given, **named)
        #: ``(x, y, z, value)`` per ``AddDigit``, in the order they were added.
        self._digits: list[tuple[float, float, float, float]] = []

    def AddDigit(self, x: float, y: float, z: float, value: float = 0.0, *given: Any) -> int:
        """Add one point and return its index, as ``TEveDigitSet::AddDigit`` does."""
        self._digits.append((float(x), float(y), float(z), float(value)))
        return len(self._digits) - 1

    def GetDigit(self, index: int) -> tuple[float, float, float, float]:
        """The point at ``index``, as ``(x, y, z, value)``."""
        return self._digits[index]

    def GetNdigits(self) -> int:
        """How many points were added."""
        return len(self._digits)

    def Reset(self, *given: Any) -> None:
        """Forget every point."""
        self._digits.clear()
        return None


class _EveManager(_Eve):
    """``TEveManager``: the event display, which is its window."""

    @staticmethod
    def Create(*given: Any) -> Any:
        """Refused, as ROOT refuses it: the display is made of the window it is shown in."""
        raise UnsupportedFeatureError(
            "TEveManager::Create opens Eve's event display, which is a window with an OpenGL "
            "scene in it: ROOT itself stops there in batch mode ('TEveManager::Create ROOT is "
            "running in batch mode'), and xrdroot opens no window; draw the geometry with "
            "TGeoVolume::Draw, and tracks and points with TPolyLine3D and TPolyMarker3D"
        )


class _EveGeoNode(_Eve):
    """``TEveGeoNode``: a volume of a geometry in the display."""

    _segments = 64

    @staticmethod
    def SetCSGExportNSeg(segments: int) -> None:
        """``SetCSGExportNSeg``: how many sides a round shape is made of, for all of them."""
        _EveGeoNode._segments = int(segments)

    @staticmethod
    def GetCSGExportNSeg() -> int:
        return _EveGeoNode._segments


class _EveVSD(_Eve):
    """``TEveVSD``: an event's tracks and vertices in a file of trees."""

    @staticmethod
    def DisableTObjectStreamersForVSDStruct() -> None:
        """``DisableTObjectStreamersForVSDStruct``: nothing here streams those records."""


#: The Eve classes that do more than be recorded.
EVE = {"TEveManager": _EveManager, "TEveGeoNode": _EveGeoNode, "TEveVSD": _EveVSD}


def _widget(name: str) -> type[_Widget]:
    """The recorded class for one ROOT GUI or Eve name; an Eve element keeps a position too."""
    base = _Widget
    if name.startswith("TEve"):
        base = EVE.get(name, _EveDigitSet if "DigitSet" in name or "PointSet" in name else _Eve)
    return type(name, (base,), {"ClassName": name})


for _name in NAMES:
    globals()[_name] = _widget(_name)
del _name
