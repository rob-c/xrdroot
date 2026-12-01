"""The browser's small icons, drawn here rather than shipped as pictures.

ROOT's list tree shows a sixteen-pixel picture beside every entry - a folder, a
histogram, a tree, a leaf - chosen by the entry's class through ``root.mimes``.
These are the same subjects drawn afresh from a few shapes each: enough that a
histogram reads as a histogram at a glance, with no image files to carry and no
artwork borrowed. Each icon is a list of shapes on a 16 x 16 grid, painted by one
loop, so adding one is adding a line of data.
"""

from __future__ import annotations

from typing import Any

from ..window import qt_modules

__all__ = ["KINDS", "icon", "pixmap"]

#: The grid every icon is drawn on, in pixels.
SIZE = 16

_YELLOW, _DARK, _BLUE, _RED, _GREEN = "#f4d03f", "#7d6608", "#1f3fbf", "#c0392b", "#1e8449"
_PAPER, _INK, _GREY = "#ffffff", "#000000", "#707070"
_SKY, _WATER, _SEA = "#a9cce3", "#5dade2", "#21618c"  # the geometry's shapes' blues

_AXES = (("line", 2, 2, 2, 13, _INK), ("line", 2, 13, 14, 13, _INK))
_PAGE = (("poly", ((3, 1), (10, 1), (13, 4), (13, 14), (3, 14)), _PAPER, _GREY),
         ("line", 10, 1, 10, 4, _GREY), ("line", 10, 4, 13, 4, _GREY))  # fmt: skip
_FOLDER = (("poly", ((1, 3), (6, 3), (7, 5), (14, 5), (14, 13), (1, 13)), _YELLOW, _DARK),)

