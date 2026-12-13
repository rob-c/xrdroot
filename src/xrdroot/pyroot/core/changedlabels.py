"""``ChangeLabel``: one label of an axis drawn in a way of its own, whether the axis is a
histogram's or drawn by itself."""

from __future__ import annotations

from typing import Any

__all__ = ["ChangedLabels"]


class ChangedLabels:
    """``TAxis``'s and ``TGaxis``'s list of labels changed, which the drawing reads."""

    members: dict[str, Any]

    def _drawn_as(self) -> dict[str, Any]:
        """The axis's members, as the drawing has them."""
        return self.members

    def ChangeLabel(
        self, labNum: int = 0, labAngle: float = -1.0, labSize: float = -1.0, labAlign: int = -1,
        labColor: int = -1, labFont: int = -1, labText: str = "",
    ) -> None:  # fmt: skip
        """``ChangeLabel``: one label restyled - a size of zero erases it - or, for ``0``, none.

        A second change of the same label replaces the first, as ROOT keeps one per number.
        """
        kept = [c for c in self._drawn_as().get("_changed_labels", []) if c[0] != int(labNum)]
        if int(labNum):
            kept.append((int(labNum), float(labAngle), float(labSize), int(labAlign),
                         int(labColor), int(labFont), str(labText)))  # fmt: skip
        self._drawn_as()["_changed_labels"] = kept if int(labNum) else []

    def ChangeLabelByValue(
        self, labValue: float, labAngle: float = -1.0, labSize: float = -1.0, labAlign: int = -1,
        labColor: int = -1, labFont: int = -1, labText: str = "",
    ) -> None:  # fmt: skip
        """``ChangeLabelByValue``: the label of that value restyled, among the changes by
        number in the order made - numbered ``0``, the value after."""
        self._drawn_as().setdefault("_changed_labels", []).append(
            (0, float(labAngle), float(labSize), int(labAlign), int(labColor), int(labFont),
             str(labText), float(labValue)))  # fmt: skip
