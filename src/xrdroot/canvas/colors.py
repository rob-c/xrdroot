"""The colours one canvas draws with: ROOT's table, then whatever it saved.

A ROOT object never writes a colour, only a number: ``fLineColor = 2`` is
whatever colour 2 was in the session that drew it. The numbers every session
starts with are :mod:`xrdroot.colors`' table, ROOT's own to the bit. A
canvas ROOT saved after drawing also carries the colours it used, as a
``ListOfColors`` of ``TColor`` - a colour a macro made for itself among them,
which no table has - and its palette; those, when there, come first.
"""

from __future__ import annotations

from typing import Any

from ..colors import COLORS, PALETTES, RGB, UNKNOWN, _rgb

__all__ = ["Colors"]


class Colors:
    """The colour table one canvas draws with.

    >>> Colors().rgb(2)
    (1.0, 0.0, 0.0)
    """

    __slots__ = ("saved", "palette", "gradients", "gray", "alphas")

    def __init__(self) -> None:
        #: The colours the canvas saved, by index, over ROOT's own.
        self.saved: dict[int, RGB] = {}
        #: The indices of the palette the canvas was drawn with, if it saved one.
        self.palette: list[int] = []
        #: The gradients the canvas saved, by index: shades laid over what is filled with them.
        self.gradients: dict[int, Any] = {}
        #: Whether every colour is drawn as its grey, as a canvas ``SetGrayscale`` draws.
        self.gray = False
        #: The colours the canvas saved as see-through, ``TColor::SetAlpha``'s, by index.
        self.alphas: dict[int, float] = {}

    def adopt(self, colors: list[Any]) -> None:
        """Take the ``TColor`` objects a canvas saved, each by its number - a gradient among
        them both by its first stop's colour and as the shade it is."""
        from .gradient import CLASSES, gradient_of

        for color in colors:
            number = int(color.get("fNumber", -1))
            if number >= 0 and getattr(color, "classname", "") in CLASSES:
                self.gradients[number] = gradient_of(color)
            if number >= 0:
                self.saved[number] = (
                    float(color.get("fRed", 0.0)),
                    float(color.get("fGreen", 0.0)),
                    float(color.get("fBlue", 0.0)),
                )
                self.alphas[number] = float(color.get("fAlpha", 1.0))

    def rgb(self, index: Any) -> RGB:
        """The colour of ``index``: saved, ROOT's, or black for one nobody defined."""
        number = int(index)
        found = self.saved[number] if number in self.saved else _rgb(COLORS.get(number, UNKNOWN))
        if not self.gray:
            return found
        level = 0.299 * found[0] + 0.587 * found[1] + 0.114 * found[2]  # TColor::GetGrayscale
        return (level, level, level)

    def rgba(self, index: Any, alpha: float = 1.0) -> tuple[float, float, float, float]:
        """The colour of ``index`` with an opacity, as matplotlib takes one."""
        red, green, blue = self.rgb(index)
        return (red, green, blue, alpha)

    def stroke(self, index: Any) -> tuple[float, ...]:
        """What a line of colour ``index`` is drawn in: the colour, see-through as far as
        ``TColor::SetAlpha`` made it - each line laid over what is under it."""
        alpha = self.alphas.get(int(index), 1.0)
        return self.rgb(index) if alpha == 1.0 else self.rgba(index, alpha)

    def hexed(self, index: Any) -> str:
        """The colour of ``index`` as ``"#rrggbb"``, which every drawing library takes."""
        return "#" + "".join(f"{round(channel * 255):02x}" for channel in self.rgb(index))

    def colormap(self) -> Any:
        """The palette a colour plot is drawn in: the saved one, or ROOT's ``kBird``."""
        from matplotlib.colors import ListedColormap

        if self.palette:
            return ListedColormap([self.rgb(index) for index in self.palette], "saved")
        return ListedColormap(list(PALETTES["bird"]), "kBird")
