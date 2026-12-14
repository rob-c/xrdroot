"""``TWebCanvas``: the batch API of ROOT's web canvas, its pictures and its JSON.

The window a ``TWebCanvas`` is - a browser painting the canvas - is not here, and is
refused; what is here is what a script uses it for without a screen: a picture of a pad as
``SaveAs`` writes one, several pads as the pages of a PDF, the batch those pictures are
collected in, and the snapshot of a canvas as ROOT's ``TBufferJSON`` writes it.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, ClassVar

import pytest
from matplotlib import font_manager

from pyrootgraphics import fresh_session  # noqa: F401
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pyroot.graphics import output, webcanvas
from xrdroot.pyroot.graphics.webcanvas import TWebCanvas


@pytest.fixture(autouse=True)
def clean_webcanvas(monkeypatch):
    """The class's own state as a fresh session has it, and none of it left behind."""
    monkeypatch.setattr(webcanvas, "BATCH", 0)
    monkeypatch.setattr(webcanvas, "QUEUED", [])
    monkeypatch.setattr(webcanvas, "CUSTOM_SCRIPTS", "")
    monkeypatch.setattr(webcanvas, "CUSTOM_CLASSES", [])
    monkeypatch.setattr(webcanvas, "READ_ONLY", False)
    monkeypatch.setattr(webcanvas, "FONT_IDS", {})
    yield
    webcanvas.QUEUED.clear()
    from xrdroot.canvas import fonts
    from xrdroot.pyroot.graphics import pads

    fonts.TTF_FILES.clear()
    fonts.face.cache_clear()
    fonts.face_of.cache_clear()
    # A canvas this module drew in is still found by name in gROOT's own search, which asks
    # every canvas; a fresh session has none, so the next test starts as one does.
    pads.CANVASES.clear()
    pads.set_current(None)


def _canvas(name: str = "c"):
    from xrdroot.pyroot import TH1I, TCanvas

    c = TCanvas(name, name, 300, 200)
    h = TH1I("h", "A Gaussian", 40, -4.0, 4.0)
    h.SetDirectory(None)
    h.FillRandom("gaus", 1000)
    h.Draw()
    return c


def test_a_picture_is_the_picture_save_as_writes(tmp_path):
    c = _canvas()
    produced, saved = tmp_path / "produced.png", tmp_path / "saved.png"
    assert TWebCanvas.ProduceImage(c, produced) is True
    c.SaveAs(str(saved))
    assert produced.read_bytes() == saved.read_bytes()


def test_produce_image_announces_nothing_where_save_as_announces(tmp_path, capsys):
    c = _canvas()
    TWebCanvas.ProduceImage(c, tmp_path / "quiet.png")
    assert capsys.readouterr().err == ""
    c.SaveAs(str(tmp_path / "loud.png"))
    assert "loud.png has been created" in capsys.readouterr().err


def test_a_width_and_a_height_are_the_size_of_the_picture(tmp_path):
    from matplotlib.image import imread

    TWebCanvas.ProduceImage(_canvas(), tmp_path / "sized.png", 320, 180)
    assert imread(str(tmp_path / "sized.png")).shape[:2] == (180, 320)


def test_one_number_is_not_both_and_the_pad_keeps_its_own_size(tmp_path):
    from matplotlib.image import imread

    TWebCanvas.ProduceImage(_canvas(), tmp_path / "own.png", 320, 0)
    assert imread(str(tmp_path / "own.png")).shape[:2] == (172, 296)


def test_a_macro_or_a_page_of_a_book_is_refused_with_what_writes_it(tmp_path):
    c = _canvas()
    with pytest.raises(UnsupportedFeatureError, match="one picture to one file"):
        TWebCanvas.ProduceImage(c, tmp_path / "c.C")
    with pytest.raises(UnsupportedFeatureError, match="a page of a book"):
        TWebCanvas.ProduceImage(c, tmp_path / "book.pdf[")