# fmt: off
#: Each icon as shapes: ``("rect", x, y, w, h, fill, pen)``, ``("poly", points, fill, pen)``,
#: ``("line", x1, y1, x2, y2, pen)``, ``("ellipse", x, y, w, h, fill, pen)`` and
#: ``("text", x, y, text, pen)``.
KINDS: dict[str, tuple[tuple[Any, ...], ...]] = {
    "folder": _FOLDER,
    "ofolder": (*_FOLDER, ("poly", ((1, 13), (4, 7), (15, 7), (12, 13)), "#f9e79f", _DARK)),
    "rootdb": (("ellipse", 3, 9, 10, 5, "#d5c98a", _DARK), ("rect", 3, 4, 10, 8, "#d5c98a", ""),
               ("line", 3, 4, 3, 12, _DARK), ("line", 13, 4, 13, 12, _DARK),
               ("ellipse", 3, 1, 10, 5, "#eee4a8", _DARK), ("ellipse", 6, 5, 4, 4, _GREEN, _GREEN),
               ("line", 8, 9, 8, 12, "#6e2c00")),
    "h1": (*_AXES, ("rect", 4, 9, 2, 4, _BLUE, _BLUE), ("rect", 6, 4, 2, 9, _BLUE, _BLUE),
           ("rect", 8, 6, 2, 7, _BLUE, _BLUE), ("rect", 10, 10, 2, 3, _BLUE, _BLUE)),
    "h2": (*_AXES, ("rect", 4, 4, 3, 3, "#85c1e9", ""), ("rect", 7, 4, 3, 3, _BLUE, ""),
           ("rect", 10, 7, 3, 3, "#85c1e9", ""), ("rect", 7, 7, 3, 3, "#f1c40f", ""),
           ("rect", 4, 7, 3, 3, _BLUE, ""), ("rect", 7, 10, 3, 3, _BLUE, "")),
    "h3": (("poly", ((2, 6), (6, 2), (14, 2), (14, 10), (10, 14), (2, 14)), "#aed6f1", _BLUE),
           ("line", 2, 6, 10, 6, _BLUE), ("line", 10, 6, 14, 2, _BLUE),
           ("line", 10, 6, 10, 14, _BLUE)),
    "profile": (*_AXES, ("line", 4, 8, 4, 12, _RED), ("line", 7, 4, 7, 8, _RED),
                ("line", 10, 5, 10, 9, _RED), ("line", 13, 8, 13, 12, _RED),
                ("rect", 3, 9, 2, 2, _RED, _RED), ("rect", 6, 5, 2, 2, _RED, _RED),
                ("rect", 9, 6, 2, 2, _RED, _RED), ("rect", 12, 9, 2, 2, _RED, _RED)),
    "tree": (("rect", 7, 10, 2, 5, "#6e2c00", "#6e2c00"), ("ellipse", 2, 1, 12, 10, _GREEN, _GREEN),
             ("ellipse", 5, 3, 3, 3, "#58d68d", "")),
    "ntuple": (("rect", 1, 2, 14, 12, _PAPER, _INK), ("rect", 1, 2, 14, 3, "#f9e79f", _INK),
               ("line", 6, 2, 6, 14, _INK), ("line", 10, 2, 10, 14, _INK),
               ("line", 1, 8, 15, 8, _INK), ("line", 1, 11, 15, 11, _INK),
               ("ellipse", 9, 8, 6, 6, _GREEN, _GREEN)),
    "chain": (("ellipse", 1, 5, 8, 6, "", _GREEN), ("ellipse", 7, 5, 8, 6, "", _GREEN),
              ("ellipse", 4, 7, 2, 2, _GREEN, _GREEN)),
    "branch": (("line", 2, 14, 13, 3, "#6e2c00"), ("line", 3, 14, 14, 3, "#6e2c00"),
               ("ellipse", 3, 3, 6, 4, _GREEN, _GREEN), ("ellipse", 9, 9, 6, 4, _GREEN, _GREEN)),
    "branch_folder": (*_FOLDER, ("ellipse", 5, 7, 7, 5, _GREEN, "#145a32")),
    "leaf": (("poly", ((3, 13), (3, 6), (9, 2), (13, 3), (13, 8), (8, 13)), _GREEN, "#145a32"),
             ("line", 3, 13, 12, 4, "#abebc6")),
    "f1": (*_AXES, ("line", 3, 11, 6, 5, _RED), ("line", 6, 5, 9, 9, _RED),
           ("line", 9, 9, 13, 3, _RED)),
    "f2": (*_AXES, ("line", 3, 11, 6, 5, _RED), ("line", 6, 5, 9, 9, _RED),
           ("line", 9, 9, 13, 3, _RED), ("line", 3, 6, 8, 11, _BLUE),
           ("line", 8, 11, 13, 7, _BLUE)),
    "graph": (*_AXES, ("line", 4, 10, 7, 6, _INK), ("line", 7, 6, 10, 8, _INK),
              ("line", 10, 8, 13, 3, _INK), ("rect", 3, 9, 2, 2, _RED, _RED),
              ("rect", 6, 5, 2, 2, _RED, _RED), ("rect", 9, 7, 2, 2, _RED, _RED)),
    "canvas": (("rect", 1, 2, 14, 12, _PAPER, _INK), ("rect", 1, 2, 14, 3, _BLUE, _INK),
               ("line", 4, 12, 7, 8, _RED), ("line", 7, 8, 12, 11, _RED)),
    "geobox": (("poly", ((2, 6), (6, 2), (14, 2), (14, 10), (10, 14), (2, 14)), _SKY, _SEA),
               ("poly", ((2, 6), (10, 6), (10, 14), (2, 14)), _WATER, _SEA),
               ("line", 10, 6, 14, 2, _SEA)),
    "geotube": (("rect", 3, 4, 10, 9, _WATER, ""), ("ellipse", 3, 10, 10, 5, _WATER, _SEA),
                ("line", 3, 4, 3, 12, _SEA), ("line", 13, 4, 13, 12, _SEA),
                ("ellipse", 3, 1, 10, 5, _SKY, _SEA)),
    "doc": _PAGE,
    "macro": (*_PAGE, ("text", 5, 12, "C", _GREEN)),
    "c_src": (*_PAGE, ("text", 5, 12, "c", _BLUE)),
    "h_src": (*_PAGE, ("text", 5, 12, "h", _RED)),
    "image": (*_PAGE, ("rect", 5, 6, 6, 6, "#85c1e9", _GREY),
              ("ellipse", 6, 7, 2, 2, "#f1c40f", ""),
              ("poly", ((5, 12), (8, 9), (11, 12)), _GREEN, "")),
    "app": (("rect", 1, 2, 14, 12, "#d5d8dc", _INK), ("rect", 1, 2, 14, 3, _GREY, _INK),
            ("line", 4, 8, 7, 10, _INK), ("line", 7, 10, 4, 12, _INK)),
    "slink": (("rect", 0, 9, 7, 7, _PAPER, _INK), ("line", 2, 14, 5, 11, _INK),
              ("line", 5, 11, 3, 11, _INK), ("line", 5, 11, 5, 13, _INK)),
    "sort": (("text", 1, 7, "A", _RED), ("text", 1, 15, "Z", _BLUE), ("line", 11, 2, 11, 13, _INK),
             ("line", 11, 13, 8, 10, _INK), ("line", 11, 13, 14, 10, _INK)),
    "filter": (("poly", ((2, 2), (14, 2), (9, 8), (9, 14), (7, 12), (7, 8)), "#d5d8dc", _INK),),
    "refresh": (("ellipse", 3, 3, 10, 10, "", "#2471a3"), ("rect", 9, 1, 6, 5, "#e8e8e8", ""),
                ("poly", ((9, 2), (14, 4), (9, 7)), "#2471a3", "#2471a3"),
                ("rect", 1, 10, 6, 5, "#e8e8e8", ""),
                ("poly", ((7, 14), (2, 12), (7, 9)), "#2471a3", "#2471a3")),
}
# fmt: on

