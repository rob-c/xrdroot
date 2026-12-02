"""``TGL5DDataSet``: five variables of a tree, for ROOT's OpenGL picture of them.

``TTree::Draw("a:b:c:d:e", "", "gl5d")`` keeps the five variables of the entries selected and
draws them with OpenGL: iso-surfaces of the density of the first three, coloured by the
fourth, one for each value of the fifth. ROOT in batch has no OpenGL, and neither has this:
the data set is made and put in its pad as ROOT puts it, and the pad paints nothing of it -
which is the empty picture ROOT saves of such a pad in batch.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from ..core.messages import Info
from ..core.objects import TNamed
from .pads import current

__all__ = ["TGL5DDataSet"]


class TGL5DDataSet(TNamed):
    """``TGL5DDataSet(tree)``: the five variables the tree's last ``Draw`` selected."""

    def __init__(self, tree: Any = None) -> None:
        super().__init__("TGL5DDataSet", "TGL5DDataSet")
        columns = [] if tree is None else [tree.GetVal(at) for at in range(5)]
        self._columns = [np.asarray(column) for column in columns]
        self._rows = len(self._columns[0]) if self._columns else 0
        Info("TGL5DDataSet::TGL5DDataSet", "Number of selected rows: %d", self._rows)

    def GetNP(self) -> int:
        """How many entries were selected: the points of the data set."""
        return self._rows

    def Draw(self, option: str = "") -> None:
        """``Draw``: put in the current pad - a canvas made for it if there is none."""
        from .canvas import default_canvas

        (current() or default_canvas()).add(self, str(option))

    def pieces(self, pad: Any = None) -> list[tuple[Any, str]]:
        """What the pad paints of it: nothing, since only OpenGL draws it."""
        return []