def test_several_pads_are_the_pages_of_one_pdf(tmp_path, capsys):
    one, two = _canvas("one"), _canvas("two")
    written = tmp_path / "all.pdf"
    assert TWebCanvas.ProduceImages([one, two], written) is True
    assert written.read_bytes()[:5] == b"%PDF-"
    assert f"Image file {written} size {written.stat().st_size} bytes" in capsys.readouterr().err


def test_several_pads_in_a_picture_format_are_numbered_by_their_place(tmp_path, capsys):
    one, two = _canvas("one"), _canvas("two")
    assert TWebCanvas.ProduceImages([one, two], tmp_path / "pad.png") is True
    assert (tmp_path / "pad0.png").read_bytes()[:4] == b"\x89PNG"
    assert (tmp_path / "pad1.png").stat().st_size > 0
    assert not (tmp_path / "pad.png").exists()
    assert "pad1.png" in capsys.readouterr().err


def test_one_pad_named_in_a_picture_format_is_the_file_itself(tmp_path):
    assert TWebCanvas.ProduceImages([_canvas()], tmp_path / "one.svg") is True
    assert (tmp_path / "one.svg").read_text()[:4] == "<?xm"


def test_a_pdf_a_place_is_asked_for_is_a_file_a_page_rather_than_one_book(tmp_path, capsys):
    one, two = _canvas("one"), _canvas("two")
    assert TWebCanvas.ProduceImages([one, two], tmp_path / "page%d.pdf") is True
    assert (tmp_path / "page0.pdf").read_bytes()[:5] == b"%PDF-"
    assert (tmp_path / "page1.pdf").read_bytes()[:5] == b"%PDF-"
    assert not (tmp_path / "page%d.pdf").exists()
    assert "page1.pdf" in capsys.readouterr().err


def test_no_pad_at_all_writes_no_file(tmp_path):
    assert TWebCanvas.ProduceImages([], tmp_path / "none.pdf") is False
    assert not (tmp_path / "none.pdf").exists()


def test_produce_images_refuses_a_name_that_cannot_hold_several_pads(tmp_path):
    one, two = _canvas("one"), _canvas("two")
    with pytest.raises(UnsupportedFeatureError, match="pages of one PDF"):
        output.produce_pages([one, two], tmp_path / "book.ps")
    with pytest.raises(UnsupportedFeatureError, match="a page of a book"):
        output.produce_pages([one, two], tmp_path / "book.pdf[")


def test_a_batch_collects_the_pictures_and_produces_them_at_the_flush(tmp_path, capsys):
    c = _canvas()
    TWebCanvas.BatchImageMode(10)
    assert TWebCanvas.ProduceImage(c, tmp_path / "q0.png") is True
    assert TWebCanvas.ProduceImage(c, tmp_path / "q1.png") is True
    assert [path.name for path in sorted(tmp_path.iterdir())] == []
    assert capsys.readouterr().err == ""
    TWebCanvas.BatchImageMode(0)
    assert [path.name for path in sorted(tmp_path.iterdir())] == ["q0.png", "q1.png"]
    err = capsys.readouterr().err
    assert err.index("q0.png") < err.index("q1.png")


def test_a_full_batch_produces_itself(tmp_path):
    c = _canvas()
    TWebCanvas.SetBatchImageMode(2)
    TWebCanvas.ProduceImage(c, tmp_path / "b0.png")
    TWebCanvas.ProduceImage(c, tmp_path / "b1.png")
    assert (tmp_path / "b0.png").exists() and (tmp_path / "b1.png").exists()
    assert webcanvas.QUEUED == []


def test_a_pdf_is_not_batched_as_the_browser_writes_one(tmp_path):
    c = _canvas()
    TWebCanvas.BatchImageMode(10)
    TWebCanvas.ProduceImage(c, tmp_path / "book.pdf")
    assert (tmp_path / "book.pdf").exists()
    assert webcanvas.QUEUED == []


