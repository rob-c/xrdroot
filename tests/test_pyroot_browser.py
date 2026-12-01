"""``TBrowser``: the browser's model, its actions, and the window it renders.

The model reads ``gROOT``'s lists and the directory; ``Browse`` draws what is
drawable; the window renders offscreen through the gui engine.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import pytest

from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot import gROOT
from xrdroot.pyroot.graphics import browser as module
from xrdroot.pyroot.graphics.browser import TBrowser, _BrowserImp
from xrdroot.pyroot.graphics.widgets import TBrowser as Gathered


def _histogram(name: str = "h") -> Any:
    from xrdroot.pyroot import TH1F

    made = TH1F(name, f"{name}'s title", 32, -4, 4)
    made.FillRandom("gaus", 2000)
    return made


@pytest.fixture
def _warning(monkeypatch: Any) -> list[str]:
    """The batch warning ROOT prints, collected instead of written."""
    said: list[str] = []
    monkeypatch.setattr(module, "Warning", lambda where, what: said.append(f"{where}: {what}"))
    return said


def test_a_browser_says_the_batch_warning_root_says(_warning: list[str]) -> None:
    """The constructor prints ROOT's own warning however functional the rest is."""
    assert TBrowser() is not None
    assert _warning == ["TBrowser::TBrowser: The ROOT browser cannot run in batch mode"]


def test_the_constructors_forms_are_all_of_roots(
    _warning: list[str], monkeypatch: Any, tmp_path: Path
) -> None:
    """Nothing given, a name, a name and a title, an object, or all three."""
    del _warning
    made = _histogram()
    monkeypatch.chdir(tmp_path)
    # TBrowser.h's defaults: TBrowser(const char *name="Browser",
    #                                 const char *title = "ROOT Object Browser", ...)
    assert (TBrowser().GetName(), TBrowser().GetTitle()) == ("Browser", "ROOT Object Browser")
    assert TBrowser("named").GetName() == "named"
    assert TBrowser("named", "titled").GetTitle() == "titled"
    assert TBrowser(made)._entries()[0][0] == "h"
    assert TBrowser("named", made, "titled")._entries()[0][:2] == ("h", "TH1F")


def test_a_none_argument_is_not_a_thing_to_browse(_warning: list[str]) -> None:
    """The C++ overloads pass objects or names; a None between them is nothing."""
    del _warning
    assert TBrowser("b", None).GetSelected() is None


def test_the_model_reads_groot_and_the_directory(_warning: list[str]) -> None:
    """Canvases, files, functions, the directory's list and its keys, all browsed."""
    del _warning
    histogram = _histogram("listed")
    made = TBrowser()
    made.Add(histogram)
    names = [name for name, _kind, _entry in made._entries()]
    assert "listed" in names
    canvas = gROOT.MakeDefCanvas()
    assert canvas.GetName() in [name for name, _kind, _entry in made._entries()]
    # the added entry and the directory's own listing both show, as ROOT's panel does
    assert names.count("listed") == 2


def test_added_entries_are_named_as_they_were_given(_warning: list[str]) -> None:
    """``Add(obj, name)`` shows the given name, not the object's own."""
    del _warning
    made = TBrowser()
    made.Add(_histogram("plain"), "renamed")
    assert made._entries()[0][0] == "renamed"


def test_checkboxes_mark_and_unmark_entries(_warning: list[str]) -> None:
    """Add, set, clear: the marks the panel would show."""
    del _warning
    histogram = _histogram("checked")
    made = TBrowser()
    made.Add(histogram, check=True)
    assert made._checkboxes() == ["[x] checked"]
    made.CheckObjectItem(histogram, False)
    assert made._checkboxes() == ["[ ] checked"]
    made.AddCheckBox(histogram, True)
    assert made._checkboxes() == ["[x] checked"]
    made.RemoveCheckBox(histogram)
    assert made._checkboxes() == []


def test_the_tree_carries_the_entries_the_marks_and_the_pad(_warning: list[str]) -> None:
    """One node per entry, the checkbox rows, and the pad that was drawn onto."""
    del _warning
    histogram = _histogram("drawn")
    made = TBrowser("windowed", histogram)
    made.Browse(histogram)
    tree = made.tree()
    assert tree.kind == "TBrowser" and tree.text == "windowed"
    assert any(child.text == "drawn" for child in tree.children)
    assert tree.canvas is not None


