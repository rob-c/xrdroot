"""``REveElement``: a branch of the display's tree, which is all a scene is made of.

An element has a name, a colour, children, and whatever its kind draws: what the page that shows
it is told is :meth:`REveElement.WriteCoreJson`, and the buffers beside it are
:meth:`REveElement.BuildRenderData`'s. Its number is given when it joins a tree whose root has
one, its branches' after its own, so the numbers are those ROOT gives.
"""

from __future__ import annotations

import re
from typing import Any

from ...cppstd.containers import std
from ...eve.buffers import Buffers
from ..core import messages
from ..core.strings import TString
from ..graphics.colors import TColor
from .base import Rooted, accessors, cxx_name
from .trans import REveTrans

__all__ = ["REveElement", "REveRenderData", "live_manager"]

#: The display there is: what numbers the elements. ``REveManager.Create`` puts it here.
MANAGER: list[Any] = []


def live_manager() -> Any:
    """The one ``REveManager``, or ``None`` before there is one."""
    return MANAGER[0] if MANAGER else None


class REveRenderData(Buffers, Rooted):
    """``REveRenderData``: an element's vertices, normals and indices, as the page gets them."""

    def __init__(self, function: Any = "", *sizes: int) -> None:
        del sizes  # how much to keep room for, which a list has no need of
        super().__init__(str(function))

    GL_POINTS, GL_LINES, GL_LINE_LOOP, GL_LINE_STRIP, GL_TRIANGLES = range(5)

    def PushV(self, *given: Any) -> None:
        self.add_vertices(given[0] if hasattr(given[0], "__len__") else given)

    def PushN(self, *given: Any) -> None:
        self.add_normals(given[0] if hasattr(given[0], "__len__") else given)

    def PushI(self, *given: Any) -> None:
        self.add_indices(given[0] if hasattr(given[0], "__len__") else given)

    def SetMatrix(self, values: Any) -> None:
        self.place(values)

    def GetRnrFunc(self) -> str:
        return self.function

    def SizeV(self) -> int:
        return len(self.vertices)

    def SizeN(self) -> int:
        return len(self.normals)

    def SizeI(self) -> int:
        return len(self.indices)

    def SizeT(self) -> int:
        return len(self.matrix)

    def GetBinarySize(self) -> int:
        return self.nbytes


@accessors(SelectionMaster=lambda x: x, ChildClass=lambda x: x, Compound=lambda x: x,
           UserData=lambda x: x, VizTag=TString, DestroyOnZeroRefCnt=bool)  # fmt: skip