def test_a_batch_grown_beyond_what_it_holds_keeps_what_it_holds(tmp_path):
    c = _canvas()
    TWebCanvas.BatchImageMode(10)
    TWebCanvas.ProduceImage(c, tmp_path / "held.png")
    TWebCanvas.BatchImageMode(37)
    assert not (tmp_path / "held.png").exists(), "a batch is flushed when it fills, not before"
    assert len(webcanvas.QUEUED) == 1
    TWebCanvas.BatchImageMode(0)
    assert (tmp_path / "held.png").exists()


def test_a_pad_that_is_not_there_is_no_picture_and_no_failure(tmp_path):
    assert TWebCanvas.ProduceImage(None, tmp_path / "none.png") is False
    assert not (tmp_path / "none.png").exists()


def test_the_size_a_batch_was_told_again_is_not_a_flush(tmp_path):
    c = _canvas()
    TWebCanvas.BatchImageMode(5)
    TWebCanvas.BatchImageMode(5)
    TWebCanvas.ProduceImage(c, tmp_path / "kept.png")
    assert not (tmp_path / "kept.png").exists()
    TWebCanvas.BatchImageMode(1)
    assert (tmp_path / "kept.png").exists()


def test_the_batch_size_asked_for_with_no_argument_is_the_one_in_force(tmp_path):
    assert TWebCanvas.BatchImageMode() == 0, "a fresh session produces each picture as asked"
    assert TWebCanvas.SetBatchImageMode(37) == 37
    assert TWebCanvas.BatchImageMode() == 37
    TWebCanvas.ProduceImage(_canvas(), tmp_path / "held.png")
    assert not (tmp_path / "held.png").exists()
    assert TWebCanvas.SetBatchImageMode(0) == 0
    assert TWebCanvas.BatchImageMode() == 0
    assert (tmp_path / "held.png").exists()


def test_flushing_an_empty_batch_writes_nothing(capsys):
    webcanvas.flush_images()
    assert capsys.readouterr().err == ""


def test_the_json_of_a_canvas_is_the_snapshot_root_wraps_it_in():
    c = _canvas()
    snapshot = json.loads(str(TWebCanvas.CreateCanvasJSON(c)))
    #: ROOT's own order, as the 6.40 oracle writes a TCanvasWebSnapshot: a pad's members,
    #: the objects drawn, and then what only a canvas has.
    assert list(snapshot) == ["_typename", "fUniqueID", "fBits", "fObjectID", "fOption",
                              "fKind", "fSnapshot", "fActive", "fReadOnly",
                              "fWithoutPrimitives", "fHasExecs", "fPrimitives", "fScripts",
                              "fHighlightConnect", "fFixedSize"]  # fmt: skip
    assert snapshot["_typename"] == "TCanvasWebSnapshot"
    assert snapshot["fSnapshot"]["_typename"] == "TCanvas"
    assert snapshot["fSnapshot"]["fName"] == "c"
    assert snapshot["fSnapshot"]["fPrimitives"] == {"_typename": "TList", "name": "TList",
                                                     "arr": [], "opt": []}  # fmt: skip
    assert snapshot["fSnapshot"]["fExecs"] is None, "a pad that runs no TExec has none"
    assert snapshot["fSnapshot"]["fNumPaletteColor"] == 0


def test_a_pad_inside_a_canvas_is_a_pad_snapshot():
    c = _canvas()
    c.Divide(2)
    pad = c.cd(1)
    snapshot = json.loads(str(TWebCanvas.CreatePadJSON(pad)))
    assert snapshot["_typename"] == "TPadWebSnapshot"
    assert snapshot["fSnapshot"]["_typename"] == "TPad"
    assert snapshot["fSnapshot"]["fName"] == "c_1"


