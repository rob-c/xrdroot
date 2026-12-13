"""``TGraphTime``: a list of objects a step, drawn in turn, written and read back as ROOT does."""

from __future__ import annotations

import pytest

import xrdroot
import xrdroot.pyroot as ROOT
from xrdroot.cli.diff import Tolerance, compare
from xrdroot.pyroot.graphics import pads


@pytest.fixture(autouse=True)
def _no_canvas():
    """Each test starts with no canvas, and leaves none."""
    pads.CANVASES.clear()
    pads.set_current(None)
    yield
    pads.CANVASES.clear()
    pads.set_current(None)


def _moving(steps: int = 3) -> object:
    """A graph of two steps of three: a marker that moves, and a label on the first."""
    made = ROOT.TGraphTime(steps, -10.0, -10.0, 10.0, 10.0)
    made.SetTitle("moving;X;Y")
    made.Add(ROOT.TMarker(1.0, 2.0, 20), 0)
    made.Add(ROOT.TPaveLabel(0.9, 0.92, 0.98, 0.97, "1", "brNDC"), 0)
    made.Add(ROOT.TMarker(3.0, 4.0, 20), 2, "same")
    return made


def test_an_object_goes_in_the_step_it_is_added_to_and_nowhere_else():
    made = _moving()
    assert made.Add(ROOT.TMarker(), 3) == -1 and made.Add(ROOT.TMarker(), -1) == -1
    assert made.Add(ROOT.TMarker(), 1) == 1
    steps = made.GetSteps()
    assert [steps.At(step).GetSize() for step in range(3)] == [2, 1, 1]
    link = steps.At(2).FirstLink()
    assert link.GetOption() == link.GetAddOption() == "same"
    assert steps.At(0).FirstLink().GetAddOption() == ""


def test_a_graph_of_no_steps_is_given_a_hundred_and_says_so(capsys):
    assert ROOT.TGraphTime(0, 0.0, 0.0, 1.0, 1.0).GetNsteps() == 100
    assert "Number of steps 0 changed to 100" in capsys.readouterr().err


def test_drawing_leaves_the_last_step_in_a_canvas_of_its_own():
    made = _moving()
    made.Draw()
    pad = pads.current()
    frame, marker = (obj for obj, _ in pad.primitives)
    assert frame.GetName() == "frame" and frame.GetTitle() == "moving"
    assert marker.GetX() == 3.0 and pad.primitives[1][1] == "same"
    assert (pad.GetFillColor(), pad.GetFrameFillColor(), pad.GetGridx()) == (41, 19, 1)


def test_drawing_a_graph_with_nothing_in_it_leaves_the_pad_as_it_was():
    canvas = ROOT.TCanvas("c", "c")
    ROOT.TLine(0.0, 0.0, 1.0, 1.0).Draw()
    ROOT.TGraphTime().Draw()
    ROOT.TGraphTime(2, 0.0, 0.0, 1.0, 1.0).Draw()
    assert len(canvas.primitives) == 1


def test_an_animation_shows_the_next_step_each_time_its_timer_fires():
    made = _moving()
    assert made.HandleTimer() is True and pads.current() is None
    made.SetSleepTime(5)
    made.Animate()
    seen = []
    for _ in range(4):
        made.HandleTimer()
        seen.append([obj.GetX() for obj, _ in pads.current().primitives
                     if obj.ClassName() == "TMarker"])  # fmt: skip
    assert seen == [[1.0], [1.0], [3.0], [1.0]]  # the empty step leaves the one before it
    made.Animate(False)
    made.HandleTimer()
    assert pads.current().primitives[1][0].GetX() == 1.0


def test_painting_a_graph_of_objects_says_to_draw_it(capsys):
    _moving().Paint()
    assert "Not implemented, use Draw() instead" in capsys.readouterr().err


def test_a_written_graph_reads_back_as_the_objects_and_options_it_held(tmp_path):
    path = str(tmp_path / "g.root")
    made = _moving()
    made.Draw()
    out = ROOT.TFile.Open(path, "recreate")
    out.WriteObject(made, "g")
    out.Close()
    read = ROOT.TFile.Open(path).Get("g")
    assert (read.GetNsteps(), read.GetTitle(), read.GetFrame()) == (
        3, "moving;X;Y", (-10.0, -10.0, 10.0, 10.0))  # fmt: skip
    first, last = read.GetSteps().At(0), read.GetSteps().At(2)
    assert first.At(0).GetX() == 1.0 and first.At(1).GetLabel() == "1"
    assert read.GetSteps().At(1) is None and last.FirstLink().GetOption() == "same"
    read.Draw()
    assert pads.current().primitives[0][0].GetName() == "frame"


def test_a_painted_label_is_written_with_the_corners_root_works_out(tmp_path):
    """ROOT turns a pave's fractions into the pad's units as it paints it, with margins of
    single precision: these are the numbers in the file ROOT 6.40.04 writes."""
    path = str(tmp_path / "g.root")
    made = _moving()
    made.Draw()
    out = ROOT.TFile.Open(path, "recreate")
    out.WriteObject(made, "g")
    out.Close()
    with xrdroot.open_root(path) as held:
        marker, label = held["g"]["fSteps"][0]
    assert marker.members["TObject"]["fBits"] & 8  # kMustCleanup, which a pad sets
    pave = label.members["TPave"]
    assert pave["fInit"] == 1
    assert pave["TBox"]["fX1"] == pytest.approx(10.00000014901162, abs=1e-14)
    assert pave["TBox"]["fY2"] == pytest.approx(11.750000175088653, abs=1e-14)


