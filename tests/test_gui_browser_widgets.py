"""The browser window's Qt parts, clicked as a person clicks them: no ROOT behind them.

Each widget of :mod:`xrdroot.gui.browser` is made offscreen and driven with
``QTest`` - mouse clicks, double clicks, key presses - and what it reports to
its listeners is what is checked, so the window is tested as it is used.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest

from xrdroot.gui import browser as package
from xrdroot.gui.browser import qt
from xrdroot.gui.browser.canvastab import CanvasTab
from xrdroot.gui.browser.command import CommandTab
from xrdroot.gui.browser.editor import EditorTab
from xrdroot.gui.browser.filepanel import DRAW_OPTIONS, FilePanel
from xrdroot.gui.browser.icons import KINDS, icon, pixmap
from xrdroot.gui.browser.listtree import ListTree, kButton1, kButton3
from xrdroot.gui.browser.mainframe import BrowserWindow, kBottom, kLeft, kRight


def pump(times: int = 5) -> None:
    """Let Qt deliver what is queued: timers, repaints, layouts."""
    for _ in range(times):
        qt.process_events()
        time.sleep(0.01)


def click(widget: Any, where: Any, button: Any = Qt.MouseButton.LeftButton) -> None:
    QTest.mouseClick(widget, button, Qt.KeyboardModifier.NoModifier, where)
    pump(2)


def double_click(widget: Any, where: Any) -> None:
    """A real double click: a press and release, then the second press Qt calls a double."""
    click(widget, where)
    QTest.mouseDClick(widget, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, where)
    pump(2)


@pytest.fixture(autouse=True)
def _application() -> None:
    qt.application()


# -- the package and Qt ------------------------------------------------------------------


def test_the_package_hands_out_each_part_and_refuses_a_name_it_has_not() -> None:
    assert package.ListTree is ListTree
    assert package.BrowserWindow is BrowserWindow
    assert package.icon is icon
    with pytest.raises(AttributeError):
        _ = package.Nonesuch


def test_a_display_is_there_when_qt_is_told_where_or_the_system_always_has_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    assert qt.has_display()
    monkeypatch.delenv("QT_QPA_PLATFORM")
    monkeypatch.setattr(sys, "platform", "darwin")
    assert qt.has_display()
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert not qt.has_display()
    monkeypatch.setenv("DISPLAY", ":0")
    assert qt.has_display()


def test_processing_events_without_qt_loaded_wakes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delitem(sys.modules, "PySide6.QtWidgets")
    assert qt.process_events() is False


def test_a_busy_cursor_round_a_gesture_is_put_back_when_it_ends(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from PySide6.QtWidgets import QApplication

    with qt.busy():
        assert QApplication.overrideCursor() is not None  # the watch, while the work runs
    assert QApplication.overrideCursor() is None  # and the arrow again afterwards
    monkeypatch.delitem(sys.modules, "PySide6.QtWidgets")
    with qt.busy():  # a process with no application has no cursor to change
        pass


def test_the_loop_returns_at_once_with_no_window_and_serves_one_until_it_closes() -> None:
    assert qt.run() == 0
    window = BrowserWindow("looped")
    window.show()
    qt.opened(window)
    qt.single_shot(50, lambda: qt.closed(window))
    assert qt.run() == 0
    assert window not in qt.OPEN
    window.close()


def test_closing_a_window_not_open_leaves_the_others(monkeypatch: pytest.MonkeyPatch) -> None:
    kept = object()
    monkeypatch.setattr(qt, "OPEN", [kept])
    qt.closed(object())
    assert qt.OPEN == [kept]
    qt.opened(kept)
    assert qt.OPEN == [kept]


def test_closing_the_last_window_with_qt_never_loaded_quits_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    window = object()
    monkeypatch.setattr(qt, "OPEN", [window])
    monkeypatch.delitem(sys.modules, "PySide6.QtWidgets")
    qt.closed(window)
    assert qt.OPEN == []


def test_the_prompt_serves_the_windows_until_a_line_comes(monkeypatch: pytest.MonkeyPatch) -> None:
    asked = iter([False, False, True])
    monkeypatch.setattr(qt, "OPEN", [object()])
    monkeypatch.setattr(qt, "POLL", 0.0)
    assert qt.wait_for_input(lambda: next(asked)) == 0
    monkeypatch.setattr(qt, "OPEN", [])
    assert qt.wait_for_input() == 0


def test_standard_input_is_ready_when_select_says_so_or_cannot_say(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import select

    monkeypatch.setattr(select, "select", lambda *_: ([sys.stdin], [], []))
    assert qt._stdin_ready()

    def broken(*_: Any) -> Any:
        raise ValueError("closed")

    monkeypatch.setattr(select, "select", broken)
    assert qt._stdin_ready()


def test_the_input_hook_is_installed_once_and_only_at_a_terminal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import ctypes

    class Terminal:
        def isatty(self) -> bool:
            return True

    slot = ctypes.c_void_p.in_dll(ctypes.pythonapi, "PyOS_InputHook")
    before = slot.value
    monkeypatch.setattr(qt, "_HOOK", [])
    monkeypatch.setattr(sys, "stdin", Terminal())
    try:
        assert qt.install_input_hook() is True
        assert slot.value
        assert qt.install_input_hook() is False
    finally:
        slot.value = before
    monkeypatch.setattr(qt, "_HOOK", [])
    monkeypatch.setattr(sys, "stdin", type("Piped", (), {"isatty": lambda self: False})())
    assert qt.install_input_hook() is False


# -- icons ---------------------------------------------------------------------------------


def test_every_icon_is_drawn_on_the_sixteen_pixel_grid_and_kept_once_drawn() -> None:
    for kind in KINDS:
        drawn = pixmap(kind)
        assert (drawn.width(), drawn.height()) == (16, 16)
        assert not drawn.toImage().isNull()
    assert icon("h1") is icon("h1")
    assert not pixmap("no such kind").isNull()


# -- the list tree -------------------------------------------------------------------------


def _filled() -> tuple[ListTree, Any, Any, Any]:
    tree = ListTree()
    top = tree.AddItem(None, "top", "data", icon("ofolder"), closed=icon("folder"))
    child = tree.AddItem(top, "child", 7)
    other = tree.AddItem(None, "other")
    tree.widget.resize(300, 200)
    tree.widget.show()
    pump()
    return tree, top, child, other


def test_items_are_found_by_name_and_by_what_they_stand_for() -> None:
    tree, top, child, other = _filled()
    assert (tree.GetFirstItem(), tree.top_items()) == (top, [top, other])
    assert tree.FindChildByName(None, "other") is other
    assert tree.FindChildByName(top, "child") is child
    found = (tree.FindChildByData(top, 7), tree.FindChildByData(None, "nothing"))
    assert found == (child, None)
    found = (tree.FindItemByObj(top, 7), tree.FindItemByObj(top, "nowhere"))
    assert found == (child, None)
    assert tree.FindItemByObj(None, 7) is None
    assert ListTree().GetFirstItem() is None


def test_items_are_walked_by_sibling_parent_and_first_child_and_named_by_their_path() -> None:
    tree, top, child, other = _filled()
    assert top.GetNextSibling() is other
    assert other.GetNextSibling() is None
    assert child.GetNextSibling() is None
    assert child.GetParent() is top
    assert top.GetFirstChild() is child
    assert other.GetFirstChild() is None
    assert tree.GetPathnameFromItem(child) == "/top/child"
    assert repr(child) == "<ListTreeItem 'child'>"


def test_an_item_keeps_its_text_tip_data_and_drag_flag() -> None:
    tree, _top, child, _other = _filled()
    child.Rename("renamed")
    assert child.GetText() == "renamed" and child.qt.text(0) == "renamed"
    child.SetUserData("now", True)
    assert child.GetUserData() == "now"
    child.SetTipText("a tip")
    assert child.GetTipText() == "a tip"
    tree.SetToolTipItem(child, "another")
    tree.SetToolTipItem(None, "ignored")
    assert child.GetTipText() == "another"
    child.SetDNDSource(True)
    assert child.IsDNDSource()
    child.SetActive(True)
    assert child.IsActive()


def test_a_folder_shows_its_open_picture_open_and_its_shut_one_shut() -> None:
    tree, top, child, _other = _filled()
    shut = top.qt.icon(0).cacheKey()
    tree.OpenItem(top)
    pump()
    assert top.IsOpen() and top.qt.icon(0).cacheKey() != shut
    tree.CloseItem(top)
    pump()
    assert not top.IsOpen() and top.qt.icon(0).cacheKey() == shut
    child.show_picture()  # no pictures given: nothing to show
    assert child.qt.icon(0).isNull()


def test_clicks_double_clicks_and_right_clicks_reach_the_listeners_as_roots_buttons() -> None:
    tree, top, _child, _other = _filled()
    heard: list[Any] = []
    tree.on_clicked.append(lambda item, button, x, y: heard.append(("click", item, button)))
    tree.on_double_clicked.append(lambda item, button: heard.append(("double", item, button)))
    where = tree.widget.visualItemRect(top.qt).center()
    double_click(tree.widget.viewport(), where)
    assert ("click", top, kButton1) in heard and ("double", top, kButton1) in heard
    assert top.IsOpen()  # a double click with children opens the folder
    click(tree.widget.viewport(), where, Qt.MouseButton.RightButton)
    tree._context(where)
    assert ("click", top, kButton3) in heard
    heard.clear()
    tree._context(QPoint(5, 190))  # nowhere near an item
    assert heard == []


def test_a_double_click_on_an_entry_without_children_leaves_it_as_it_was() -> None:
    tree, _top, _child, other = _filled()
    tree._double_clicked(other.qt)
    assert not other.IsOpen()


def test_a_checkbox_tells_its_listeners_when_a_person_turns_it_not_when_a_program_does() -> None:
    tree, top, _child, _other = _filled()
    boxed = tree.AddItem(top, "boxed", "payload", checkbox=True)
    heard: list[Any] = []
    tree.on_checked.append(lambda obj, on: heard.append((obj, on)))
    tree.CheckItem(boxed, True)
    assert boxed.IsChecked() and heard == []
    boxed.qt.setCheckState(0, Qt.CheckState.Unchecked)
    assert heard == [("payload", False)]
    tree.RemoveCheckBox(boxed)
    assert not boxed.HasCheckBox() and not boxed.IsChecked()
    tree._changed(top.qt)  # not a checkbox: nobody told
    tree._changed(object())
    assert heard == [("payload", False)]


def test_items_are_deleted_one_or_all_beneath_and_sorted() -> None:
    tree, top, child, other = _filled()
    tree.AddItem(top, "b")
    tree.AddItem(top, "a")
    tree.SortChildren(top)
    assert [c.GetText() for c in top._children] == ["a", "b", "child"]
    tree.AddItem(child, "deep", 7)
    assert tree.RecursiveDeleteItem(top, 7) == 1
    assert tree.FindChildByName(top, "child") is None
    tree.DeleteChildren(top)
    assert top.GetFirstChild() is None
    tree.DeleteItem(other)
    assert tree.top_items() == [top]
    assert tree.item_of(None) is None


def test_highlighting_selecting_scrolling_and_clearing_the_view() -> None:
    tree, top, child, _other = _filled()
    tree.HighlightItem(child)
    assert tree.GetSelected() is child
    tree.HighlightItem(None)
    tree.SetSelected(top)
    assert tree.GetSelected() is top
    tree.ClearHighlighted()
    tree.AdjustPosition(child)
    tree.AdjustPosition(None)
    tree.ClearViewPort()


# -- the files panel -----------------------------------------------------------------------


def test_the_files_panel_offers_roots_draw_options_and_reports_its_buttons() -> None:
    panel = FilePanel()
    panel.widget.show()
    pump()
    assert [panel.draw_option.itemText(i) for i in range(panel.draw_option.count())] == list(
        DRAW_OPTIONS
    )
    heard: list[Any] = []
    panel.on_sort.append(lambda: heard.append("sort"))
    panel.on_filter.append(lambda: heard.append("filter"))
    panel.on_refresh.append(lambda: heard.append("refresh"))
    panel.on_file_type.append(lambda index: heard.append(index))
    for button in (panel.sort_button, panel.filter_button, panel.refresh_button):
        click(button, button.rect().center())
    panel.file_type.activated.emit(2)
    panel.file_type.setEditText("*.C")
    QTest.keyClick(panel.file_type.lineEdit(), Qt.Key.Key_Return)
    pump()
    assert heard == ["sort", "filter", "refresh", 2, -1]  # Qt says Return twice; heard once
    assert panel.file_type_text() == "*.C"
    panel.SetDrawOption("colz")
    assert panel.GetDrawOption() == "colz"
    panel.SetDrawOption(None)
    assert panel.GetDrawOption() == ""
    panel.set_engaged(panel.sort_button, True, "sorted")
    assert panel.sort_button.isChecked() and panel.sort_button.toolTip() == "sorted"
    panel.set_engaged(panel.sort_button, False)
    assert not panel.sort_button.isChecked()


# -- the canvas tab ------------------------------------------------------------------------


def _png(width: int, height: int) -> bytes:
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice
    from PySide6.QtGui import QImage

    image = QImage(max(width, 1), max(height, 1), QImage.Format.Format_RGB32)
    image.fill(0xFFFFFF)
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data.data())


def test_the_canvas_tab_paints_at_its_size_and_again_after_a_resize() -> None:
    asked: list[tuple[int, int]] = []

    def render(width: int, height: int) -> bytes:
        asked.append((width, height))
        return _png(width, height)

    tab = CanvasTab(render, "c1")
    tab.widget.resize(300, 200)
    tab.widget.show()
    pump()
    tab.refresh()
    assert tab.drawn_size() == (300, 200) == tab.size()
    tab.widget.resize(320, 210)
    pump()
    time.sleep(0.2)
    pump()
    assert asked[-1] == (320, 210)


def test_the_canvas_tab_reports_the_mouse_moving_leaving_and_right_clicking() -> None:
    tab = CanvasTab(_png, "c1")
    tab.widget.resize(200, 100)
    tab.widget.show()
    pump()
    moved: list[Any] = []
    menus: list[Any] = []
    tab.on_motion.append(lambda x, y: moved.append((x, y)))
    tab.on_context.append(lambda x, y, sx, sy: menus.append((x, y)))
    moving = QMouseEvent(QEvent.Type.MouseMove, QPointF(40, 30), QPointF(40, 30),
                         Qt.MouseButton.NoButton, Qt.MouseButton.NoButton,
                         Qt.KeyboardModifier.NoModifier)  # fmt: skip
    qt.application().sendEvent(tab.widget, moving)
    assert (40, 30) in moved
    tab._event(QEvent(QEvent.Type.Leave))
    assert moved[-1] == (-1, -1)
    click(tab.widget, QPoint(50, 20), Qt.MouseButton.RightButton)
    assert menus == [(50, 20)]
    left = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(5, 5), QPointF(5, 5),
                       Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton,
                       Qt.KeyboardModifier.NoModifier)  # fmt: skip
    assert tab._event(left) is False


# -- the editor ----------------------------------------------------------------------------


def test_the_editor_loads_saves_and_hands_its_text_over_to_run(tmp_path: Path) -> None:
    editor = EditorTab("Editor 1")
    source = tmp_path / "macro.C"
    source.write_text("void macro() {}\n", encoding="utf-8")
    assert editor.LoadFile(source)
    assert editor.GetText() == "void macro() {}\n" and editor.file_label.text() == str(source)
    assert not editor.LoadFile(tmp_path / "missing.C")
    editor.SetText("changed")
    editor.Save()
    assert source.read_text(encoding="utf-8") == "changed"
    ran: list[Any] = []
    editor.on_execute.append(lambda text, name: ran.append((text, name)))
    editor.actions["Execute Macro"].trigger()
    assert ran == [("changed", str(source))]
    editor.New()
    assert editor.GetText() == "" and editor.file_label.text() == "Untitled"


def test_the_editor_asks_where_to_open_and_save_and_does_nothing_when_cancelled(
    tmp_path: Path,
) -> None:
    editor = EditorTab()
    target = tmp_path / "saved.C"
    editor.ask_save = lambda: ""
    editor.SetText("text")
    editor.Save()  # no file yet, and the question cancelled
    assert editor.filename == ""
    editor.ask_save = lambda: str(target)
    editor.Save()
    assert target.read_text(encoding="utf-8") == "text"
    editor.ask_open = lambda: ""
    editor.Open()
    assert editor.filename == str(target)
    editor.ask_open = lambda: str(target)
    editor.SetText("")
    editor.Open()
    assert editor.GetText() == "text"
    assert editor.ask_open() == str(target) and EditorTab().ask_open() == ""
    assert EditorTab().ask_save() == ""


def test_the_editor_status_line_follows_the_cursor() -> None:
    editor = EditorTab()
    editor.SetText("one\ntwo")
    cursor = editor.text.textCursor()
    cursor.setPosition(6)
    editor.text.setTextCursor(cursor)
    assert editor.position_label.text() == "Ln 1, Ch 2"
    editor.actions["Select All"]()
    editor.actions["Copy"].trigger()
    editor.actions["Cut"].trigger()
    editor.actions["Paste"].trigger()
    assert editor.GetText() == "one\ntwo"


# -- the command tab -----------------------------------------------------------------------


def test_the_command_tab_runs_a_line_echoes_it_after_the_prompt_and_keeps_it() -> None:
    command = CommandTab()
    command.widget.show()
    command.run = lambda line: f"ran {line}\n"
    command.combo.setEditText("1+1")
    QTest.keyClick(command.combo.lineEdit(), Qt.Key.Key_Return)
    command.combo.setEditText("quiet")
    command.run = lambda line: ""
    QTest.keyClick(command.combo.lineEdit(), Qt.Key.Key_Return)
    assert command.output.toPlainText() == "root []1+1\nran 1+1\nroot []quiet"
    assert command.history() == ["1+1", "quiet"]
    command.combo.setEditText("   ")
    command.HandleCommand()
    assert command.history() == ["1+1", "quiet"]


def test_up_and_down_step_through_the_lines_run() -> None:
    command = CommandTab()
    command.widget.show()
    for line in ("first", "second"):
        command.combo.setEditText(line)
        command.HandleCommand()
    edit = command.combo.lineEdit()
    QTest.keyClick(edit, Qt.Key.Key_Up)
    assert command.combo.currentText() == "second"
    QTest.keyClick(edit, Qt.Key.Key_Up)
    QTest.keyClick(edit, Qt.Key.Key_Up)
    assert command.combo.currentText() == "first"
    QTest.keyClick(edit, Qt.Key.Key_Down)
    QTest.keyClick(edit, Qt.Key.Key_Down)
    assert command.combo.currentText() == ""
    QTest.keyClick(edit, Qt.Key.Key_A)
    assert command.combo.currentText() == "a"
    assert command._key(QEvent(QEvent.Type.FocusIn)) is False


# -- the main frame ------------------------------------------------------------------------


def _framed() -> BrowserWindow:
    """A frame with ROOT's tabs: Files on the left, a canvas and an editor, a prompt below."""
    window = BrowserWindow("frame", 800, 500)
    placed = ((kLeft, "Files"), (kRight, "Canvas_1"), (kBottom, "Command"), (kRight, "Editor 1"))
    for where, title in placed:
        window.AddTab(where, _label(), title)
    window.show()
    return window


