"""``TCanvas::Streamer``: a drawn canvas into a ``TMessage``, and out of one again.

``roottest/root/io/pointers/runCanvases.C`` streams two canvases, each with one
line drawn in it, into one message, then streams that message into two canvases
it built with ``new TCanvas(kFALSE)`` and checks each holds one primitive. A
canvas is written here the way a ``.root`` file holds one, so what arrives is the
pad with everything drawn in it; the message's own reader still answers a canvas
with its class name rather than a canvas, which is why the second half of each
test hands the canvas back itself.
"""

from __future__ import annotations

from typing import Any

import pytest

from xrdroot.pyroot import TCanvas, TLine, TMessage
from xrdroot.pyroot.graphics import canvas as canvas_module


class Holding:
    """A buffer in read mode holding one object - what ``TMessage::SetReadMode`` makes of a
    message, stood in for here because a canvas is the class its reader cannot make yet."""

    def __init__(self, held: Any) -> None:
        self.held = held

    def IsReading(self) -> bool:
        return True

    def ReadObjectAny(self) -> Any:
        return self.held


def _drawn(name: str, *ends: float) -> TCanvas:
    """A canvas with one line drawn across it, as the roottest's two canvases are."""
    canvas = TCanvas(name, name, 400, 300)
    TLine(*ends).Draw()
    return canvas


def test_streaming_a_canvas_into_a_message_carries_what_is_drawn_in_it() -> None:
    """The roottest streams ``c1`` and ``c2`` into one message before reading either back, so a
    streamed canvas has to be a canvas with its primitives in the bytes, not a name."""
    drawn = _drawn("1", 0.0, 0.0, 1.0, 1.0)
    message = TMessage(0)
    drawn.Streamer(message)
    assert message.GetClass().GetName() == "TCanvas"
    assert message.Length() == len(message.Buffer()) > len("TCanvas")
    assert b"TLine" in message.Buffer() and b"1\x00" in message.Buffer()


def test_a_canvas_reading_a_buffer_full_of_one_takes_the_primitives_it_holds() -> None:
    """What ``runCanvases.C`` checks after streaming the message into two canvases it built
    with ``kFALSE``: each holds the one primitive, the very object written in it, and nothing
    of what it held before."""
    line = TLine(0.0, 0.0, 1.0, 1.0)
    source = TCanvas("1", "1", 400, 300)
    line.Draw()
    read = TCanvas(False)
    assert read.GetListOfPrimitives().GetSize() == 0
    read.Streamer(Holding(source))
    assert read.GetListOfPrimitives().GetSize() == 1
    assert read.GetListOfPrimitives().At(0) is line


def test_a_canvas_reading_a_message_of_no_canvas_keeps_what_it_has() -> None:
    """A message in read mode with nothing in it answers no canvas, and the canvas streaming it
    stays as it was - which is what the roottest's ``m.Reset()`` leaves behind."""
    canvas = _drawn("c", 0.0, 0.0, 1.0, 1.0)
    empty = TMessage(0)
    empty.SetReadMode()
    canvas.Streamer(empty)
    assert canvas.GetListOfPrimitives().GetSize() == 1


def test_a_canvas_built_with_the_build_flag_false_has_no_name_until_one_is_read_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``new TCanvas(kFALSE)`` is ROOT's build flag, not a name: the canvas comes out nameless
    and empty, there for a streamer to fill, while ``kTRUE`` names it as gROOT's default one."""
    monkeypatch.setattr(canvas_module, "CANVASES", [])
    assert TCanvas(False).GetListOfPrimitives().GetSize() == 0
    # A pad of no name is named after its class here, where ROOT leaves the name empty.
    assert TCanvas(False).GetName() == "TCanvas"
    assert TCanvas(True).GetName() == "c1"
