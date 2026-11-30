"""Drawing a widget tree with Qt: the layout a macro built, as real widgets, as a PNG.

Qt is the only backend here that produces a widget tree rather than a picture of one, so it is
tried first. It runs offscreen, which is what makes it usable in a test and on a machine with no
display: ``QT_QPA_PLATFORM=offscreen`` before the application is created.
"""

from __future__ import annotations

import os
from typing import Any

from .tree import Node

__all__ = ["available", "render"]

#: The size a widget gets when the layout did not ask for one.
DEFAULT_SIZE = (120, 30)


def available() -> bool:
    """True when PySide6 can be imported, which is what draws the widgets."""
    import importlib.util

    return importlib.util.find_spec("PySide6") is not None


def _widgets() -> Any:
    """PySide6's widget module; the extra installs it."""
    from PySide6 import QtWidgets

    return QtWidgets


def _build(node: Node, qt: Any) -> Any:
    """The Qt widget for one node, its children placed inside it."""
    kind = node.kind
    if "Button" in kind or "CheckButton" in kind:
        widget = qt.QPushButton(node.text)
    elif kind.endswith("Label") or kind.endswith("TextEntry"):
        widget = qt.QLineEdit(node.text)
    elif kind.endswith("Slider"):
        widget = qt.QSlider()
    else:
        widget = qt.QWidget()
        layout = qt.QVBoxLayout(widget)
        for child in node.children:
            layout.addWidget(_build(child, qt))
    widget.setMinimumSize(*(node.width, node.height) if node.width else DEFAULT_SIZE)
    return widget


def render(node: Node, path: str) -> str:
    """Draw ``node`` and save it as a PNG, returning the path written."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    qt = _widgets()
    application = qt.QApplication.instance() or qt.QApplication([])
    window = _build(node, qt)
    window.resize(node.width or 320, node.height or 240)
    window.show()
    application.processEvents()
    window.grab().save(path)
    window.close()
    if not os.path.exists(path):
        from ..errors import UnsupportedFeatureError

        raise UnsupportedFeatureError(
            f"Qt could not write {path!r}; the image format is decided by the file's suffix."
        )
    return path