def test_the_objects_drawn_are_listed_by_class_and_by_name():
    c = _canvas()
    drawn = json.loads(str(TWebCanvas.CreateCanvasJSON(c)))["fPrimitives"]
    assert [entry["fSnapshot"]["_typename"] for entry in drawn] == ["TH1I"]
    assert [entry["fSnapshot"]["fName"] for entry in drawn] == ["h"]
    assert [entry["fSnapshot"]["fTitle"] for entry in drawn] == ["A Gaussian"]
    assert [entry["fKind"] for entry in drawn] == [1], "ROOT's kObject, the kind for an object"


def test_an_object_that_states_no_title_is_listed_with_none():
    class Bare:
        classname = "TBox"

    assert webcanvas._titled(Bare()) == ""
    assert webcanvas._object(Bare(), "")["fSnapshot"] == {"_typename": "TBox", "fUniqueID": 0,
                                                            "fBits": 0, "fName": "",
                                                            "fTitle": ""}  # fmt: skip


def test_a_subpad_a_divide_made_is_a_pad_snapshot_of_its_own():
    c = _canvas()
    c.Divide(2)
    drawn = json.loads(str(TWebCanvas.CreateCanvasJSON(c)))["fPrimitives"]
    pads = [entry for entry in drawn if entry["_typename"] == "TPadWebSnapshot"]
    assert [entry["fKind"] for entry in pads] == [3, 3]
    assert [entry["fSnapshot"]["fName"] for entry in pads] == ["c_1", "c_2"]
    assert list(pads[0]) == ["_typename", "fUniqueID", "fBits", "fObjectID", "fOption",
                             "fKind", "fSnapshot", "fActive", "fReadOnly",
                             "fWithoutPrimitives", "fHasExecs", "fPrimitives"]  # fmt: skip


def test_a_canvas_writes_the_members_it_keeps_in_the_order_root_streams_them():
    c = _canvas()
    pad = json.loads(str(TWebCanvas.CreateCanvasJSON(c)))["fSnapshot"]
    order = list(pad)
    assert order[:3] == ["_typename", "fUniqueID", "fBits"]
    assert order.index("fLineColor") < order.index("fLeftMargin") < order.index("fXlowNDC")
    assert order.index("fModified") < order.index("fPrimitives") < order.index("fName")
    assert order.index("fName") < order.index("fWindowWidth") < order.index("fCw")


def test_a_member_the_table_does_not_know_is_written_after_the_others():
    class Pad:
        classname = "TPad"
        members: ClassVar[dict[str, Any]] = {"fName": "p", "fMine": 3}
        primitives: ClassVar[list[Any]] = []

    assert list(webcanvas._pad(Pad()))[-1] == "fMine"


def test_the_four_compact_levels_lay_the_same_json_out_four_ways():
    c = _canvas()
    plain, indented, joined, tight = (str(TWebCanvas.CreateCanvasJSON(c, level))
                                      for level in (0, 1, 2, 3))  # fmt: skip
    assert plain.startswith('{\n  "_typename" : "TCanvasWebSnapshot",\n')
    assert indented.startswith('{\n"_typename" : "TCanvasWebSnapshot",\n')
    assert joined.startswith('{"_typename" : "TCanvasWebSnapshot","fUniqueID" : 0,')
    assert tight.startswith('{"_typename":"TCanvasWebSnapshot","fUniqueID":0,')
    assert json.loads(tight) == json.loads(plain)


def test_a_flag_above_the_layouts_keeps_the_layout_below_it():
    c = _canvas()
    assert str(TWebCanvas.CreateCanvasJSON(c, 100)) == str(TWebCanvas.CreateCanvasJSON(c))
    assert str(TWebCanvas.CreateCanvasJSON(c, 8)) == str(TWebCanvas.CreateCanvasJSON(c, 3))


