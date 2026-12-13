"""What is in ROOT's tree viewer: the expressions a macro gives it, and the tree's own leaves.

The first five are X, Y, Z, the cut and the list to scan; then come those the user writes, ten
of them to begin with, and after them every branch and leaf of the tree. Each has an *alias*, the
short name it is shown by, and other expressions may say that instead: ``~Pt*2`` is twice what
the one called ``~Pt`` is. Which of them may be written so, and what becomes of a name that is
part of another, is as ``TTVLVEntry::ConvertAliases`` has it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from typing import Any, NamedTuple

from ...errors import UnsupportedFeatureError
from ..core.collections import TList
from ..core.guiwindows import TGString, TGToolTip  # type: ignore[attr-defined]

__all__ = ["CUT", "EMPTY", "SCAN", "Items", "Leaf", "TTVLVEntry", "leaves_of"]

#: What an expression that says nothing is called.
EMPTY = "-empty-"

#: Which of the items the cut is, and which the list to scan.
CUT, SCAN = 3, 4

#: ``EListItemType``: what an item is, a bit each.
PACK, TREE, BRANCH, LEAF, DRAG, EXPRESSION, CUTS = 1, 2, 4, 8, 32, 64, 128

#: The kinds of the five items there are before the user's own.
FIXED = (EXPRESSION | TREE,) * 3 + (EXPRESSION | CUTS, EXPRESSION | PACK)

#: Parts of the names of the branches a ``TObject`` has for itself, which are not shown.
HIDDEN = ("fBits", "fUniqueID")


class Leaf(NamedTuple):
    """A branch or a leaf as the viewer lists it."""

    name: str
    #: May it be drawn and dragged? A branch of several leaves, or of other branches, may not.
    drawn: bool


def _unbracketed(name: str) -> str:
    """``x[n][3]`` as it is listed, ``x[][]``."""
    made, inside = "", False
    for letter in name:
        inside = inside and letter != "]"
        made += "" if inside else letter
        inside = inside or letter == "["
    return made


def _joined(owner: str, name: str) -> str:
    return f"{owner}{'' if owner.endswith('.') else '.'}{name}"


def _branch(branch: Any, owner: str = "") -> Iterator[Leaf]:
    """A branch, and what is in it: its leaves where it has several, and its branches."""
    name = _joined(owner, branch.GetName()) if owner else str(branch.GetName())
    if any(part in name for part in HIDDEN):
        return
    under = list(branch.GetListOfBranches())
    yield from [Leaf(_unbracketed(name), False)] if under else _leafy(branch, name)
    for one in under:
        yield from _branch(one)


def _leafy(branch: Any, name: str) -> list[Leaf]:
    """A branch of no others: itself where it has one leaf, and each of them where it has more."""
    leaves = [_unbracketed(str(leaf.GetName())) for leaf in branch.GetListOfLeaves()]
    if len(leaves) < 2:
        return [Leaf(_unbracketed(name), True) for _ in leaves]
    return [Leaf(_unbracketed(name), False), *(Leaf(_joined(name, one), True) for one in leaves)]


def leaves_of(tree: Any) -> list[Leaf]:
    """Every branch and leaf of ``tree`` in the order the viewer lists them, its friends' last."""
    found = [leaf for branch in tree.GetListOfBranches() for leaf in _branch(branch)]
    for friend in tree.GetListOfFriends() or ():
        for branch in friend.GetTree().GetListOfBranches():
            found += _branch(branch, str(friend.GetName()))
    return found


def _converted(text: str, others: list[tuple[str, str]]) -> str:
    """``text`` with every alias in it written out, however deep they are in each other."""
    for _ in range(len(others) + 2):
        before = text
        for alias, meant in others:
            text = text.replace(alias, meant) if alias else text
        if text == before:
            return text
    raise ValueError(
        f"the tree viewer's expressions stand for each other without end, so {text[:40]!r}... "
        "cannot be written out: give one of them an alias that is in none of the others"
    )