_MADE: dict[str, Any] = {}


def _tools(fill: str, pen: str) -> tuple[Any, Any]:
    """Qt's brush and pen for a shape, with an empty name meaning none."""
    core, gui, _widgets = qt_modules()
    brush = gui.QBrush(gui.QColor(fill)) if fill else gui.QBrush(core.Qt.BrushStyle.NoBrush)
    line = gui.QPen(gui.QColor(pen)) if pen else gui.QPen(core.Qt.PenStyle.NoPen)
    return brush, line


def _rect(painter: Any, x: int, y: int, w: int, h: int, fill: str, pen: str) -> None:
    brush, line = _tools(fill, pen)
    painter.setBrush(brush)
    painter.setPen(line)
    painter.drawRect(x, y, w - 1, h - 1)


def _ellipse(painter: Any, x: int, y: int, w: int, h: int, fill: str, pen: str) -> None:
    brush, line = _tools(fill, pen)
    painter.setBrush(brush)
    painter.setPen(line)
    painter.drawEllipse(x, y, w - 1, h - 1)


def _poly(painter: Any, points: Any, fill: str, pen: str) -> None:
    core, gui, _widgets = qt_modules()
    brush, line = _tools(fill, pen)
    painter.setBrush(brush)
    painter.setPen(line)
    painter.drawPolygon(gui.QPolygon([core.QPoint(x, y) for x, y in points]))


def _line(painter: Any, x1: int, y1: int, x2: int, y2: int, pen: str) -> None:
    painter.setPen(_tools("", pen)[1])
    painter.drawLine(x1, y1, x2, y2)


def _text(painter: Any, x: int, y: int, text: str, pen: str) -> None:
    font = painter.font()
    font.setPixelSize(8)
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(_tools("", pen)[1])
    painter.drawText(x, y, text)


#: The painter of each shape, by the word its tuple starts with.
_SHAPES: dict[str, Any] = {
    "rect": _rect, "ellipse": _ellipse, "poly": _poly, "line": _line, "text": _text,
}  # fmt: skip


def pixmap(kind: str) -> Any:
    """The sixteen-pixel picture of ``kind``; a kind not drawn here is a blank page."""
    core, gui, _widgets = qt_modules()
    made = gui.QPixmap(SIZE, SIZE)
    made.fill(core.Qt.GlobalColor.transparent)
    painter = gui.QPainter(made)
    for shape in KINDS.get(kind, _PAGE):
        _SHAPES[shape[0]](painter, *shape[1:])
    painter.end()
    return made


def icon(kind: str) -> Any:
    """The ``QIcon`` of ``kind``, drawn once and kept."""
    if kind not in _MADE:
        _MADE[kind] = qt_modules()[1].QIcon(pixmap(kind))
    return _MADE[kind]
