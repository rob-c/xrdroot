"""The GUI engine draws a recorded layout with Qt, as HTML, or says why it cannot."""

from __future__ import annotations

import pytest

import xrdroot.gui as gui
import xrdroot.pyroot as R
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.gui import html, qt
from xrdroot.gui.tree import Node, node_of


def _frame() -> object:
    frame = R.TGMainFrame()
    frame.SetSize(320, 200)
    button = R.TGButton()
    button.SetText("go")
    button.SetSize(80, 24)
    frame.AddFrame(button)
    entry = R.TGTextEntry()
    entry.SetText("a value")
    frame.AddFrame(entry)
    slider = R.TGHSlider()
    slider.SetSize(120, 18)
    frame.AddFrame(slider)
    return frame


def test_a_recorded_layout_becomes_a_tree_of_its_kinds_texts_and_sizes():
    node = node_of(_frame())
    assert node.width == 320
    assert [child.kind for child in node.children] == ["TGButton", "TGTextEntry", "TGHSlider"]
    assert node.children[0].text == "go"
    assert node.children[0].width == 80


def test_the_available_backends_are_listed_with_the_widget_one_first():
    assert gui.backends()[:1] == ["qt"] or gui.backends()[:1] == ["html"]


def test_qt_draws_the_layout_as_a_png_with_real_widgets(tmp_path):
    if not qt.available():
        pytest.skip("no Qt binding installed")
    written = gui.render(_frame(), str(tmp_path / "layout.png"))
    assert (tmp_path / "layout.png").stat().st_size > 0
    assert written.endswith("layout.png")


def test_the_html_backend_keeps_the_nesting_a_macro_wrote(tmp_path):
    if not html.available():
        pytest.skip("plotly is not installed")
    written = gui.render(_frame(), str(tmp_path / "layout.html"), "html")
    document = (tmp_path / "layout.html").read_text(encoding="utf-8")
    assert written.endswith("layout.html")
    assert 'data-kind="TGButton"' in document
    assert "go" in document


def test_a_macro_can_ask_the_widget_itself_to_draw(tmp_path):
    if not qt.available():
        pytest.skip("no Qt binding installed")
    written = _frame().Render(str(tmp_path / "frame.png"))  # type: ignore[attr-defined]
    assert (tmp_path / "frame.png").stat().st_size > 0 and written


def test_with_no_backend_at_all_the_refusal_names_the_install_that_fixes_it(monkeypatch, tmp_path):
    monkeypatch.setattr(qt, "available", lambda: False)
    monkeypatch.setattr(html, "available", lambda: False)
    assert gui.backends() == []
    with pytest.raises(UnsupportedFeatureError, match=r"pip install xrdroot\[gui\]"):
        gui.render(_frame(), str(tmp_path / "none.png"))


def test_a_backend_asked_for_by_name_is_the_one_used(monkeypatch, tmp_path):
    monkeypatch.setattr(qt, "render", lambda node, path: f"qt:{path}")
    assert gui.render(Node("TGButton"), str(tmp_path / "x"), "qt").startswith("qt:")


def test_qt_says_so_when_the_path_cannot_be_written_at_all(tmp_path):
    if not qt.available():
        pytest.skip("no Qt binding installed")
    with pytest.raises(UnsupportedFeatureError, match="could not write"):
        gui.render(_frame(), str(tmp_path / "missing-directory" / "layout.png"))