class REveElement(Rooted):
    """``REveElement``: a name, a colour, a place, and children."""

    Set_t, List_t = std.set["REveElement*"], std.list["REveElement*"]
    #: The member an element's main colour is, for the kinds that have one.
    _COLOR_MEMBER = ""

    kCSCBImplySelectAllChildren, kCSCBTakeMotherAsMaster = 1, 2
    kCSCBApplyMainColorToAllChildren, kCSCBApplyMainColorToMatchingChildren = 4, 8
    kCSCBApplyMainTransparencyToAllChildren = 16
    kCSCBApplyMainTransparencyToMatchingChildren = 32
    kCBColorSelection, kCBTransBBox, kCBObjProps, kCBVisibility, kCBElementAdded = 1, 2, 4, 8, 16

    def __init__(self, name: Any = "", title: Any = "") -> None:
        self.fElementId = 0
        self.fName, self.fTitle = str(name), str(title)
        self.fMother: Any = None
        self.fScene: Any = None
        self.fCompound: Any = None
        self.fSelectionMaster: Any = None
        self.fChildren: list[Any] = []
        self.fAunts: list[Any] = []
        self.fChildClass: Any = None
        self.fVizModel: Any = None
        self.fVizTag = TString("")
        self.fUserData: Any = None
        self.fDestroyOnZeroRefCnt = True
        self.fDenyDestroy = self.fImpliedSelected = 0
        self.fRnrSelf = self.fRnrChildren = True
        self.fCanEditMainColor = self.fCanEditMainTransparency = False
        self.fCanEditMainTrans = False
        self.fMainTransparency = 0
        self.fMainTrans: REveTrans | None = None
        self.fRenderData: REveRenderData | None = None
        self.fPickable = False
        self.fCSCBits = 0

    # -- what it is called

    def GetName(self) -> str:
        return self.fName

    GetCName = GetName

    def GetTitle(self) -> str:
        return self.fTitle

    GetCTitle = GetTitle

    def SetName(self, name: Any) -> None:
        self.fName = str(name)
        self.NameTitleChanged()

    def SetTitle(self, title: Any) -> None:
        self.fTitle = str(title)
        self.NameTitleChanged()

    def SetNameTitle(self, name: Any, title: Any) -> None:
        self.fName, self.fTitle = str(name), str(title)
        self.NameTitleChanged()

    def NameTitleChanged(self) -> None:
        """Told when either changes, for an element that shows them elsewhere."""

    def GetHighlightTooltip(self, parts: Any) -> str:
        """``GetHighlightTooltip``: what is said of the element where the pointer is on it, or on
        the first of its ``parts``."""
        said = self.fTitle or self.fName
        return f"{said} idx={min(int(part) for part in parts)}" if len(parts) else said

    def GetElementId(self) -> int:
        return self.fElementId

    # -- its place in the tree

    def GetScene(self) -> Any:
        return self.fScene

    def HasScene(self) -> bool:
        return self.fScene is not None

    def GetMother(self) -> Any:
        return self.fMother

    def HasMother(self) -> bool:
        return self.fMother is not None

    def RefChildren(self) -> Any:
        return self.List_t(self.fChildren)

    def NumChildren(self) -> int:
        return len(self.fChildren)

    def HasChildren(self) -> bool:
        return bool(self.fChildren)

    def HasChild(self, element: Any) -> bool:
        return any(element is c for c in self.fChildren)

    def FirstChild(self) -> Any:
        return self.fChildren[0] if self.fChildren else None

    def LastChild(self) -> Any:
        return self.fChildren[-1] if self.fChildren else None

    def _matching(self, name: Any, cls: Any) -> list[Any]:
        """The children of a name - a wildcard's, or a regular expression's - and a class."""
        if hasattr(name, "MatchB"):
            found = [c for c in self.fChildren if name.MatchB(c.GetName())]
        else:
            pattern = re.escape(str(name)).replace(r"\*", ".*").replace(r"\?", ".")
            found = [c for c in self.fChildren if re.fullmatch(pattern, c.GetName())]
        return [c for c in found if cls is None or cls.GetName() == cxx_name(type(c))]

    def FindChild(self, name: Any, cls: Any = None) -> Any:
        return next(iter(self._matching(name, cls)), None)

    def FindChildren(self, matches: Any, name: Any, cls: Any = None) -> int:
        found = self._matching(name, cls)
        for child in found:
            matches.push_back(child)
        return len(found)

    def AcceptElement(self, element: Any) -> bool:
        """``AcceptElement``: may ``element`` be a child: is it of the class they are all of?"""
        if self.fChildClass is None:
            return True
        kinds = [one for one in type(element).__mro__ if issubclass(one, REveElement)]
        return self.fChildClass.GetName() in map(cxx_name, kinds)

    def AddElement(self, element: Any) -> None:
        """``AddElement``: make ``element`` a child, numbered and put in this one's scene."""
        if element.fMother is not None:
            what = "an id" if element.fElementId else "a Mother"
            raise ValueError(f"REveElement::AddElement element already has {what}.")
        if not self.AcceptElement(element):
            raise ValueError(f"REveElement::AddElement parent '{self.fName}' rejects "
                             f"'{element.fName}'.")  # fmt: skip
        if element.fElementId == 0 and self.fElementId != 0:
            element._number()
        if self.fScene is not None and element.fScene is None:
            element._joins(self.fScene)
        element.fMother = self
        self.fChildren.append(element)
        element.StampElementAdded()

    def _number(self) -> None:
        """Take the next number, and the numbers after it for the branches."""
        live_manager().AssignElementId(self)
        for child in self.fChildren:
            child._number()

    def _joins(self, scene: Any) -> None:
        """Belong to ``scene``, branches and all."""
        self.fScene = scene
        for child in self.fChildren:
            if child.fScene is None:
                child._joins(scene)

    def RemoveElement(self, element: Any) -> None:
        """``RemoveElement``: ``element`` is no longer a child, nor is anything, if nobody else
        holds it."""
        self._let_go(element)
        element.CheckReferenceCount()

    def _let_go(self, element: Any) -> None:
        """Have ``element`` a child no longer, and leave it as it is."""
        self.RemoveElementLocal(element)
        self.fChildren = [c for c in self.fChildren if c is not element]
        element.fMother = None
        element._leaves()

    def _leaves(self) -> None:
        """Belong to no scene any more, which its page is told."""
        if self.fScene is not None and self.fScene is not self:
            self.fScene.SceneElementRemoved(self.fElementId)
            self.fScene = None
            for child in self.fChildren:
                child._leaves()

    def RemoveElementLocal(self, element: Any) -> None:
        """What a kind of element does besides when a child goes."""

    def RemoveElementsLocal(self) -> None:
        """What a kind of element does besides when all its children go."""

    def RemoveElements(self) -> None:
        self.RemoveElementsLocal()
        children, self.fChildren = self.fChildren, []
        for child in children:
            child.fMother = None
            child._leaves()
            child.CheckReferenceCount()

    def DestroyElements(self) -> None:
        """``DestroyElements``: every child destroyed, but one that may not be, which goes."""
        for child in list(self.fChildren):
            if child.fDenyDestroy > 0:
                self._let_go(child)
            else:
                child.Destroy()

    AnnihilateElements = DestroyElements

    def Destroy(self) -> None:
        """``Destroy``: gone, its branches with it, from its mother, its aunts and the display."""
        if self.fDenyDestroy > 0:
            who = f"'{self.fName}' ({cxx_name(type(self))}*) {id(self):#x}"
            raise ValueError(f"REveElement::Destroy element {who} is protected against "
                             "destruction.")  # fmt: skip
        self.DestroyElements()
        self._unstood()
        for aunt in list(self.fAunts):
            aunt.RemoveNiece(self)
        if self.fMother is not None:
            self.fMother._let_go(self)
        if live_manager() is not None:
            live_manager().PreDeleteElement(self)

    Annihilate = Destroy

    def _unstood(self) -> None:
        """What stands for the element elsewhere goes with it: nothing, where nothing does."""

    def DestroyOrWarn(self) -> None:
        try:
            self.Destroy()
        except ValueError as refused:
            messages.Warning("REveElement::DestroyOrWarn", "Error while destroy element "
                             f"{id(self):#x} : {refused}")  # fmt: skip

    def IncDenyDestroy(self) -> None:
        self.fDenyDestroy += 1

    def DecDenyDestroy(self) -> None:
        self.fDenyDestroy -= 1
        if self.fDenyDestroy <= 0:
            self.CheckReferenceCount()

    def GetDenyDestroy(self) -> int:
        return self.fDenyDestroy

    def CheckReferenceCount(self, where: Any = "") -> None:
        """``CheckReferenceCount``: an element nobody holds any more is destroyed."""
        del where
        held = self.fMother is not None or self.fAunts or self.fDenyDestroy > 0
        if not held and self.fDestroyOnZeroRefCnt:
            self.Destroy()

    def AddAunt(self, aunt: Any) -> None:
        self.fAunts.append(aunt)

    def RemoveAunt(self, aunt: Any) -> None:
        self.fAunts = [a for a in self.fAunts if a is not aunt]

    def RefAunts(self) -> Any:
        return std.list["REveAunt*"](self.fAunts)

    def NumAunts(self) -> int:
        return len(self.fAunts)

    def HasAunts(self) -> bool:
        return bool(self.fAunts)

    # -- whether it is drawn

    def GetRnrSelf(self) -> bool:
        return self.fRnrSelf

    def GetRnrChildren(self) -> bool:
        return self.fRnrChildren

    def GetRnrState(self) -> bool:
        return self.GetRnrSelf() and self.GetRnrChildren()

    def GetRnrAnything(self) -> bool:
        return self.GetRnrSelf() or (self.GetRnrChildren() and self.HasChildren())

    def SingleRnrState(self) -> bool:
        """``SingleRnrState``: are the element and its children shown and hidden together?"""
        return False

    def SetRnrSelfChildren(self, itself: Any, children: Any) -> bool:
        """``SetRnrSelfChildren``: show or hide both; whether that changed anything."""
        wanted = (bool(itself), bool(itself if self.SingleRnrState() else children))
        if wanted == (self.fRnrSelf, self.fRnrChildren):
            return False
        self.fRnrSelf, self.fRnrChildren = wanted
        self.StampVisibility()
        self.PropagateRnrStateToProjecteds()
        return True

    def SetRnrSelf(self, on: Any) -> bool:
        return self.SetRnrSelfChildren(on, self.fRnrChildren)

    def SetRnrChildren(self, on: Any) -> bool:
        if self.SingleRnrState():
            return self.SetRnrSelfChildren(on, on)
        return self.SetRnrSelfChildren(self.fRnrSelf, on)

    def SetRnrState(self, on: Any) -> bool:
        return self.SetRnrSelfChildren(on, on)

    def EnableListElements(self, itself: Any = True, children: Any = True) -> None:
        for child in self.fChildren:
            child.SetRnrSelfChildren(itself, children)

    def DisableListElements(self, itself: Any = False, children: Any = False) -> None:
        self.EnableListElements(itself, children)

    def PropagateRnrStateToProjecteds(self) -> None:
        for projected in self._projecteds():
            projected.SetRnrSelfChildren(self.fRnrSelf, self.fRnrChildren)

    def _projecteds(self) -> list[Any]:
        """The projections of this element there are: none, for a kind that has none."""
        return []

    # -- colour

    def SetupDefaultColorAndTransparency(self, color: int, edit: bool, transparent: bool) -> None:
        """Give the element a colour of its own, kept with the element."""
        self.__dict__["_COLOR_MEMBER"] = "fDefaultColor"
        self.fDefaultColor = int(color)
        self.fCanEditMainColor, self.fCanEditMainTransparency = bool(edit), bool(transparent)

    def HasMainColor(self) -> bool:
        return bool(self._COLOR_MEMBER)

    def GetMainColor(self) -> int:
        return int(getattr(self, self._COLOR_MEMBER)) if self._COLOR_MEMBER else 0

    def SetMainColor(self, color: Any) -> None:
        before = self.GetMainColor()
        if self._COLOR_MEMBER:
            setattr(self, self._COLOR_MEMBER, int(color))
        self.StampColorSelection()
        self.PropagateMainColorToProjecteds(int(color), before)

    def PropagateMainColorToProjecteds(self, color: int, before: int) -> None:
        """The projections that still have the element's colour take its new one."""
        for projected in self._projecteds():
            if projected.GetMainColor() == before:
                projected.SetMainColor(color)

    def SetMainColorRGB(self, red: Any, green: Any, blue: Any) -> None:
        self.SetMainColor(TColor.GetColor(red, green, blue))

    def GetMainTransparency(self) -> int:
        return self.fMainTransparency

    def SetMainTransparency(self, percent: Any) -> None:
        """``SetMainTransparency``: how much is seen through it, from 0 to 100."""
        before, self.fMainTransparency = self.fMainTransparency, min(int(percent), 100)
        self.StampColorSelection()
        for projected in self._projecteds():
            if projected.GetMainTransparency() == before:
                projected.SetMainTransparency(percent)

    def SetMainAlpha(self, alpha: float) -> None:
        self.SetMainTransparency(int(100.0 * (1.0 - min(max(float(alpha), 0.0), 1.0))))

    def CanEditMainColor(self) -> bool:
        return self.fCanEditMainColor

    def SetEditMainColor(self, on: Any) -> None:
        self.fCanEditMainColor = bool(on)

    def CanEditMainTransparency(self) -> bool:
        return self.fCanEditMainTransparency

    def SetEditMainTransparency(self, on: Any) -> None:
        self.fCanEditMainTransparency = bool(on)

    def CanEditMainTrans(self) -> bool:
        return self.fCanEditMainTrans

    # -- place

    def HasMainTrans(self) -> bool:
        return self.fMainTrans is not None

    def InitMainTrans(self, edit: Any = True) -> None:
        self.fMainTrans = REveTrans()
        self.fCanEditMainTrans = bool(edit)

    def PtrMainTrans(self, create: Any = True) -> REveTrans | None:
        if self.fMainTrans is None and create:
            self.InitMainTrans()
        return self.fMainTrans

    def RefMainTrans(self) -> REveTrans:
        if self.fMainTrans is None:
            self.InitMainTrans()
        assert self.fMainTrans is not None
        return self.fMainTrans

    def DestroyMainTrans(self) -> None:
        self.fMainTrans, self.fCanEditMainTrans = None, False

    def SetTransMatrix(self, source: Any) -> None:
        self.RefMainTrans().SetFrom(source)

    # -- how it looks, copied from a model

    def GetVizModel(self) -> Any:
        return self.fVizModel

    def SetVizModel(self, model: Any) -> None:
        self.fVizModel = model

    def SetVizModelByTag(self) -> bool:
        """``SetVizModelByTag``: the model the display keeps under this element's tag, if any."""
        self.SetVizModel(live_manager().FindVizDBEntry(self.fVizTag))
        return self.fVizModel is not None

    def ApplyVizTag(self, tag: Any, fallback: Any = "") -> bool:
        """``ApplyVizTag``: look as the model of ``tag``, or of ``fallback``, does."""
        for one in (tag, fallback):
            model = live_manager().FindVizDBEntry(one)
            if model is not None:
                self.SetVizTag(one)
                self.SetVizModel(model)
                self.CopyVizParamsFromDB()
                return True
        messages.Warning("REveElement::ApplyVizTag", f"entry for tag '{tag}' not found in VizDB.")
        return False

    def CopyVizParamsFromDB(self) -> None:
        if self.fVizModel is not None:
            self.CopyVizParams(self.fVizModel)

    def CopyVizParams(self, other: Any) -> None:
        """``CopyVizParams``: look as ``other`` does; what may be edited comes along."""
        self.fCanEditMainColor = other.fCanEditMainColor
        self.fCanEditMainTransparency = other.fCanEditMainTransparency
        self.fMainTransparency = other.fMainTransparency
        if self._COLOR_MEMBER and other._COLOR_MEMBER:
            setattr(self, self._COLOR_MEMBER, other.GetMainColor())
        for name in self._looks():
            if name in other.__dict__:
                self.__dict__[name] = other.__dict__[name]
        self.StampColorSelection()
        self.StampObjProps()

    def _looks(self) -> tuple[str, ...]:
        """The members besides that a kind of element looks by."""
        return ()

    # -- selection

    def IsPickable(self) -> bool:
        return self.fPickable

    def SetPickable(self, on: Any) -> None:
        self.fPickable = bool(on)

    def SetPickableRecursively(self, on: Any) -> None:
        self.SetPickable(on)
        for child in self.fChildren:
            child.SetPickableRecursively(on)

    def GetSelectionMaster(self) -> Any:
        """``GetSelectionMaster``: what is selected when this is picked: the element named for
        it, the compound it is part of, what it is the projection of, or itself."""
        if self.fSelectionMaster is not None:
            return self.fSelectionMaster
        if self.TestCSCBits(self.kCSCBTakeMotherAsMaster) and self.fMother is not None:
            return self.fMother.GetSelectionMaster()
        if self.fCompound is not None:
            return self.fCompound.GetSelectionMaster()
        return self._master()

    def _master(self) -> Any:
        return self

    def FillImpliedSelectedSet(self, implied: Any, parts: Any) -> None:
        """``FillImpliedSelectedSet``: what is selected along with this: its projections, and
        its children where it says so."""
        for projected in self._projecteds():
            implied.insert(projected)
            projected.FillImpliedSelectedSet(implied, parts)
        if self.TestCSCBits(self.kCSCBImplySelectAllChildren):
            for child in self.fChildren:
                implied.insert(child)
                child.FillImpliedSelectedSet(implied, parts)

    def IncImpliedSelected(self) -> None:
        self.fImpliedSelected += 1

    def DecImpliedSelected(self) -> None:
        self.fImpliedSelected -= 1

    def GetImpliedSelected(self) -> int:
        return self.fImpliedSelected

    def RequiresExtraSelectionData(self) -> bool:
        return False

    def SetCSCBits(self, bits: int) -> None:
        self.fCSCBits |= bits

    def ResetCSCBits(self, bits: int) -> None:
        self.fCSCBits &= ~bits

    def TestCSCBits(self, bits: int) -> bool:
        return bool(self.fCSCBits & bits)

    def CSCImplySelectAllChildren(self) -> None:
        self.SetCSCBits(self.kCSCBImplySelectAllChildren)

    def CSCTakeMotherAsMaster(self) -> None:
        self.SetCSCBits(self.kCSCBTakeMotherAsMaster)

    def CSCApplyMainColorToAllChildren(self) -> None:
        self.SetCSCBits(self.kCSCBApplyMainColorToAllChildren)

    def CSCApplyMainColorToMatchingChildren(self) -> None:
        self.SetCSCBits(self.kCSCBApplyMainColorToMatchingChildren)

    def CSCApplyMainTransparencyToAllChildren(self) -> None:
        self.SetCSCBits(self.kCSCBApplyMainTransparencyToAllChildren)

    def CSCApplyMainTransparencyToMatchingChildren(self) -> None:
        self.SetCSCBits(self.kCSCBApplyMainTransparencyToMatchingChildren)

    # -- what the page is told of

    def AddStamp(self, bits: int) -> None:
        """``AddStamp``: note a change for the pages that show the scene; with none, as in
        batch mode, ROOT notes nothing either."""

    def ClearStamps(self) -> None:
        """``ClearStamps``: let go of the changes noted."""

    def GetChangeBits(self) -> int:
        """``GetChangeBits``: the changes noted, of which there are none."""
        return 0

    def StampColorSelection(self) -> None:
        self.AddStamp(self.kCBColorSelection)

    def StampTransBBox(self) -> None:
        self.AddStamp(self.kCBTransBBox)

    def StampObjProps(self) -> None:
        self.AddStamp(self.kCBObjProps)

    Stamp = StampObjProps

    def StampVisibility(self) -> None:
        self.AddStamp(self.kCBVisibility)

    def StampElementAdded(self) -> None:
        self.AddStamp(self.kCBElementAdded)

    def GetRenderData(self) -> REveRenderData | None:
        return self.fRenderData

    def BuildRenderData(self) -> None:
        """``BuildRenderData``: the buffers the element is drawn from, where it draws."""

    def _drawn_by(self, function: str) -> REveRenderData:
        """New buffers, to be drawn by the page's ``function``."""
        self.fRenderData = REveRenderData(function)
        return self.fRenderData

    def WriteCoreJson(self, core: Any, offset: int = 0) -> int:
        """``WriteCoreJson``: fill ``core`` with what the page is told of the element; how many
        bytes its buffers take."""
        core.update(
            _typename=cxx_name(type(self)), fName=self.fName, fTitle=self.fTitle,
            fElementId=self.fElementId,
            fMotherId=self.fMother.fElementId if self.fMother is not None else 0,
            fSceneId=self.fScene.fElementId if self.fScene is not None else 0,
            fMasterId=self.GetSelectionMaster().fElementId,
            fRnrSelf=self.GetRnrSelf(), fRnrChildren=self.GetRnrChildren(),
            fMainColor=self.GetMainColor(), fMainTransparency=self.GetMainTransparency(),
            fPickable=self.fPickable,
        )  # fmt: skip
        if self.fRenderData is None:
            return 0
        core["render_data"] = self.fRenderData.described(offset)
        return self.fRenderData.nbytes