def test_a_graph_never_drawn_is_written_with_its_labels_unpainted(tmp_path):
    path = str(tmp_path / "g.root")
    out = ROOT.TFile.Open(path, "recreate")
    out.WriteObject(_moving(), "g")
    out.WriteObject(ROOT.TGraphTime(), "none")
    out.Close()
    with xrdroot.open_root(path) as held:
        pave = held["g"]["fSteps"][0][1].members["TPave"]
        assert held["none"]["fFrame"] is None
    assert pave["fInit"] == 0 and pave["TBox"]["fX1"] == 0.9


def test_a_step_may_hold_an_object_that_is_not_a_drawing_class(tmp_path):
    path = str(tmp_path / "g.root")
    made = ROOT.TGraphTime(1, 0.0, 0.0, 1.0, 1.0)
    made.Add(ROOT.TNamed("n", "t"), 0)
    out = ROOT.TFile.Open(path, "recreate")
    out.WriteObject(made, "g")
    out.Close()
    assert ROOT.TFile.Open(path).Get("g").GetSteps().At(0).At(0).GetName() == "n"


def test_two_drawn_things_are_the_same_when_their_members_are():
    """Apart from a pad there is no picture to compare, so ``xrdroot diff`` goes by members."""
    from xrdroot.canvas import Primitive

    marker = Primitive("TMarker", {"fX": 1.0})
    said = [
        list(compare(marker, other, Tolerance()))
        for other in (Primitive("TMarker", {"fX": 1.0}), Primitive("TMarker", {"fX": 2.0}),
                      Primitive("TText", {"fX": 1.0}))
    ]  # fmt: skip
    assert said[0] == []
    assert "fX" in said[1][0] and said[2] == ["the objects: a TMarker and a TText"]


def _frames(path):
    """Each frame's colour at the middle and how long it is shown, and the file's loop."""
    image = pytest.importorskip("PIL.Image")
    with image.open(path) as gif:
        found = []
        for at in range(gif.n_frames):
            gif.seek(at)
            middle = gif.convert("RGB").getpixel((gif.width // 2, gif.height // 2))
            found.append((middle, gif.info.get("duration", 0)))
        return found, gif.info.get("loop")


def _filled(colour):
    canvas = ROOT.TCanvas("c", "c", 60, 60)
    canvas.SetFillColor(colour)
    return canvas


@pytest.mark.parametrize(
    ("ending", "shown", "loop"),
    [("", 0, None), ("10", 100, None), ("+", 0, 0), ("+20", 200, 20), ("+10++", 100, 0),
     ("10++3", 100, 3)],
)  # fmt: skip
def test_each_ending_of_a_gif_adds_a_frame_shown_as_root_shows_it(
    ending, shown, loop, tmp_path, capsys
):
    name = str(tmp_path / "a.gif")
    _filled(ROOT.kRed).Print(f"{name}+")
    _filled(ROOT.kGreen).Print(f"{name}+{ending}")
    frames, again = _frames(name)
    assert frames == [((255, 0, 0), 0), ((0, 255, 0), shown)]
    assert again == loop
    assert capsys.readouterr().err == ""  # ROOT announces no frame


def test_a_frame_is_added_to_a_gif_already_saved(tmp_path):
    name = str(tmp_path / "a.gif")
    _filled(ROOT.kBlue).Print(name)
    _filled(ROOT.kRed).Print(f"{name}++5")
    _filled(ROOT.kGreen).Print(f"{name}++9")  # the first word on repeating stands
    frames, again = _frames(name)
    assert [colour for colour, _ in frames] == [(0, 0, 255), (255, 0, 0), (0, 255, 0)]
    assert again == 5


def test_an_ending_root_does_not_read_is_said_and_writes_nothing(tmp_path, capsys):
    _filled(ROOT.kRed).Print(str(tmp_path / "a.gif+x"))
    assert "gif suffix x not yet supported" in capsys.readouterr().err
    assert list(tmp_path.iterdir()) == []


def test_a_graph_is_saved_as_a_gif_of_its_steps(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    made = _moving()
    made.SetName("g")
    made.SaveAnimatedGif()
    assert "Not possible to create animated GIF without gPad" in capsys.readouterr().err
    _filled(0)
    made.SaveAnimatedGif()
    made.SaveAnimatedGif("named.gif")
    assert len(_frames("g.gif")[0]) == len(_frames("named.gif")[0]) == 2


def test_a_list_still_refuses_an_entry_that_is_nothing():
    """A null slot is an array's alone: ROOT's ``TList`` cannot hold one."""
    from xrdroot.errors import UnsupportedFeatureError
    from xrdroot.writer import WBuffer, _list

    with pytest.raises(UnsupportedFeatureError, match="NoneType"):
        _list(WBuffer(), "TList", [None], {})