def test_an_empty_object_is_two_braces_and_a_number_is_root_spelling():
    layout = webcanvas.LAYOUTS[0]
    assert webcanvas._written({}, layout, 0) == "{}"
    assert webcanvas._written(0.1, layout, 0) == "0.1"
    assert webcanvas._written(True, layout, 0) == "true"
    assert webcanvas._written(7, layout, 0) == "7"
    assert webcanvas._written(None, layout, 0) == "null"
    assert webcanvas._written([], layout, 0) == "[]"


def test_the_json_is_stored_and_given_back(tmp_path):
    c = _canvas()
    written = tmp_path / "c.json"
    length = TWebCanvas.StoreCanvasJSON(c, written)
    assert length == written.stat().st_size == len(str(TWebCanvas.CreateCanvasJSON(c)))
    given = TWebCanvas.ProduceJSON(c, tmp_path / "pad.json")
    assert str(given) == str(TWebCanvas.CreatePadJSON(c))


def test_a_browser_would_be_told_which_javascript_and_classes_to_load():
    assert TWebCanvas.IsCustomScripts() is False
    TWebCanvas.SetCustomScripts("modules:tutorials_webcanv/triangle.mjs")
    assert TWebCanvas.IsCustomScripts() is True
    assert TWebCanvas.GetCustomScripts() == "modules:tutorials_webcanv/triangle.mjs"
    TWebCanvas.AddCustomClass("TTriangle")
    TWebCanvas.AddCustomClass("TTriangle")
    assert webcanvas.CUSTOM_CLASSES == ["TTriangle"]
    assert TWebCanvas.IsCustomClass("TTriangle") is True
    assert TWebCanvas.IsCustomClass("TH1I") is False
    assert TWebCanvas.IsCustomClass("") is False


def test_a_derived_class_is_one_the_browser_paints_its_children_of():
    TWebCanvas.AddCustomClass("TShape", True)
    assert TWebCanvas.IsCustomClass("TShape") is False
    assert TWebCanvas.IsCustomClass("TShapeBox") is True
    assert TWebCanvas.IsCustomClass("TBox") is False


def test_a_class_is_asked_for_its_name_as_a_member_of_the_namespace_is():
    class Named:
        def GetName(self) -> str:
            return "TNamed"

    TWebCanvas.AddCustomClass("TNamed")
    assert TWebCanvas.IsCustomClass(Named()) is True
    assert TWebCanvas.IsCustomClass(object()) is False


def test_a_font_is_loaded_from_a_file_and_the_text_then_drawn_in_it(tmp_path, capsys):
    face = font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans"))
    code = TWebCanvas.AddFont("UserSans", face)
    assert code == 232, "ROOT's own TrueType ids end at 22x, so the first loaded one is 232"
    assert TWebCanvas.AddFont("UserSans", face) == code
    assert TWebCanvas.AddFont("UserBold", face) == 242
    assert TWebCanvas.AddFont("UserItalic", face, 3) == 253
    assert capsys.readouterr().err == ""

    from xrdroot.canvas import fonts

    assert fonts.face(code) == face
    assert fonts.face(242) == face and fonts.face(0) != face


def test_a_font_file_that_is_not_there_is_root_s_error(tmp_path, capsys):
    missing = tmp_path / "nosuch.ttf"
    assert TWebCanvas.AddFont("NoSuchFont", missing) == -1
    err = capsys.readouterr().err
    assert f"Error in <TWebCanvas::AddFont>: Not possible to read font file {missing}" in err
    empty = tmp_path / "empty.ttf"
    empty.write_bytes(b"")
    assert TWebCanvas.AddFont("EmptyFont", empty) == -1
    assert f"Not possible to read font file {empty}" in capsys.readouterr().err


def test_a_file_a_browser_cannot_be_given_a_font_in_is_refused_as_root_refuses_it(tmp_path,
                                                                                  capsys):
    other = tmp_path / "font.otf"
    other.write_bytes(b"OTTO")
    assert TWebCanvas.AddFont("OtherFont", other) == -1
    assert ("Error in <TWebCanvas::AddFont>: Unsupported font file extension otf"
            in capsys.readouterr().err)  # fmt: skip
    assert webcanvas.FONT_IDS == {}, "a font that was not read takes no id"