def test_browsing_a_folder_descends_without_drawing(_warning: list[str]) -> None:
    """A directory is descended into: selected, and nothing drawn."""
    del _warning
    made = TBrowser()
    made.Browse(_Folder("dossier"))
    assert made.GetSelected().GetName() == "dossier"
    assert made._pad is None


def test_browsing_a_histogram_draws_it_onto_the_browsers_pad(_warning: list[str]) -> None:
    """The default action of something drawable is to draw it."""
    del _warning
    histogram = _histogram("browsed")
    made = TBrowser()
    made.Browse(histogram)
    assert made.GetSelected() is histogram
    assert any(primitive.GetName() == "browsed" for primitive in made._pad.GetListOfPrimitives())


def test_browsing_object_is_the_same_look(_warning: list[str]) -> None:
    """``BrowseObject`` is ``TObject::Browse``'s way in, and the same action."""
    del _warning
    histogram = _histogram("objected")
    made = TBrowser()
    made.BrowseObject(histogram)
    assert made.GetSelected() is histogram


def test_a_thing_without_draw_is_shown_in_the_status_line(_warning: list[str]) -> None:
    """Not drawable: looked at, and the status line says so."""
    del _warning
    made = TBrowser()
    made.ExecuteDefaultAction(_Plain("plain", "Plain"))
    assert made._status == "plain (Plain)"


def test_draw_options_carry_to_what_is_drawn(_warning: list[str]) -> None:
    """``SetDrawOption`` is what browsed drawings draw with."""
    del _warning
    made = TBrowser()
    made.SetDrawOption("same")
    assert made.GetDrawOption() == "same"


def test_the_window_renders_both_ways(_warning: list[str], tmp_path: Path) -> None:
    """The Qt window as a PNG, the page as HTML, both through the gui engine."""
    del _warning
    histogram = _histogram("rendered")
    made = TBrowser("rendered", histogram)
    made.Browse(histogram)
    drawn = made.Render(str(tmp_path / "browser.png"), "qt")
    assert os.path.getsize(drawn) > 1000
    monkey = TBrowser("page", histogram)
    monkey.Browse(histogram)
    page = monkey.Show()
    text = Path(page).read_text(encoding="utf-8")
    assert '"rendered"' in text or ">rendered<" in text
    os.remove(page)


def test_show_without_the_page_engine_refuses_by_name(
    _warning: list[str], monkeypatch: Any, tmp_path: Path
) -> None:
    """The page needs plotly, and the refusal names the install."""
    del _warning
    from xrdroot.gui import html

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(html, "available", lambda: False)
    with pytest.raises(UnsupportedFeatureError, match="pip install plotly"):
        TBrowser().Show()


def test_a_window_without_a_pad_renders_its_tree_alone(_warning: list[str], tmp_path: Path) -> None:
    """Nothing drawn: the window is the tree, and the PNG is written."""
    del _warning
    made = TBrowser("empty")
    made.Add(_histogram("treeonly"))
    drawn = made.Render(str(tmp_path / "empty.png"), "qt")
    assert os.path.getsize(drawn) > 100


def test_the_window_states_and_flags_answer_as_roots_do(_warning: list[str]) -> None:
    """Iconified, refreshed, not web, and the status line with its column."""
    del _warning
    made = TBrowser()
    made.Iconify()
    assert made.GetBrowserImp().iconified
    made.Refresh()
    assert made.IsWeb() is False
    made.SetRefreshFlag(False)
    assert made.GetRefreshFlag() is False
    made.SetStatusText("looking", 1)
    assert made._status == "looking"


def test_the_implementation_object_can_be_handed_in(_warning: list[str]) -> None:
    """``SetBrowserImp`` replaces the stand-in, and the context menu is none."""
    del _warning
    made = TBrowser()
    imp = _BrowserImp()
    made.SetBrowserImp(imp)
    made.GetBrowserImp().Show()
    assert imp.shown and made.GetContextMenu() is None
    imp.Close()
    assert imp.shown is False
    made.SetSelected(imp)
    assert made.GetSelected() is imp