class TTVLVEntry:
    """``TTVLVEntry``: one expression, its alias, and whether it is a cut."""

    def __init__(self, held: Items, kind: int, name: str = "") -> None:
        self._held, self.kind = held, kind
        self._shown, self._alias, self._true, self._converted = name, "", name, ""
        self._cut, self._tip, self._picture = False, None, None

    ClassName = "TTVLVEntry"

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        raise UnsupportedFeatureError(
            f"TTVLVEntry::{name} is not supported: an expression of the tree viewer is kept here "
            "by its text and its alias, and is not a frame of a window; set them with "
            "SetExpression, and draw them with TTreeViewer::ExecuteDraw."
        )

    def GetContainer(self) -> Items:
        return self._held

    def GetTrueName(self) -> str:
        """``GetTrueName``: the expression as it was written, aliases and all."""
        return self._true

    def SetTrueName(self, name: Any) -> None:
        self._true = str(name)

    def GetAlias(self) -> str:
        return self._alias

    def SetAlias(self, alias: Any) -> None:
        self._alias = str(alias)

    def HasAlias(self) -> bool:
        return bool(self._alias)

    def PrependTilde(self) -> None:
        """``PrependTilde``: the alias marked as one, which no name of a leaf's can be."""
        self._alias = "~" + self._alias
        self.SetItemName(self._alias)

    def GetItemName(self) -> Any:
        return TGString(self._shown)

    def SetItemName(self, name: Any) -> None:
        self._shown = str(name)

    def IsCut(self) -> bool:
        return self._cut

    def SetCutType(self, cut: bool = False) -> None:
        self._cut = bool(cut)

    def SetExpression(self, name: Any, alias: Any, cut: bool = False) -> None:
        """``SetExpression(name, alias, cut)``: what it is and what it is called. Only one of
        the user's own is ever a cut: the one that cuts is the fourth, whatever it is told."""
        self.SetItemName(alias)
        self.SetAlias(alias)
        self.SetTrueName(name)
        if self.kind & DRAG:
            self.SetCutType(cut)

    def ConvertAliases(self) -> str:
        """``ConvertAliases``: the expression with the aliases of the user's written out."""
        others = [(one._alias, one._true) for one in self._held.written() if one is not self]
        self._converted = _converted(self._true, others)
        return self._converted

    def GetConvName(self) -> str:
        """``GetConvName``: what ``ConvertAliases`` last made of it."""
        return self._converted

    def CopyItem(self, to: TTVLVEntry | None) -> None:
        """``CopyItem(to)``: the same expression there, its alias marked as one."""
        if to is None:
            return
        to.SetExpression(self._true, self._alias, self._cut)
        if not to._alias.startswith("~") and "empty" not in to._alias:
            to.PrependTilde()

    def Empty(self) -> None:
        self.SetExpression("", EMPTY)

    def GetTip(self) -> Any:
        """``GetTip``: what is said of it where the mouse rests, or the null pointer."""
        return self._tip

    def SetToolTipText(self, text: Any, delay: int = 1000) -> None:
        self._tip = TGToolTip(None, None, str(text), int(delay)) if text else None

    def GetPicture(self) -> Any:
        return self._picture

    def SetSmallPic(self, picture: Any) -> None:
        self._picture = picture


class Items:
    """``TTVLVContainer``: every item, the fixed ones first and the tree's own last.

    The tree's are looked up when one is first asked for: to list the leaves of a chain is to
    open its first file.
    """

    ClassName = "TTVLVContainer"

    def __init__(self, viewer: Any, mapped: Callable[[], list[Leaf]]) -> None:
        self._viewer, self._mapped = viewer, mapped
        self._own = [TTVLVEntry(self, kind) for kind in FIXED]
        for one in self._own[:SCAN]:
            one.Empty()
        self._own[SCAN].SetItemName("Scan box")
        self._leaves: list[TTVLVEntry] | None = None
        self._picked: TTVLVEntry | None = None

    def GetViewer(self) -> Any:
        return self._viewer

    def add(self) -> None:
        """One more of the user's own, after those there are."""
        made = TTVLVEntry(self, EXPRESSION | DRAG)
        made.Empty()
        self._own.append(made)

    def remap(self) -> None:
        """The tree is another: its leaves are looked up again."""
        self._leaves = None

    def _all(self) -> list[TTVLVEntry]:
        if self._leaves is None:
            self._leaves = []
            for name, drawn in self._mapped():
                made = TTVLVEntry(self, DRAG | LEAF if drawn else BRANCH, name)
                made.SetAlias(name)
                self._leaves.append(made)
        return self._own + self._leaves

    def ExpressionItem(self, index: int) -> TTVLVEntry | None:
        """``ExpressionItem(i)``: the one of that number, the null pointer past the last."""
        at = int(index)
        if 0 <= at < len(self._own):
            return self._own[at]
        found = self._all()
        return found[at] if 0 <= at < len(found) else None

    def at(self, index: int) -> TTVLVEntry:
        """One of the five there always are."""
        return self._own[index]

    def drawn(self) -> list[TTVLVEntry]:
        """Those of Z, Y and X that say anything, in the order ``TTree::Draw`` takes them."""
        return [one for one in self._own[2::-1] if one.ConvertAliases()]

    def written(self) -> list[TTVLVEntry]:
        """The user's own, which are those whose aliases may stand in others."""
        return [one for one in self._own if one.kind & DRAG]

    def ExpressionList(self) -> TList:
        made = TList()
        for one in self.written():
            made.Add(one)
        return made

    def Ex(self) -> str:
        return self._own[0].ConvertAliases()

    def Ey(self) -> str:
        return self._own[1].ConvertAliases()

    def Ez(self) -> str:
        return self._own[2].ConvertAliases()

    def Cut(self) -> str:
        return self._own[CUT].ConvertAliases()

    def ScanList(self) -> str:
        """``ScanList``: the columns to scan, as they were written."""
        return self._own[SCAN].GetTrueName()

    def EmptyAll(self) -> None:
        """``EmptyAll``: every expression says nothing; the list to scan keeps its alias."""
        for one in self._own:
            if one.kind & PACK:
                one.SetTrueName("")
            else:
                one.Empty()

    def SelectItem(self, name: Any) -> None:
        """``SelectItem(name)``: the one shown by that name is the one chosen, as by a click."""
        shown = [one for one in self._all() if one._shown == str(name)]
        self._picked = shown[0] if shown else None

    def selected(self) -> TTVLVEntry | None:
        return self._picked

    def remove(self, item: TTVLVEntry) -> None:
        """One of them gone."""
        for among in (self._own, self._leaves or []):
            if item in among:
                among.remove(item)
        self._picked = None
