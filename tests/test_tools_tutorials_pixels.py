"""The picture comparison has to separate anti-aliasing from a label that moved."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from tools.tutorials import pixels


def _picture(path: Path, fill: int = 200, size: tuple[int, int] = (64, 64)) -> Path:
    from matplotlib import image

    drawn = np.full((*size, 3), fill, dtype=np.uint8)
    image.imsave(str(path), drawn, cmap="gray", vmin=0, vmax=255, format="png")
    return path


def _same(path: Path, drawn: Any) -> Path:
    from matplotlib import image

    image.imsave(str(path), np.asarray(drawn, dtype=np.uint8), format="png")
    return path


def test_two_pictures_of_the_same_drawing_are_the_same(tmp_path: Path) -> None:
    expected = _picture(tmp_path / "a.png")
    actual = _picture(tmp_path / "b.png")
    report = pixels.compare(expected, actual)
    assert report.same and report.max_delta == 0 and report.bad_fraction == 0.0


def test_a_shade_of_rounding_is_inside_the_margin(tmp_path: Path) -> None:
    """Anti-aliasing moves a channel by a unit or two; that is not a difference."""
    drawn = np.full((64, 64, 3), 200, dtype=np.uint8)
    drawn[::2, ::2] -= 2
    expected = _same(tmp_path / "a.png", np.full((64, 64, 3), 200, dtype=np.uint8))
    actual = _same(tmp_path / "b.png", drawn)
    assert pixels.compare(expected, actual).same


def test_a_label_moved_by_a_few_pixels_is_caught(tmp_path: Path) -> None:
    """A global fraction alone can hide it; the block and concentration figures are what tell."""
    drawn = np.full((64, 64, 3), 255, dtype=np.uint8)
    drawn[20:26, 20:40] = 0
    moved = np.full((64, 64, 3), 255, dtype=np.uint8)
    moved[22:28, 20:40] = 0  # the same text, two pixels lower
    report = pixels.compare(_same(tmp_path / "a.png", drawn), _same(tmp_path / "b.png", moved))
    assert not report.same
    assert report.worst_block[2] >= 0.25 and report.concentration >= 0.15


def test_a_single_wild_pixel_fails_the_hard_limit(tmp_path: Path) -> None:
    drawn = np.full((64, 64, 3), 200, dtype=np.uint8)
    drawn[5, 5] = 0
    report = pixels.compare(
        _picture(tmp_path / "a.png"), _same(tmp_path / "b.png", drawn)
    )
    assert not report.same and "differs by" in report.why


def test_two_sizes_and_two_shapes_are_named(tmp_path: Path) -> None:
    small = _picture(tmp_path / "a.png", size=(32, 32))
    large = _picture(tmp_path / "b.png", size=(64, 64))
    report = pixels.compare(small, large)
    assert not report.same and "differ" in report.why


def test_a_wide_change_fails_on_the_fraction(tmp_path: Path) -> None:
    drawn = np.full((64, 64, 3), 10, dtype=np.uint8)
    report = pixels.compare(_picture(tmp_path / "a.png"), _same(tmp_path / "b.png", drawn))
    assert not report.same and "of pixels are off" in report.why


def test_the_report_and_the_command_say_the_same(tmp_path: Path, capsys: Any) -> None:
    expected = _picture(tmp_path / "a.png")
    actual = _picture(tmp_path / "b.png")
    assert pixels.main([str(expected), str(actual)]) == 0
    assert capsys.readouterr().out.startswith("same\n")
    drawn = np.full((64, 64, 3), 10, dtype=np.uint8)
    other = _same(tmp_path / "c.png", drawn)
    assert pixels.main([str(expected), str(other)]) == 1
    assert "different:" in capsys.readouterr().out
    report = pixels.compare(expected, other)
    assert pixels.report_lines(report)[0].startswith("different:")


def test_a_grayscale_or_float_picture_decodes_to_three_channels(tmp_path: Path) -> None:
    """PNG greyscale has no channel axis, and a scaled float image has no 8-bit range."""
    from matplotlib import image

    grey = tmp_path / "grey.png"
    image.imsave(str(grey), np.full((8, 8), 128, dtype=np.uint8), cmap="gray", format="png")
    assert pixels.decoded(grey).shape == (8, 8, 3)
    fractional = tmp_path / "f.png"
    image.imsave(str(fractional), np.full((8, 8, 3), 1.0), format="png")
    assert pixels.decoded(fractional).max() == 255


def test_a_picture_too_small_for_one_block_reports_no_block(tmp_path: Path) -> None:
    tiny = _picture(tmp_path / "a.png", size=(8, 8))
    assert pixels.compare(tiny, tiny).worst_block == (0, 0, 0.0)