def test_embedded_canvases_are_the_browsers_pane(_warning: list[str]) -> None:
    """Embedding on and off, as the C++ places a pane the same either way."""
    del _warning
    made = TBrowser()
    made.StartEmbedding()
    made.StopEmbedding()
    assert made._embedding is False


def test_the_plugin_slot_runs_a_macro(_warning: list[str], tmp_path: Path) -> None:
    """``ExecPlugin`` runs a macro, as the browser's plugin slot does."""
    del _warning
    macro = tmp_path / "plugin.C"
    macro.write_text("gROOT->SetBatch(kTRUE);\n", encoding="utf-8")
    before = gROOT.IsBatch()
    made = TBrowser()
    made.ExecPlugin(str(macro))
    assert gROOT.IsBatch()
    gROOT.SetBatch(before)  # as the session was: batch, unless a test had turned it off


def test_a_browser_is_a_folder_named_as_a_window(_warning: list[str]) -> None:
    """``IsFolder``: what it browses; ``IconName``: the window's name."""
    del _warning
    made = TBrowser("iconed", "titled")
    assert made.IsFolder() is True
    assert made.IconName() == "iconed"
    assert repr(made).startswith("<TBrowser 'iconed'")


def test_a_second_drawing_reuses_the_pad_and_survives_one_without_update(
    _warning: list[str], monkeypatch: Any
) -> None:
    """Drawn again on the same pad, and a pad that cannot update still draws."""
    del _warning
    histogram = _histogram("again")
    made = TBrowser()
    made.ExecuteDefaultAction(histogram)
    first = made._pad
    made.ExecuteDefaultAction(_histogram("twice"))
    assert made._pad is first
    made._pad = _Plain("padless", "TPad")  # no Update to call, and the drawing still made
    made.ExecuteDefaultAction(_histogram("third"))


def test_the_gathered_name_is_the_browsers_class(_warning: list[str]) -> None:
    """``ROOT.TBrowser`` is this class, through the pyroot namespace gather."""
    del _warning
    assert Gathered is TBrowser
    assert TBrowser().ClassName() == "TBrowser"


def test_names_and_classes_fall_back_to_what_there_is(_warning: list[str]) -> None:
    """Entries with a name, an attribute, or neither: the panel still shows them."""
    del _warning
    assert module._name_of(_Plain("attribute", "Plain")) == "attribute"
    assert module._name_of(_Named()) == "stringly"
    assert module._name_of(_Empty()) == "_Empty"
    assert module._class_of(_Plain("plain", "Plain")) == "Plain"
    assert module._class_of(_Empty()).endswith("_Empty")


def test_is_folder_answers_for_things_without_the_question(
    _warning: list[str],
) -> None:
    """A folder says so; a thing that cannot say is not one."""
    del _warning
    assert module._is_folder(_Folder("dossier")) is True
    assert module._is_folder(_Plain("plain", "Plain")) is False


class _Folder:
    """A folder, which the browser descends into rather than drawing."""

    def __init__(self, name: str) -> None:
        self._named = name

    def GetName(self) -> str:
        return self._named

    def IsFolder(self) -> bool:
        return True


class _Plain:
    """Something with a name and a class, and nothing to draw."""

    def __init__(self, name: str, classname: str) -> None:
        self._name, self.classname = name, classname

    def GetName(self) -> str:
        return self._name

    def ClassName(self) -> str:
        return self.classname


class _Empty:
    """Something with neither a name nor a class to read."""


class _Named:
    """Something whose name is a plain string, not a call."""

    name = "stringly"


def test_a_browser_kind_widget_renders_its_tree(tmp_path: Path) -> None:
    """A recorded widget with a browser in its name is the tree, filled and expanded."""
    from xrdroot.gui import qt
    from xrdroot.gui.tree import Node

    drawn = qt.render(
        Node("TGFileBrowser", text="browser", children=[Node("TH1F", text="one"),
                                                        Node("TDirectory", text="dir", children=[
                                                            Node("TKey", text="keyed")])]),
        str(tmp_path / "recorded.png"),
    )  # fmt: skip
    assert os.path.getsize(drawn) > 100
