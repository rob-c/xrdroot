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


#: The recorded widget kind -> the Qt class that draws it, matched on a fragment of the name.
KINDS = (
    # The specific names come before the general one: "TGSpinButton" and "TGCheckButton" both
    # contain "Button", and the first match is the one that draws them.
    ("CheckButton", "QCheckBox"),
    ("RadioButton", "QRadioButton"),
    ("SpinButton", "QSpinBox"),
    ("Button", "QPushButton"),
    ("TextEntry", "QLineEdit"),
    ("Label", "QLabel"),
    ("ComboBox", "QComboBox"),
    ("ListBox", "QListWidget"),
    ("Browser", "QTreeWidget"),
    ("TreeView", "QTreeWidget"),
    ("TextView", "QTextEdit"),
    ("Slider", "QSlider"),
    ("ProgressBar", "QProgressBar"),
    ("Tab", "QTabWidget"),
)


def _widget_for(node: Node, qt: Any) -> Any:
    """The Qt class for one recorded kind, or ``None`` when the kind is only a container."""
    for fragment, name in KINDS:
        if fragment in node.kind:
            label = name in ("QPushButton", "QCheckBox", "QRadioButton", "QLabel")
            written = getattr(qt, name)(node.text) if label else getattr(qt, name)()
            if name in ("QLineEdit", "QTextEdit"):
                written.setText(node.text)
            return written
    return None


def _canvas_widget(node: Node, qt: Any) -> Any:
    """A label showing the pad embedded in ``node``, drawn by the pad's own renderer."""
    import tempfile

    path = os.path.join(tempfile.mkdtemp(), "pad.png")
    from PySide6.QtGui import QPixmap

    node.canvas.SaveAs(path)
    label = qt.QLabel()
    label.setPixmap(QPixmap(path))
    return label


def _filled_tree(widget: Any, node: Node) -> Any:
    """The browser's entries as the items of its tree, nested as the model nested them."""
    for child in node.children:
        widget.addTopLevelItem(_tree_item(child))
    return widget


def _tree_item(node: Node) -> Any:
    """One tree item with its children under it."""
    from PySide6.QtWidgets import QTreeWidgetItem

    made = QTreeWidgetItem([node.text or node.kind])
    for child in node.children:
        made.addChild(_tree_item(child))
    return made


def _browser_window(node: Node, qt: Any) -> Any:
    """The browser's window: the tree of entries on the left, the browsed pad beside it."""
    window = qt.QWidget()
    layout = qt.QHBoxLayout(window)
    tree = qt.QTreeWidget()
    _filled_tree(tree, node)
    tree.setHeaderHidden(True)
    tree.expandAll()
    tree.setMinimumWidth(220)
    layout.addWidget(tree)
    if node.canvas is not None:
        layout.addWidget(_canvas_widget(node, qt))
    return window


def _build(node: Node, qt: Any) -> Any:
    """The Qt widget for one node: a pad's picture if it holds one, else its kind's widget."""
    if node.kind == "TBrowser":
        return _browser_window(node, qt)
    widget = _canvas_widget(node, qt) if node.canvas is not None else _widget_for(node, qt)
    if widget is not None and widget.metaObject().className() == "QTreeWidget":
        _filled_tree(widget, node)
        widget.setHeaderHidden(True)
        widget.expandAll()
    if widget is None:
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
