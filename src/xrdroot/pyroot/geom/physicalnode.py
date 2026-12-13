"""``TGeoPhysicalNode``: one placed volume, named by its whole path, and moved on its own.

A volume is placed once and its mother perhaps a hundred times, so moving its node moves a
hundred volumes. ``Align`` moves one: every volume and node along the path is copied first,
unless it was already, and the copies stand in for what they are copies of, so that nothing
placed elsewhere changes.
"""

from __future__ import annotations

from typing import Any

from ...errors import UnsupportedFeatureError
from ...geom.navigate import Frame
from ..core.objects import TAttLine, TNamed
from .layout import matrix_of, numbered
from .matrices import TGeoHMatrix, gGeoIdentity
from .runtimeshapes import cloned

__all__ = ["TGeoPhysicalNode"]


def _manager() -> Any:
    from .manager import current_manager

    return current_manager()


class TGeoPhysicalNode(TNamed, TAttLine):
    """``TGeoPhysicalNode(path)``: the node at the end of ``path``, with the nodes above it and
    where each is in the world."""

    def __init__(self, path: str) -> None:
        super().__init__(str(path), "")
        self._nodes: list[Any] = []
        self._frames: list[Frame] = []
        self._numbers: list[int] = []
        self._original: Any = None
        self._aligned = False
        if path:
            self.SetPath(path)
        else:
            self.Error("ctor", "path not valid")

    def SetPath(self, path: str) -> bool:
        """``SetPath``: the geometry's navigator sent to ``path``, and the branch it is then in
        kept."""
        if not _manager().cd(path):
            self.Error("SetPath", "wrong path -> maybe RestoreMasterVolume")
            return False
        self.SetBranchAsState()
        return True

    def SetBranchAsState(self) -> None:
        """``SetBranchAsState``: this is where the geometry's navigator is now."""
        self._nodes, self._frames = _manager().GetCurrentNavigator()._branch()
        self._numbers = numbered(self._frames)
        if self._original is None:
            self._original = TGeoHMatrix(self._nodes[-1].GetMatrix())

    def Refresh(self) -> None:
        """``Refresh``: the path followed again, after something along it was replaced."""
        self.SetPath(self.GetName())

    def cd(self) -> None:
        """``cd``: the geometry's navigator sent here, if this is still its geometry."""
        if self._nodes and self._nodes[0] is _manager().GetTopNode():
            _manager().cd(self.GetName())

    # -- what it is ------------------------------------------------------------

    def GetLevel(self) -> int:
        return max(len(self._nodes) - 1, 0)

    def _at(self, level: int) -> int | None:
        """Which of the branch ``level`` is: the last when it is below nought."""
        found = self.GetLevel() if level < 0 else int(level)
        return found if found < len(self._nodes) else None

    def GetNode(self, level: int = -1) -> Any:
        at = self._at(level)
        return None if at is None else self._nodes[at]

    def GetMother(self, levup: int = 1) -> Any:
        at = self.GetLevel() - int(levup)
        return self.GetNode(at) if at >= 0 else None

    def GetVolume(self, level: int = -1) -> Any:
        node = self.GetNode(level)
        return None if node is None else node.GetVolume()

    def GetShape(self, level: int = -1) -> Any:
        volume = self.GetVolume(level)
        return None if volume is None else volume.GetShape()

    def GetMatrix(self, level: int = -1) -> Any:
        """``GetMatrix``: where the node at ``level`` is in the world."""
        at = self._at(level)
        return None if at is None else matrix_of(self._frames[at], self._numbers[at])

    def GetOriginalMatrix(self) -> Any:
        """``GetOriginalMatrix``: where its mother had it before it was moved."""
        return self._original

    def IsAligned(self) -> bool:
        return self._aligned

    def Print(self, option: str = "") -> None:
        """``Print``: each node along the path, its matrix in its mother and in the world."""
        print(f"TGeoPhysicalNode: {self.GetName()} level={self.GetLevel()} "
              f"aligned={int(self._aligned)}")  # fmt: skip
        for level, node in enumerate(self._nodes):
            print(f" level {level}: node {node.GetName()}")
            for what, matrix in (("local", node.GetMatrix()), ("global", self.GetMatrix(level))):
                print(f" {what} matrix:")
                print("   IDENTITY") if matrix.IsIdentity() else matrix.Print()
        if self._aligned:
            print(" original local matrix:")
            self._original.Print()

    # -- moving it -------------------------------------------------------------

    def Align(self, newmat: Any = None, newshape: Any = None, check: bool = False,
              ovlp: float = 0.001) -> bool:  # fmt: skip
        """``Align(matrix[, shape])``: this one volume put by ``matrix`` in its mother, and given
        ``shape``; true if it was."""
        if (newmat is None and newshape is None) or self._is_refused(newmat):
            return False
        self._can_move(bool(check))
        self.Refresh()  # another Align may have replaced nodes along the path
        if not self._aligned and not self._stand_alone():
            return False
        self._move(newmat, newshape)
        self._slice_again()
        _manager()._moved()
        self._aligned = True
        return True

    def _can_move(self, check: bool) -> None:
        """Refused unless there is something to move it in, and nothing to check after."""
        if check:
            raise UnsupportedFeatureError(
                "TGeoPhysicalNode::Align was asked to check for overlaps, which needs ROOT's "
                "TGeoChecker, and xrdroot.pyroot does not have it; align without the check, and "
                "look for overlaps by drawing the volumes."
            )
        if not self.GetLevel():
            raise UnsupportedFeatureError(
                f"TGeoPhysicalNode::Align cannot move {self.GetName() or 'a node with no path'}, "
                f"which has no mother to be moved in; align one of the nodes below the top "
                f"instead."
            )

    def _is_refused(self, matrix: Any) -> bool:
        if _manager().IsLocked():
            self.Error("Align", "Not performed. Geometry in LOCKED mode !")
            return True
        if matrix is gGeoIdentity:
            self.Error("Align", "Cannot align using gGeoIdentity. Use some default matrix "
                                "constructor to represent identities.")  # fmt: skip
            return True
        return False

    def _stand_alone(self) -> bool:
        """Every node and volume along the path made this one's own, if all are where they
        were."""
        steps = list(zip(self._nodes, self._nodes[1:], strict=False))
        for mother, node in steps:
            if not any(one is node for one in mother.GetVolume()._nodes):
                self.Error("Align", f"{self.GetName()} cannot align node {node.GetName()}")
                return False
        volume = self._nodes[0].GetVolume()
        for level, node in enumerate(self._nodes[1:], 1):
            if not node._cloned:
                self._nodes[level] = node.replaced(volume, cloned(node.GetVolume()))
            volume = self._nodes[level].GetVolume()
        return True

    def _move(self, matrix: Any, shape: Any) -> None:
        if shape is not None:
            self.GetVolume().SetShape(shape)
        if matrix is None:
            return
        matrix.RegisterYourself()
        self._nodes[-1].SetMatrix(matrix)
        navigator = _manager().GetCurrentNavigator()
        self._frames[-1] = navigator._below(self._frames[-2], matrix)
        self._numbers[-1] = self._numbers[-2]  # ROOT makes it from its mother's, name and all

    def _slice_again(self) -> None:
        """What was worked out of where things are in the mother forgotten; and in what the
        mother is in, as far up as assemblies go, whose sizes are their daughters'. ROOT stops
        short of the top volume there, so it does here."""
        for level in range(self.GetLevel() - 1, 0, -1):
            volume = self.GetVolume(level)
            if volume.IsAssembly() or self.GetVolume(level + 1).IsAssembly():
                volume._unsliced()
            if not volume.IsAssembly():
                break
            volume._around = None
        self.GetVolume(self.GetLevel() - 1)._unsliced()