def _faces(monkeypatch, *faces: tuple[str, str, str, Any]) -> None:
    """The fonts installed, whatever this machine has: each one's file, family, style, weight."""
    monkeypatch.setattr(
        font_manager.fontManager, "ttflist",
        [font_manager.FontEntry(fname=file, name=name, style=style, weight=weight)
         for file, name, style, weight in faces],
    )  # fmt: skip


def test_a_font_root_ships_is_the_same_face_installed_here(tmp_path, monkeypatch, capsys):
    """ROOT's ``fonts/trebucbi.ttf`` is Trebuchet's bold italic, which a Mac has by another
    name; no other style of it will do, nor a collection a browser could not be given."""
    monkeypatch.setenv("ROOTSYS", str(tmp_path))
    face = font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans"))
    _faces(
        monkeypatch,
        ("/a/Trebuchet MS.ttf", "Trebuchet MS", "normal", 400),
        ("/a/Trebuchet MS Bold.ttf", "Trebuchet MS", "normal", 700),
        ("/a/Trebuchet.ttc", "Trebuchet MS", "italic", 700),
        (face, "Trebuchet MS", "italic", "bold"),
    )
    assert TWebCanvas.AddFont("Bold", tmp_path / "fonts" / "trebucbi.ttf") == 232
    assert capsys.readouterr().err == ""

    from xrdroot.canvas import fonts

    assert fonts.face(232) == face


def test_a_font_root_ships_that_is_not_installed_is_still_root_s_error(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("ROOTSYS", str(tmp_path))
    _faces(monkeypatch, ("/a/Trebuchet MS.ttf", "Trebuchet MS", "normal", 400))
    italic = tmp_path / "fonts" / "trebucit.ttf"
    assert TWebCanvas.AddFont("Italic", italic) == -1
    assert f"Not possible to read font file {italic}" in capsys.readouterr().err


def test_only_root_s_own_font_directory_is_looked_for_elsewhere(tmp_path, monkeypatch, capsys):
    """A macro's own ``trebuc.ttf`` that is missing is missing, and a file that ROOT's
    directory does have is that file."""
    monkeypatch.setenv("ROOTSYS", str(tmp_path / "root"))
    face = font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans"))
    _faces(monkeypatch, (face, "Trebuchet MS", "normal", 400))
    assert TWebCanvas.AddFont("Mine", tmp_path / "trebuc.ttf") == -1
    assert f"Not possible to read font file {tmp_path / 'trebuc.ttf'}" in capsys.readouterr().err

    shipped = tmp_path / "root" / "fonts" / "trebuc.ttf"
    shipped.parent.mkdir(parents=True)
    shipped.write_bytes(Path(face).read_bytes())
    assert TWebCanvas.AddFont("Root", shipped) == 232

    from xrdroot.canvas import fonts

    assert fonts.face(232) == str(shipped)


def test_a_font_named_with_a_tilde_is_read_from_the_home_directory(tmp_path, monkeypatch):
    face = font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans"))
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / "home.ttf").write_bytes(Path(face).read_bytes())
    assert TWebCanvas.AddFont("HomeSans", "~/home.ttf") == 232


def test_a_precision_root_cannot_give_a_font_id_at_is_refused_in_a_sentence(tmp_path):
    face = font_manager.findfont(font_manager.FontProperties(family="DejaVu Sans"))
    with pytest.raises(UnsupportedFeatureError, match="bare font index rather than a font id"):
        TWebCanvas.AddFont("UserPlain", face, 0)
    assert TWebCanvas.AddFont("UserPlain", face, 3) == 233
    assert webcanvas.FONT_IDS == {"UserPlain": 23}


