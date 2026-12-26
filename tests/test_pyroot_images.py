"""``TASImage``: pictures read, made, worked on, drawn and written, as ROOT 6.40.04 did it.

``data/pictures.C`` takes a picture through everything ``TASImage`` does here; what ROOT printed
is in ``data/pictures.txt``, then a checksum of the pixels of each picture it wrote, and what it
complained of is in ``data/pictures.err``.
"""

from __future__ import annotations

import zlib
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from PIL import Image

import xrdroot.pyroot as ROOT
from pyrootsupport import expect
from xrdroot.errors import UnsupportedFeatureError
from xrdroot.pycint import run
from xrdroot.pyroot.core.wrapping import wrap
from xrdroot.pyroot.graphics import pads
from xrdroot.pyroot.graphics.postscript import OPEN

DATA = Path(__file__).parent / "data"


@pytest.fixture(autouse=True)
def _a_session_of_its_own(tmp_path: Path, monkeypatch: Any) -> Any:
    """Each test in a directory of its own, with no pad to draw in."""
    monkeypatch.chdir(tmp_path)
    before = pads.current()
    pads.set_current(None)
    yield
    pads.set_current(before)


def flag(width: int = 6, height: int = 4) -> Any:
    """A picture, red on the left half and green on the right, its first pixel blue."""
    made = ROOT.TASImage(width, height)
    made.FillRectangle("#ff0000", 0, 0, width // 2, height)
    made.FillRectangle("#00ff00", width // 2, 0, width, height)
    made.PutPixel(0, 0, "#0000ff")
    return made


def _sum(path: Path) -> str:
    with Image.open(path) as written:
        return f"{zlib.crc32(written.convert('RGBA').tobytes()):08x}"


def test_a_picture_goes_through_everything_as_it_does_in_root(capsys: Any) -> None:
    run(DATA / "pictures.C")
    printed = capsys.readouterr()
    sums = [f"{path.name} {_sum(path)}" for path in sorted(Path().glob("s*.png"))]
    assert printed.out.splitlines() + sums == (DATA / "pictures.txt").read_text().splitlines()
    assert printed.err == (DATA / "pictures.err").read_text()


@pytest.mark.parametrize("ending", ["png", "xpm", "gif", "bmp", "tiff", "jpg"])
def test_a_picture_is_written_as_its_name_says_and_read_by_what_is_in_it(ending: str) -> None:
    flag(16, 16).WriteImage(f"flag.{ending}")
    Path(f"flag.{ending}").rename("flag")
    again = ROOT.TImage.Open("flag")
    expect((again.GetName(), "flag."), (again.IsValid(), True),
           ((again.GetWidth(), again.GetHeight()), (16, 16)))  # fmt: skip
    # a JPEG is ROOT's at its poorest, and an XPM has no more colours than it has letters for
    off = {"jpg": 40, "xpm": 7, "tiff": 1}.get(ending, 0)
    assert abs(again.rgba[8, 12].astype(int) - [0, 255, 0, 255]).max() <= off


def test_a_name_with_no_ending_is_written_as_the_type_given() -> None:
    flag().WriteImage("flag", ROOT.TASImage.kPng)
    assert Path("flag").read_bytes()[1:4] == b"PNG"


def test_a_name_ending_in_gif_plus_adds_a_frame_to_the_animation(capsys: Any) -> None:
    flag().WriteImage("flags.gif+20")
    flag().WriteImage("flags.gif+20")
    flag().WriteImage("flags.gif+for ever")
    assert "gif suffix for ever not yet supported" in capsys.readouterr().err
    with Image.open("flags.gif") as flags:
        assert flags.n_frames == 2


def test_kinds_of_file_that_are_not_written_or_read_are_refused() -> None:
    with pytest.raises(UnsupportedFeatureError, match="Writing a picture as TGA"):
        flag().WriteImage("flag.tga")
    with pytest.raises(UnsupportedFeatureError, match="one picture of a file of several"):
        ROOT.TImage.Open("flag.gif.2")


def test_a_page_is_no_picture_without_ghostscript_and_refused_with_it(
    monkeypatch: Any, capsys: Any
) -> None:
    found: list[str | None] = [None, "/usr/bin/gs"]
    monkeypatch.setattr("shutil.which", lambda name: found.pop(0))
    assert not ROOT.TImage.Open("page.eps").IsValid()
    assert capsys.readouterr().err == (
        "Warning in <TASPluginGS::File2ASImage>: GhostScript is not available\n")
    with pytest.raises(UnsupportedFeatureError, match="Drawing the page"):
        ROOT.TImage.Open("page.pdf")


def test_what_root_does_with_a_picture_and_this_does_not_is_refused_by_name() -> None:
    with pytest.raises(UnsupportedFeatureError, match="TASImage::FloodFill"):
        flag().FloodFill(1, 1, "#000000")
    with pytest.raises(AttributeError):
        flag().Nothing  # noqa: B018


def test_the_array_of_pixels_is_the_pictures_own_and_the_other_a_copy() -> None:
    made = flag()
    pixels, copy = made.GetArgbArray(), made.GetRgbaArray()
    expect((hex(pixels[0]), "0xff0000ff"), (hex(copy[0]), "0xffff"))
    pixels[1], copy[2] = 0x80112233, 0
    made.PutPixel(2, 0, "#445566")
    expect((made.rgba[0, 1].tolist(), [0x11, 0x22, 0x33, 0x80]), (hex(pixels[2]), "0xff445566"),
           (made.GetArgbArray() is pixels, True))  # fmt: skip


def test_a_picture_is_made_of_numbers_by_a_name_and_by_open() -> None:
    for made in (ROOT.TASImage("n", [0, 1, 2, 3], 2), ROOT.TImage.Open("n", [0, 1, 2, 3], 2, 2)):
        expect((made.GetName(), "n"), ((made.GetWidth(), made.GetHeight()), (2, 2)),
               (made.GetVecArray().tolist(), [0, 1, 2, 3]))  # fmt: skip


def test_how_a_picture_is_drawn_is_kept_with_it() -> None:
    made = flag()
    made.SetImageQuality(ROOT.TAttImage.kImgBest)
    made.SetImageCompression(300)
    made.SetConstRatio(False)
    made.SetEditable()
    expect((made.GetImageQuality(), 3), (made.GetImageCompression(), 100),
           (made.GetConstRatio(), False), (made.IsEditable(), True),
           (ROOT.TASImage(ROOT.TASImage()).IsValid(), False))  # fmt: skip


def test_the_quality_asked_for_is_the_one_a_picture_is_resized_at() -> None:
    sizes = []
    for quality in (ROOT.TAttImage.kImgDefault, ROOT.TAttImage.kImgGood):
        made = flag(20, 20)
        made.SetImageQuality(quality)
        made.Scale(33, 27)
        sizes.append(made.rgba)
    assert (sizes[0] == sizes[1]).all()


def test_a_merge_with_nothing_and_a_grey_twice_over_change_nothing() -> None:
    made = flag()
    before = made.rgba.copy()
    made.Merge(None)
    made.Gray(False)
    assert (made.rgba == before).all()
    made.Gray()
    grey = made.rgba.copy()
    made.Gray()
    expect(((made.rgba == grey).all(), True), (made.IsGray(), True))
    made.Gray(False)
    made.Gray()
    assert (made.rgba == grey).all()


def test_what_is_made_on_nothing_has_a_size_of_its_own() -> None:
    made = [ROOT.TASImage() for _ in range(4)]
    made[0].HSV(0, 360, 10)
    made[1].Vectorize()
    made[2].Gradient()
    made[3].DrawRectangle(5, 5, 0, 0, "#123456")
    assert [(each.GetWidth(), each.GetHeight()) for each in made] == [
        (20, 20), (100, 100), (20, 20), (20, 20)]  # fmt: skip


def test_a_bevel_of_see_through_colours_is_filled_with_one() -> None:
    made = ROOT.TASImage()
    made.Bevel(0, 0, 30, 30, "#80ffffff", "#80000000")
    assert made.rgba[15, 15, 3] < 255


def test_the_palette_is_shown_for_numbers_and_makes_numbers_of_a_picture() -> None:
    nothing = ROOT.TASImage()
    nothing.SetPaletteEnabled()
    made = flag()
    made.SetPaletteEnabled(False)
    expect((nothing.IsPaletteEnabled(), False), (made.GetVecArray(), None))
    made.SetPaletteEnabled()
    expect((made.IsPaletteEnabled(), True), (len(made.GetVecArray()), 24))
    canvas = ROOT.TCanvas("c", "c", 200, 200)
    made.SetPaletteEnabled()
    assert canvas.GetRange() == (-0.125, -0.125, 1.125, 1.125)


def test_a_palette_set_on_a_picture_not_of_numbers_waits_for_numbers() -> None:
    made = flag()
    before = made.rgba.copy()
    made.SetPalette(ROOT.gWebImagePalette)
    expect(((made.rgba == before).all(), True), (made.GetPalette().fNumPoints, 216))


def test_a_picture_is_drawn_in_the_current_pad_whose_units_become_its_own() -> None:
    canvas = ROOT.TCanvas("c", "c", 300, 200)
    canvas.Range(-5, -5, 5, 5)
    made = flag()
    made.Draw()
    made.Draw("X")
    expect(((canvas.GetX1(), canvas.GetX2()), (-0.125, 1.125)),
           (made.GetConstRatio(), False),
           (canvas.GetListOfPrimitives().GetSize(), 4))  # fmt: skip


def test_a_picture_is_drawn_in_a_canvas_of_its_size_where_there_is_none() -> None:
    made = flag(100, 80)
    made.SetName("flag.png")
    made.Draw()
    canvas = ROOT.gPad.GetCanvas()
    expect((canvas.GetName(), "flagpng"), (canvas.GetTitle(), "flagpng (100 x 80)"),
           ((canvas.GetWw(), canvas.GetWh()), (100, 80)))  # fmt: skip
    flag().Draw("N")
    assert ROOT.gPad.GetCanvas() is not canvas


def test_the_option_z_draws_the_palette_of_a_pictures_own_colours() -> None:
    made, tiled = flag(), flag()
    made.Draw("Z")
    tiled.Draw("T1,2")
    expect((made.IsPaletteEnabled(), True), (tiled.IsPaletteEnabled(), False))
    ROOT.gPad.SaveAs("z.png")
    assert Path("z.png").exists()


def test_a_pad_is_made_a_picture_where_it_is_in_its_canvas() -> None:
    canvas = ROOT.TCanvas("c", "c", 204, 128)
    canvas.Divide(2, 1)
    pad = canvas.cd(2)
    pad.SetFillColor(5)
    whole, part = ROOT.TASImage(), ROOT.TImage.Create()
    whole.FromPad(canvas)
    part.FromPad(pad)
    size = canvas.GetWw(), canvas.GetWh()
    expect((whole.GetName(), "c"), ((whole.GetWidth(), whole.GetHeight()), size),
           ((part.GetWidth(), part.GetHeight()), (pad.UtoAbsPixel(1), pad.VtoAbsPixel(0))),
           (part.rgba[0, 0].tolist(), [255, 255, 0, 255]),  # the pad's colour, as far as it goes
           (whole.rgba[0, 0].tolist(), [255, 255, 255, 255]))  # fmt: skip


def test_a_dump_takes_each_pad_painted_and_is_written_when_it_is_closed() -> None:
    ROOT.TCanvas("c", "c", 204, 128).cd()
    dump, kept = ROOT.TImageDump("pad.png"), ROOT.TImageDump("no.png", 114)
    unnamed = ROOT.TImageDump()
    ROOT.gPad.Paint()
    expect((dump.GetImage().GetWidth(), ROOT.gPad.GetWw()), (kept.GetType(), 114))
    for each in (dump, kept, unnamed):
        each.Close()
        each.Close()
    expect((ROOT.TImage.Open("pad.png").GetWidth(), ROOT.gPad.GetWw()),
           (Path("no.png").exists(), False),
           ([each for each in OPEN if each in (dump, kept, unnamed)], []))  # fmt: skip


def test_a_dump_among_other_devices_takes_the_pad_and_they_do_not() -> None:
    ROOT.TCanvas("c", "c", 204, 128).cd()
    page, dump = ROOT.TPostScript("page.ps"), ROOT.TImageDump("pad.png", 114)
    ROOT.gPad.Paint()
    assert dump.GetImage().IsValid()
    dump.Close()
    page.Close()


def test_text_is_written_from_the_file_of_a_font_there_is(monkeypatch: Any, capsys: Any) -> None:
    from pycanvas.fonts import face

    def inked(*args: Any) -> int:
        made = ROOT.TASImage(120, 40)
        made.FillRectangle("#ffffff", 0, 0, 120, 40)
        made.DrawText(*args)
        return int((made.rgba[..., 0] < 128).sum())

    ours = inked(4, 4, "Text", 20, "#000000", "arial.ttf")
    monkeypatch.delenv("ROOTSYS", raising=False)
    expect((ours > 50, True), (inked(4, 4, "Text", 20, None, face(42)), ours),
           (inked(4, 4, "Text", 20, "#000000", "nothing.ttf"), 0))  # fmt: skip
    assert capsys.readouterr().err == (
        "Warning in <TASImage::DrawText>: cannot find a font nothing.ttf\n")
    fonts = Path("fonts")
    fonts.mkdir()
    (fonts / "own.ttf").write_bytes(Path(str(face(42))).read_bytes())
    monkeypatch.setenv("ROOTSYS", str(Path.cwd()))
    expect((inked(4, 4, "Text", 20, "#000000", "own.ttf"), ours))
    ROOT.TASImage().DrawText(1, 1, "Text")
    assert "Warning in <TASImage::DrawText>: no image" in capsys.readouterr().err
    with pytest.raises(UnsupportedFeatureError, match="at an angle"):
        inked(4, 4, "Text", 20, "#000000", "arial.ttf", 0, None, 30.0)


def test_text_is_cut_off_at_the_edges_of_the_current_pad() -> None:
    ROOT.TCanvas("c", "c", 54, 128).cd()
    made = ROOT.TASImage(200, 40)
    made.FillRectangle("#ffffff", 0, 0, 200, 40)
    made.DrawText(0, 4, "A long line", 20, "#000000", "arial.ttf")
    assert np.argwhere(made.rgba[..., 0] < 255)[:, 1].max() <= ROOT.gPad.GetWw()


def test_drawing_on_nothing_is_complained_of_and_a_point_is_no_line(capsys: Any) -> None:
    nothing, made = ROOT.TASImage(), flag()
    nothing.BeginPaint()
    nothing.EndPaint()
    nothing.PutPixel(1, 1)
    nothing.DrawLine(0, 0, 2, 2)
    before = made.rgba.copy()
    made.DrawLine(2, 2, 2, 2)
    assert (made.rgba == before).all()
    assert [line.split(">")[0] for line in capsys.readouterr().err.splitlines()] == [
        f"Warning in <TASImage::{name}" for name in ("EndPaint", "PutPixel", "DrawLineInternal")]


@pytest.mark.parametrize("shade", ["#FFFF0000", "#C0FF0000", "#7FFF0000"])
def test_a_filled_circle_stays_inside_its_radius(shade: str) -> None:
    made = ROOT.TASImage(64, 64)
    before = made.rgba.copy()
    made.DrawCircle(32, 32, 16, shade, -1)
    corners = ((0, 0), (0, 63), (63, 0), (63, 63))
    assert all((made.rgba[row, column] == before[row, column]).all() for row, column in corners)
    assert (made.rgba[32, 32] != before[32, 32]).any()


def test_an_outlined_circle_leaves_its_centre_and_corners_alone() -> None:
    made = ROOT.TASImage(64, 64)
    before = made.rgba.copy()
    made.DrawCircle(32, 32, 16, "#00ff00", 0)
    assert (made.rgba[32, 32] == before[32, 32]).all()
    assert (made.rgba[32, 48] != before[32, 48]).any()
    assert (made.rgba[0, 0] == before[0, 0]).all()


def test_drawing_a_circle_on_nothing_complains_there_is_no_image(capsys: Any) -> None:
    ROOT.TASImage().DrawCircle(2, 2, 1, "#000000", -1)
    assert "Warning in <TASImage::DrawCircle>: no image" in capsys.readouterr().err


def test_a_picture_read_from_a_file_is_one_to_work_on() -> None:
    from xrdroot.image import Image as Kept

    flag().WriteImage("flag.png")
    png = Path("flag.png").read_bytes()
    made = wrap(Kept("TASImage", {"fName": "flag", "fTitle": "", "png": png}))
    palette = ROOT.gHistImagePalette._dict()
    counted = wrap(Kept("TASImage", {"fName": "n", "fTitle": "", "palette": palette,
                                     "values": np.array([[2.0, 3.0], [0.0, 1.0]])}))  # fmt: skip
    expect((made.GetName(), "flag"), (made.rgba[0, 0].tolist(), [0, 0, 255, 255]),
           (ROOT.TASImage(made).IsValid(), True),
           (counted.GetVecArray().tolist(), [0.0, 1.0, 2.0, 3.0]),  # the bottom row first
           (counted.rgba[1, 0].tolist(), [242, 242, 242, 255]))  # fmt: skip


def test_a_palette_is_made_of_the_colours_numbered_and_no_more_than_asked_for() -> None:
    palette, unknown = ROOT.TImagePalette(2, [2, 3, 4]), ROOT.TImagePalette(1, [98765])
    expect((palette.fNumPoints, 2), (palette.GetRootColors(), [2, 3]),
           (unknown.fColorAlpha.tolist(), [0]))  # fmt: skip
