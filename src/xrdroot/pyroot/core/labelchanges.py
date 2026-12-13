"""``ChangeLabel`` and ``ChangeLabelByValue``, which ``TAxis`` and ``TGaxis`` both have.

ROOT keeps the changes in the axis's ``fModLabs`` and makes each as it paints the label. Here
they are a list of tuples among the axis's members, which :mod:`xrdroot.canvas` reads.
"""

from __future__ import annotations

from typing import Any

__all__ = ["LabelChanges"]


class LabelChanges:
    """An axis whose labels may be restyled one at a time."""

    def _changes_in(self) -> dict[str, Any]:
        """The members the changes are kept among."""
        raise NotImplementedError

    def ChangeLabel(
        self, labNum: int = 0, labAngle: float = -1.0, labSize: float = -1.0, labAlign: int = -1,
        labColor: int = -1, labFont: int = -1, labText: str = "",
    ) -> None:  # fmt: skip
        """``ChangeLabel``: one label restyled - a size of zero erases it - or, for ``0``, none.

        A second change of the same label replaces the first, as ROOT keeps one per number.
        """
        members = self._changes_in()
        kept = [c for c in members.get("_changed_labels", []) if c[0] != int(labNum)]
        if int(labNum):
            kept.append((int(labNum), float(labAngle), float(labSize), int(labAlign),
                         int(labColor), int(labFont), str(labText)))  # fmt: skip
        members["_changed_labels"] = kept if int(labNum) else []

    def ChangeLabelByValue(
        self, labValue: float, labAngle: float = -1.0, labSize: float = -1.0, labAlign: int = -1,
        labColor: int = -1, labFont: int = -1, labText: str = "",
    ) -> None:  # fmt: skip
        """``ChangeLabelByValue``: the label of that value restyled, among the changes by
        number in the order made - numbered ``0``, the value after."""
        self._changes_in().setdefault("_changed_labels", []).append(
            (0, float(labAngle), float(labSize), int(labAlign), int(labColor), int(labFont),
             str(labText), float(labValue)))  # fmt: skip