def test_the_pictures_of_a_text_drawn_in_a_loaded_font_differ_from_its_default():
    from xrdroot.pyroot import TLatex

    face = font_manager.findfont(font_manager.FontProperties(family="DejaVu Serif"))
    code = TWebCanvas.AddFont("UserSerif", face)
    pads = []
    for font in (42, code):
        c = _canvas(f"font{font}")
        c.Clear()
        text = TLatex(0.1, 0.5, "Custom font from a TrueType file")
        text.SetTextFont(font)
        text.SetTextSize(0.1)
        text.Draw()
        pads.append(output.png_bytes(c))
    assert pads[0] != pads[1]


def test_a_canvas_written_with_read_only_set_says_so_and_started_writable():
    c = _canvas()
    assert json.loads(str(TWebCanvas.CreateCanvasJSON(c)))["fReadOnly"] is False
    TWebCanvas.SetReadOnly()
    assert TWebCanvas.IsReadOnly() is True
    assert json.loads(str(TWebCanvas.CreateCanvasJSON(c)))["fReadOnly"] is True
    TWebCanvas.SetReadOnly(False)
    assert TWebCanvas.IsReadOnly() is False


def test_custom_scripts_are_in_the_snapshot_a_browser_would_be_given():
    TWebCanvas.SetCustomScripts("modules:mine/triangle.mjs")
    snapshot = json.loads(str(TWebCanvas.CreateCanvasJSON(_canvas())))
    assert snapshot["fScripts"] == "modules:mine/triangle.mjs"


@pytest.mark.parametrize("ask", [
    lambda: TWebCanvas(),
    lambda: TWebCanvas(_canvas(), "canvas", 0, 0, 300, 200),
    lambda: TWebCanvas.CreateWebWindow(),
    lambda: TWebCanvas.ShowWebWindow("--web=chrome"),
    lambda: TWebCanvas.NewCanvas(_canvas(), "c", 0, 0, 300, 200),
])  # fmt: skip
def test_asking_for_the_browser_window_is_refused_with_what_to_do_instead(ask):
    with pytest.raises(UnsupportedFeatureError) as raised:
        ask()
    said = str(raised.value)
    assert said.startswith("TWebCanvas cannot open an interactive web window")
    assert "TWebCanvas::ProduceImage" in said and said.endswith("StoreCanvasJSON.")


def test_a_web_canvas_is_a_canvas_until_its_window_is_asked_for(tmp_path):
    """As ``webwindow.cxx`` makes one: ROOT's batch mode draws it and shows nobody."""
    import xrdroot.pyroot as ROOT

    canvas = TWebCanvas.CreateWebCanvas("web", "Example of web canvas")
    assert isinstance(canvas, ROOT.TCanvas)
    assert (canvas.GetName(), canvas.GetTitle()) == ("web", "Example of web canvas")
    assert (canvas.GetWindowWidth(), canvas.GetWindowHeight()) == (1200, 800)
    canvas.Add(ROOT.TH1I("web_h", "", 4, 0, 1))
    canvas.Update()
    canvas.SaveAs(str(tmp_path / "web.png"))
    assert (tmp_path / "web.png").stat().st_size > 0


def test_the_namespace_has_the_class_a_macro_names():
    import xrdroot.pyroot as ROOT

    assert ROOT.TWebCanvas is TWebCanvas


def test_a_path_is_only_numbered_before_its_suffix(tmp_path):
    assert webcanvas._numbered(str(tmp_path / "pad.png"), 2) == str(tmp_path / "pad2.png")
    assert Path(webcanvas._numbered(str(tmp_path / "pad"), 0)) == tmp_path / "pad0"


def test_a_place_a_path_asks_for_in_itself_is_where_the_number_goes(tmp_path):
    assert webcanvas._numbered(str(tmp_path / "pad_%d.png"), 2) == str(tmp_path / "pad_2.png")
    assert webcanvas._numbered("pad_%03d.png", 7) == "pad_007.png"
