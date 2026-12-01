"""The painter seam: a class's name finds the painter that draws it."""

from __future__ import annotations

from xrdroot.painting import Painter, painter_for, register


class _Drawn:
    """A primitive a painter could be asked for."""

    classname = "TH1F"


class _Painter:
    def __init__(self) -> None:
        self.asked: list[str] = []

    def paint(self, pad: object, primitive: object, option: str = "") -> str:
        self.asked.append(option)
        return option


def test_a_registered_painter_is_found_by_the_class_name():
    painter = _Painter()
    before = painter_for("TH1F")
    try:
        register("TH1F", painter)
        assert painter_for(_Drawn()) is painter
        assert painter_for("TH1F") is painter
        assert painter.paint(None, _Drawn(), "HIST") == "HIST"
        assert painter.asked == ["HIST"]
    finally:
        # the registry is global, so a test that overrides a class's painter
        # puts the one it found back, or the next test inherits the override
        register("TH1F", before)


def test_a_class_with_no_painter_answers_none():
    assert painter_for("TRootNotAPrimitive") is None


def test_a_painter_is_a_painter_by_its_paint_method():
    assert isinstance(_Painter(), Painter)