def test_the_frame_has_roots_three_tab_areas() -> None:
    window = _framed()
    assert [window.GetNumberOfTabs(where) for where in (kLeft, kRight, kBottom)] == [1, 2, 1]
    window.SetTab(kRight, 1)
    assert window.GetCurrent(kRight) == 1
    window.SetTab(kRight, 9)
    assert window.GetCurrent(kRight) == 1
    window.SetTabTitle("renamed", kRight, 1)
    assert window.GetTabTitle(kRight, 1) == "renamed"
    window.SetStatusText("hello", 3)
    window.SetStatusText("ignored", 9)
    assert window.GetStatusText(3) == "hello"
    window.RemoveTab(kRight, 1)
    assert window.GetNumberOfTabs(kRight) == 1


def test_the_frame_keeps_its_pane_sizes_and_is_grabbed_iconified_and_closed() -> None:
    window = _framed()
    assert window.is_visible()
    sizes = window.splitters[1].sizes()
    window.show()  # shown again: the panes keep the sizes a person gave them
    assert window.splitters[1].sizes() == sizes
    path = window.grab(str(Path(os.environ.get("TMPDIR", "/tmp")) / "frame-test.png"))
    assert os.path.getsize(path) > 1000
    window.iconify()
    window.close()
    assert window.closed


