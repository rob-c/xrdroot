"""ROOT's C structs are records of their fields; its GUI and Eve classes record what is asked."""

from __future__ import annotations

import xrdroot.pyroot as R


def test_a_point_and_a_rectangle_are_their_fields_and_nothing_else():
    point = R.Point_t(fX=2.0, fY=3.0)
    assert (point.fX, point.fY) == (2.0, 3.0)
    assert repr(point) == "Point_t(fX=2.0, fY=3.0)"
    rectangle = R.Rectangle_t(fX=1, fY=2, fWidth=3, fHeight=4)
    assert (rectangle.fWidth, rectangle.fHeight) == (3, 4)


def test_every_field_the_oracle_declares_defaults_to_zero_and_can_be_assigned():
    """The field lists are ROOT's own, read from the oracle rather than guessed."""
    assert R.CpuInfo_t().fLoad1m == 0
    assert R.MemInfo_t().fMemTotal == 0
    assert R.SysInfo_t().fPhysRam == 0
    event = R.Event_t()
    event.fType, event.fX, event.fWidth = 4, 7, 100
    assert (event.fType, event.fX, event.fWidth) == (4, 7, 100)
    assert R.Segment_t(fX1=1).fY2 == 0
    assert R.GCValues_t().fLineWidth == 0


def test_a_struct_answers_its_own_class_name():
    assert R.Point_t.ClassName == "Point_t"
    assert R.ColorStruct_t.ClassName == "ColorStruct_t"


def test_a_button_records_the_text_and_state_a_macro_sets():
    button = R.TGButton()
    assert (button.GetText(), button.IsEnabled(), button.GetId()) == ("", False, 0)
    button.SetText("go")
    button.SetEnabled(True)
    button.SetName("ok")
    assert (button.GetText(), button.IsEnabled(), button.GetName()) == ("go", True, "ok")
    assert button.ClassName == "TGButton"


def test_a_composite_frame_keeps_the_children_it_was_given():
    frame = R.TGCompositeFrame()
    child = R.TGCheckButton()
    assert frame.AddFrame(child) is child
    assert frame.GetNumberOfFrames() == 1
    assert frame.GetFrame(0) is child
    frame.Destroy()
    assert frame.GetNumberOfFrames() == 0


def test_a_toggle_and_a_slider_record_the_state_and_value_they_are_given():
    toggle = R.TGCheckButton()
    assert toggle.IsOn() is False
    toggle.SetOn()
    assert toggle.IsOn() is True
    toggle.SetOff()
    assert toggle.IsOn() is False
    slider = R.TGHSlider()
    slider.SetValue(42)
    assert slider.GetValue() == 42
    slider.SetState("pressed")
    assert slider.GetState() == "pressed"


def test_a_widget_answers_the_size_asked_for_and_no_window_id():
    button = R.TGButton()
    button.SetSize(120, 30)
    assert (button.GetWidth(), button.GetHeight()) == (120, 30)
    assert button.GetMainFrame() is button
    assert button.GetParent() is button
    for call in (button.MapWindow, button.Layout, button.Connect, button.Emit):
        assert call() is None or call() is button


def test_the_eve_viewers_are_recorded_by_the_same_surface():
    arrow = R.TEveArrow()
    arrow.SetTitle("an arrow")
    assert arrow.ClassName == "TEveArrow"
    assert callable(arrow)
    assert arrow() is arrow          # ROOT's connect: the object is its own handler


def test_base64_and_md5_are_the_coders_they_name():
    assert R.TBase64.Encode("hi") == "aGk="
    assert R.TBase64.Decode("aGk=") == "hi"
    digest = R.TMD5("abc")
    assert digest.AsString() == "900150983cd24fb0d6963f7d28e17f72"
    assert len(digest.GetDigest()) == 16
    digest.Update("d")
    assert digest.AsString() != "900150983cd24fb0d6963f7d28e17f72"


def test_base64_encodes_the_length_it_is_given_and_only_that():
    """ROOT's ``TBase64::Encode(data, len)`` takes a buffer and its length, which is how
    ``roottest/root/core/base64.C`` calls it: a length shorter than the text stops there."""
    text = "This is test binary"
    assert R.TBase64.Encode(text, len(text)) == "VGhpcyBpcyB0ZXN0IGJpbmFyeQ=="
    assert R.TBase64.Encode(text, 4) == R.TBase64.Encode("This")
    assert R.TBase64.Decode(R.TBase64.Encode(text, 4)) == "This"


def test_a_long_array_is_sized_zero_filled_and_indexed_from_zero():
    empty = R.TArrayL64(3)
    assert empty.GetSize() == 3 and list(empty.GetArray()) == [0, 0, 0]
    filled = R.TArrayL64(values=[1, 2])
    assert list(filled.GetArray()) == [1, 2]
    filled[0] = 7
    assert filled[0] == 7
    filled.Set(3)
    assert list(filled.GetArray()) == [7, 2, 0]
    filled.Set(1)
    assert list(filled.GetArray()) == [7]


def test_a_point_a_reference_count_and_a_colour_are_the_numbers_they_hold():
    point = R.TPoint(4, 5)
    assert (point.GetX(), point.GetY()) == (4, 5)
    count = R.TRefCnt(1)
    count.Add()
    count.Add(2)
    assert count.References() == 4
    count.Remove(3)
    assert count.References() == 1
    colour = R.TColorNumber(4)
    assert (colour.GetNumber(), colour.operator()) == (4, 4)


def test_a_regexp_matches_either_a_pattern_or_a_shell_glob():
    assert R.TRegexp("ab+").Match("xabbx") is True
    assert R.TRegexp("ab+").Match("xyz") is False
    assert R.TRegexp("*.root", True).Match("hsimple.root") is True
    assert R.TRegexp("*.root", True).Match("hsimple.txt") is False
    assert R.TRegexp("x").Status() == 0


def test_an_interface_or_a_handler_records_the_name_and_title_a_macro_sets():
    pad = R.TVirtualPad()
    assert (pad.GetName(), pad.GetTitle()) == ("", "")
    pad.SetName("pad1")
    pad.SetTitle("a pad")
    assert (pad.GetName(), pad.GetTitle()) == ("pad1", "a pad")
    pad.SetNameTitle("pad2", "another")
    assert (pad.GetName(), pad.GetTitle()) == ("pad2", "another")
    assert pad.ClassName == "TVirtualPad"
    for call in (pad.Add, pad.Remove, pad.Clear, pad.Print, pad.ls, pad.Delete):
        assert call() is None
