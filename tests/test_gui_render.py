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


def test_with_no_backend_at_all_the_refusal_says_the_install_is_broken(monkeypatch, tmp_path):
    monkeypatch.setattr(qt, "available", lambda: False)
    monkeypatch.setattr(html, "available", lambda: False)
    assert gui.backends() == []
    with pytest.raises(UnsupportedFeatureError, match="this install is incomplete"):
        gui.render(_frame(), str(tmp_path / "none.png"))


def test_a_backend_asked_for_by_name_is_the_one_used(monkeypatch, tmp_path):
    monkeypatch.setattr(qt, "render", lambda node, path: f"qt:{path}")
    assert gui.render(Node("TGButton"), str(tmp_path / "x"), "qt").startswith("qt:")


def test_qt_says_so_when_the_path_cannot_be_written_at_all(tmp_path):
    if not qt.available():
        pytest.skip("no Qt binding installed")
    with pytest.raises(UnsupportedFeatureError, match="could not write"):
        gui.render(_frame(), str(tmp_path / "missing-directory" / "layout.png"))


def test_an_eve_element_keeps_the_position_colour_and_size_a_macro_sets_on_it():
    arrow = R.TEveArrow()
    assert arrow.GetV() == (0.0, 0.0, 0.0)
    arrow.SetV(1, 2, 3)
    arrow.SetMainColor(2)
    arrow.SetLength(5.0)
    arrow.SetRadius(0.5)
    assert arrow.GetV() == (1.0, 2.0, 3.0)
    assert (arrow.GetMainColor(), arrow.GetLength(), arrow.GetRadius()) == (2, 5.0, 0.5)
    assert not hasattr(R.TGButton(), "SetV")  # a GUI widget has no position of its own


def test_the_3d_backend_writes_a_figure_that_rotates(tmp_path):
    from xrdroot.gui import three_d

    if not three_d.available():
        pytest.skip("plotly is not installed")
    arrow = R.TEveArrow()
    arrow.SetV(1, 2, 3)
    arrow.SetMainColor(2)
    box = R.TEveBox()
    box.SetV(-1, 0, 1)
    written = gui.render_3d([arrow, box], str(tmp_path / "eve.html"))
    document = (tmp_path / "eve.html").read_text(encoding="utf-8")
    assert written.endswith("eve.html") and "scatter3d" in document


def test_a_widget_can_hold_a_pad_and_the_tree_carries_it_to_the_backend():
    canvas = R.TCanvas("c", "c", 200, 150)
    histogram = R.TH1F("h", "h", 4, 0.0, 4.0)
    histogram.Fill(1)
    histogram.Draw()
    frame = R.TGMainFrame()
    assert frame.GetCanvas() is None
    frame.SetCanvas(canvas)
    assert frame.GetCanvas() is canvas
    assert node_of(frame).canvas is canvas


def test_an_html_page_embeds_a_plain_pad_as_its_own_picture(tmp_path):
    if not html.available():
        pytest.skip("no plotly for the HTML backend")
    canvas = R.TCanvas("c", "c", 200, 150)
    histogram = R.TH1F("h", "h", 4, 0.0, 4.0)
    histogram.Fill(1.0)
    histogram.Draw()
    frame = R.TGMainFrame()
    frame.SetCanvas(canvas)
    gui.render(frame, str(tmp_path / "plain.html"), "html")
    document = (tmp_path / "plain.html").read_text(encoding="utf-8")
    assert 'src="data:image/png;base64,' in document
    assert "Plotly.newPlot" not in document  # a flat pad is a picture, not a turning page


def test_an_html_page_embeds_a_deep_pad_as_the_page_that_turns(tmp_path):
    if not html.available():
        pytest.skip("no plotly for the HTML backend")
    canvas = R.TCanvas("c", "c", 200, 150)
    histogram = R.TH2F("h2", "h2", 3, 0.0, 3.0, 3, 0.0, 3.0)
    histogram.Fill(1.0, 1.0)
    histogram.Draw("SURF")
    frame = R.TGMainFrame()
    frame.SetCanvas(canvas)
    gui.render(frame, str(tmp_path / "deep.html"), "html")
    document = (tmp_path / "deep.html").read_text(encoding="utf-8")
    assert "Plotly.newPlot" in document
    assert '<img alt="pad"' not in document  # the surface, not the raster of the flat pad