def _label() -> Any:
    from PySide6.QtWidgets import QLabel

    return QLabel("pane")


def test_menus_are_built_from_entries_and_found_by_their_labels() -> None:
    window = BrowserWindow()
    chosen: list[str] = []
    window.set_browser_menu(
        [("&Browse...", "Ctrl+B", lambda: chosen.append("browse")), None,
         ("New &HTML", "Ctrl+H", None), ("Plugins", [("&Macro...", "", lambda: None)])],
        [("&About ROOT...", "", lambda: chosen.append("about"))],
    )  # fmt: skip
    window.set_tab_menus([("&Options", [("&Statistics", "", lambda: chosen.append("stat"), True)])])
    assert window.menu_titles() == ["Browser", "Options", "Help"]
    window.find_action("Browser", "Browse...").trigger()
    window.find_action("Help", "About ROOT...").trigger()
    statistics = window.find_action("Options", "Statistics")
    assert statistics.isCheckable() and statistics.isChecked()
    statistics.trigger()
    assert chosen == ["browse", "about", "stat"]
    assert not window.find_action("Browser", "New HTML").isEnabled()
    assert window.find_action("Browser", "Plugins", "Macro...") is not None
    assert window.find_action("Nowhere", "Nothing") is None


def test_the_frame_tells_its_listeners_of_a_tab_chosen_closed_and_the_window_closed() -> None:
    window = BrowserWindow()
    heard: list[Any] = []
    window.on_tab_selected.append(lambda where, index: heard.append(("tab", where, index)))
    window.on_close_tab.append(lambda index: heard.append(("close", index)))
    window.on_close.append(lambda: heard.append("closed"))
    window.AddTab(kRight, _label(), "one")
    window.AddTab(kRight, _label(), "two")
    window.show()
    window.SetTab(kRight, 1)
    window.tabs[kRight].tabCloseRequested.emit(0)
    window.window.close()
    pump()
    assert ("tab", kRight, 1) in heard and ("close", 0) in heard and heard[-1] == "closed"
    window.window.close()  # a second close says nothing more
    assert heard.count("closed") == 1
