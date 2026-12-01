"""``FilePanel``: the *Files* tab - a draw option, a tree of what there is, and a filter.

``TGFileBrowser`` lays out three rows: sort, filter and refresh buttons with the
draw-option box on the right; the list tree; and the file-type filter along the
bottom. This is those widgets with ROOT's entries in its boxes. What a click
does is decided by whoever holds the callbacks, so the panel draws and reports.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..window import qt_modules
from .icons import icon
from .listtree import ListTree

__all__ = ["DRAW_OPTIONS", "FILE_TYPES", "FilePanel"]

#: The draw options ``TGFileBrowser`` offers, in its order; the box is editable as ROOT's is.
DRAW_OPTIONS = ("", "box", "colz", "lego", "lego1", "lego2", "same", "surf", "surf1", "surf2",
                "surf3", "surf4", "surf5", "text")  # fmt: skip

#: The file-type filter's entries, as ``TGFileBrowser`` words them, and the pattern of each.
FILE_TYPES = ((" All Files (*.*)", ""), (" C/C++ Files (*.c;*.cxx;*.h;...)", "*.[C|c|h]*"),
              (" ROOT Files (*.root)", "*.root"), (" Text Files (*.txt)", "*.txt"))  # fmt: skip


class FilePanel:
    """The *Files* tab's widgets, and the slots its buttons and boxes call."""

    def __init__(self) -> None:
        _core, _gui, widgets = qt_modules()
        self.widget = widgets.QWidget()
        column = widgets.QVBoxLayout(self.widget)
        column.setContentsMargins(2, 2, 2, 2)
        column.setSpacing(2)
        sorting = "Sort Alphabetically\n(Current folder only)"
        self.sort_button = self._button(widgets, "sort", sorting)
        self.filter_button = self._button(widgets, "filter", "Filter Content")
        self.refresh_button = self._button(widgets, "refresh", "Refresh Current Folder")
        self.sort_button.setCheckable(True)
        self.filter_button.setCheckable(True)
        self.draw_option = widgets.QComboBox()
        self.draw_option.setEditable(True)
        self.draw_option.addItems(list(DRAW_OPTIONS))
        self.draw_option.setToolTip("Object Draw Option")
        self.draw_option.setMinimumWidth(80)
        column.addLayout(self._top_row(widgets))
        self.tree = ListTree()
        column.addWidget(self.tree.widget, 1)
        self.file_type = widgets.QComboBox()
        self.file_type.setEditable(True)
        # A typed pattern is applied, not added to the box: Return is heard once, as ROOT's.
        self.file_type.setInsertPolicy(widgets.QComboBox.InsertPolicy.NoInsert)
        self.file_type.addItems([label for label, _pattern in FILE_TYPES])
        column.addLayout(self._bottom_row(widgets))
        #: Called with no argument when its button is pressed.
        self.on_sort: list[Callable[[], None]] = []
        self.on_filter: list[Callable[[], None]] = []
        self.on_refresh: list[Callable[[], None]] = []
        #: Called with the filter's index, or -1 for a pattern typed into the box.
        self.on_file_type: list[Callable[[int], None]] = []
        self.sort_button.clicked.connect(lambda *_: self._tell(self.on_sort))
        self.filter_button.clicked.connect(lambda *_: self._tell(self.on_filter))
        self.refresh_button.clicked.connect(lambda *_: self._tell(self.on_refresh))
        self.file_type.activated.connect(self._file_type_chosen)
        self._typed = False
        self.file_type.lineEdit().returnPressed.connect(self._returned)

    @staticmethod
    def _button(widgets: Any, kind: str, tip: str) -> Any:
        made = widgets.QToolButton()
        made.setIcon(icon(kind))
        made.setToolTip(tip)
        made.setAutoRaise(True)
        return made

    def _top_row(self, widgets: Any) -> Any:
        row = widgets.QHBoxLayout()
        for button in (self.sort_button, self.filter_button, self.refresh_button):
            row.addWidget(button)
        row.addStretch(1)
        row.addWidget(widgets.QLabel("Draw Option:"))
        row.addWidget(self.draw_option)
        return row

    def _bottom_row(self, widgets: Any) -> Any:
        row = widgets.QHBoxLayout()
        row.addWidget(widgets.QLabel("Filter: "))
        row.addWidget(self.file_type, 1)
        return row

    @staticmethod
    def _tell(listeners: list[Callable[[], None]]) -> None:
        for listener in list(listeners):
            listener()

    def _returned(self) -> None:
        """Return in the filter box: one ``-1`` - a typed pattern - however many times Qt's
        editable box says Return was pressed for the one key."""
        if self._typed:
            return
        self._typed = True
        from .qt import single_shot

        single_shot(0, self._typed_pattern)

    def _typed_pattern(self) -> None:
        self._typed = False
        self._file_type_chosen(-1)

    def _file_type_chosen(self, index: int) -> None:
        for listener in list(self.on_file_type):
            listener(int(index))

    def GetDrawOption(self) -> str:
        """The draw option the box shows, typed or chosen."""
        return str(self.draw_option.currentText())

    def SetDrawOption(self, option: Any) -> None:
        self.draw_option.setCurrentText(str(option or ""))

    def file_type_text(self) -> str:
        """What the filter box says, which is a pattern when one was typed into it."""
        return str(self.file_type.currentText()).strip()

    def set_engaged(self, button: Any, engaged: bool, tip: str = "") -> None:
        """A sort or filter button shown pressed or not, as ``SetState`` shows ROOT's."""
        button.setChecked(bool(engaged))
        if tip:
            button.setToolTip(tip)