def test_a_gui_frame_holding_a_pad_draws_the_pads_own_pixels(tmp_path):
    if not qt.available():
        pytest.skip("no Qt binding installed")
    canvas = R.TCanvas("c", "c", 200, 150)
    histogram = R.TH1F("h", "h", 4, 0.0, 4.0)
    histogram.Fill(1)
    histogram.Draw()
    frame = R.TGMainFrame()
    frame.SetCanvas(canvas)
    gui.render(frame, str(tmp_path / "canvas.png"))
    assert (tmp_path / "canvas.png").stat().st_size > 0


def test_each_recorded_kind_reaches_the_qt_class_that_draws_it():
    from PySide6 import QtWidgets

    QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    for kind, expected in (("TGCheckButton", QtWidgets.QCheckBox),
                           ("TGRadioButton", QtWidgets.QRadioButton),
                           ("TGButton", QtWidgets.QPushButton),
                           ("TGTextEntry", QtWidgets.QLineEdit),
                           ("TGLabel", QtWidgets.QLabel),
                           ("TGComboBox", QtWidgets.QComboBox),
                           ("TGListBox", QtWidgets.QListWidget),
                           ("TGTreeView", QtWidgets.QTreeWidget),
                           ("TGTextView", QtWidgets.QTextEdit),
                           ("TGHSlider", QtWidgets.QSlider),
                           ("TGSpinButton", QtWidgets.QSpinBox),
                           ("TGProgressBar", QtWidgets.QProgressBar),
                           ("TGTab", QtWidgets.QTabWidget)):
        assert isinstance(qt._widget_for(Node(kind), QtWidgets), expected), kind
    assert qt._widget_for(Node("TGCompositeFrame"), QtWidgets) is None


def test_an_arrow_draws_as_a_line_a_box_as_a_mesh_and_anything_else_as_a_marker():
    from xrdroot.gui import three_d

    if not three_d.available():
        pytest.skip("plotly is not installed")
    arrow = R.TEveArrow()
    arrow.SetV(0, 0, 0)
    arrow.SetLength(3.0)
    box = R.TEveBox()
    box.SetV(-1, -1, 0)
    box.SetLength(2.0)
    point = R.TEvePointSet()
    point.SetV(2, 2, 2)
    is_line = three_d._trace_for(arrow)
    is_mesh = three_d._trace_for(box)
    is_marker = three_d._trace_for(point)
    assert is_line.type == "scatter3d" and max(is_line.x) == 3.0
    assert is_mesh.type == "mesh3d" and len(is_mesh.x) == 8
    assert is_marker.type == "scatter3d" and list(is_marker.x) == [2.0]


def test_a_tube_kind_is_drawn_as_a_line_too():
    from xrdroot.gui import three_d

    if not three_d.available():
        pytest.skip("plotly is not installed")
    tube = type("Fake", (), {"ClassName": "TEveTube", "_v": (0.0, 0.0, 0.0),
                             "_length": 1.0, "_color": 3})()
    assert three_d._trace_for(tube).mode == "lines+markers"


def test_an_unknown_colour_index_falls_back_to_black():
    from xrdroot.gui import three_d

    element = type("Fake", (), {"_color": 99})()
    assert three_d._colour(element) == "black"


def test_the_html_backend_embeds_the_pad_so_the_page_carries_its_own_picture(tmp_path):
    if not html.available():
        pytest.skip("plotly is not installed")
    canvas = R.TCanvas("c", "c", 160, 120)
    histogram = R.TH1F("h", "h", 4, 0.0, 4.0)
    histogram.Fill(2)
    histogram.Draw()
    frame = R.TGMainFrame()
    frame.SetCanvas(canvas)
    gui.render(frame, str(tmp_path / "page.html"), "html")
    document = (tmp_path / "page.html").read_text(encoding="utf-8")
    assert "data:image/png;base64," in document


def test_a_digit_set_holds_the_points_a_macro_adds_and_draws_them_all(tmp_path):
    from xrdroot.gui import three_d

    points = R.TEvePointSet()
    assert points.GetNdigits() == 0
    for index in range(25):
        assert points.AddDigit(index, index * 2.0, 0.0, 1.0) == index
    assert points.GetNdigits() == 25
    assert points.GetDigit(3) == (3.0, 6.0, 0.0, 1.0)
    if three_d.available():
        trace = three_d._trace_for(points)
        assert len(trace.x) == 25
    points.Reset()
    assert points.GetNdigits() == 0
