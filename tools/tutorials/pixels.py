"""How far apart two pictures are, pixel by pixel, with the margin said out loud.

A single similarity score hides two very different failures: a picture that is uniformly
one shade off, and a picture where a label has moved a few pixels. The second is a bug and
the first is anti-aliasing, and they can score the same. This module reports both - the
fraction of pixels outside a tolerance, and the worst block of them - so a threshold can be
set on what actually matters.

    python -m tools.tutorials.pixels ORACLE.png XRDROOT.png [--tolerance 2] [--allowed 0.002]

The default margins are deliberate: a channel may differ by up to 2 of 255 (rounding and
anti-aliasing), at most 0.2 % of pixels may exceed that, no 8x8 block may have more than a
quarter of its pixels off, and no pixel may differ by more than 64.
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

__all__ = ["Margins", "Report", "compare", "decoded", "report_lines"]

#: How much a picture may differ and still count as the same drawing.
DEFAULT_TOLERANCE = 2
#: The fraction of pixels allowed to exceed ``tolerance`` - anti-aliasing at the edges.
DEFAULT_ALLOWED = 0.002
#: The block whose share of bad pixels is checked, in pixels, and that share.
DEFAULT_BLOCK = 8
DEFAULT_BLOCK_ALLOWED = 0.25
#: The largest single channel difference any pixel may have, whatever the fraction says.
DEFAULT_HARD = 64
#: How much of the difference may sit in one place: text that moved is all in one block,
#: anti-aliasing is spread over the whole drawing. Above this share, with more than
#: ``DEFAULT_SPOT`` pixels off, the pictures are different drawings.
DEFAULT_CONCENTRATION = 0.4
DEFAULT_SPOT = 8


@dataclass(frozen=True)
class Margins:
    """What counts as the same picture: the tolerance, and how much of it is allowed."""

    tolerance: int = DEFAULT_TOLERANCE
    allowed: float = DEFAULT_ALLOWED
    block: int = DEFAULT_BLOCK
    block_allowed: float = DEFAULT_BLOCK_ALLOWED
    hard: int = DEFAULT_HARD
    concentration: float = DEFAULT_CONCENTRATION
    spot: int = DEFAULT_SPOT


@dataclass(frozen=True)
class Report:
    """The measurement: a verdict, and the numbers that decided it."""

    same: bool
    why: str
    bad_fraction: float = 0.0
    max_delta: int = 0
    mean_delta: float = 0.0
    worst_block: tuple[int, int, float] = (0, 0, 0.0)
    concentration: float = 0.0


def decoded(path: Path) -> Any:
    """One picture as an ``(h, w, channels)`` array of ``uint8``: PNG, JPEG or PDF-free raster."""
    import numpy as np
    from matplotlib import image

    pixels = np.asarray(image.imread(str(path)))
    if pixels.dtype != np.uint8:
        scale = 255.0 if pixels.max(initial=0.0) <= 1.0 else 1.0
        pixels = np.clip(np.asarray(pixels, dtype=float) * scale, 0, 255).astype(np.uint8)
    if pixels.ndim == 2:
        pixels = pixels[:, :, None]
    return pixels[:, :, :3]


def _blocks(off: Any, size: int) -> Any:
    """``off`` summed over ``size`` x ``size`` blocks, as a grid of bad-pixel counts."""
    import numpy as np

    height, width = off.shape
    rows, columns = height // size, width // size
    if not rows or not columns:
        return np.zeros((0, 0), dtype=int)
    kept = off[: rows * size, : columns * size]
    return kept.reshape(rows, size, columns, size).sum(axis=(1, 3))


def _reasons(measured: tuple, held: Margins) -> list[str]:
    """Every margin the measurement breaks, in the order the report names them."""
    fraction, best, _mean, worst, concentrated = measured
    broken = []
    if best > held.hard:
        broken.append(f"a pixel differs by {best}")
    if fraction > held.allowed:
        broken.append(f"{fraction:.4%} of pixels are off")
    if worst[2] > held.block_allowed:
        broken.append(f"block at {worst[0]},{worst[1]} is {worst[2]:.0%} off")
    if concentrated > held.concentration:
        broken.append(f"{concentrated:.0%} of the difference sits in one block")
    return broken


def _measure(one: Any, two: Any, held: Margins) -> tuple:
    """The five numbers the verdict is made of: fraction, worst, mean, worst block, spread."""
    import numpy as np

    delta = np.abs(one.astype(int) - two.astype(int)).max(axis=2)
    off = delta > held.tolerance
    counts = _blocks(off, held.block)
    total = int(off.sum())
    worst = (0, 0, 0.0)
    if counts.size:
        row, column = np.unravel_index(int(counts.argmax()), counts.shape)
        worst = (int(column), int(row), float(counts[row, column] / (held.block**2)))
    spread = float(counts.max() / total) if total and counts.size else 0.0
    if total <= held.spot:
        spread = 0.0  # too few pixels to call it a move rather than a speck
    return (
        round(float(off.mean()), 6), int(delta.max(initial=0)),
        round(float(delta.mean()), 4), worst, round(spread, 4),
    )  # fmt: skip


def compare(expected: Path, actual: Path, margins: Margins | None = None) -> Report:
    """How the two pictures differ, and whether that is inside the margins."""
    held = margins or Margins()
    one, two = decoded(expected), decoded(actual)
    if one.shape != two.shape:
        return Report(False, f"sizes {one.shape[1::-1]} and {two.shape[1::-1]} differ")
    measured = _measure(one, two, held)
    broken = _reasons(measured, held)
    return Report(not broken, "; ".join(broken), *measured)


def report_lines(report: Report) -> list[str]:
    """The measurement as the lines a command prints."""
    verdict = "same" if report.same else f"different: {report.why}"
    return [
        verdict,
        f"  pixels off: {report.bad_fraction:.4%}",
        f"  worst delta: {report.max_delta}, mean {report.mean_delta}",
        f"  worst block: {report.worst_block[2]:.0%} "
        f"at {report.worst_block[0]},{report.worst_block[1]}",
        f"  in one block: {report.concentration:.0%} of the difference",
    ]


def main(argv: list[str] | None = None) -> int:
    """``python -m tools.tutorials.pixels EXPECTED ACTUAL``: the report, and 0 when the same."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("expected", type=Path)
    parser.add_argument("actual", type=Path)
    parser.add_argument("--tolerance", type=int, default=DEFAULT_TOLERANCE)
    parser.add_argument("--allowed", type=float, default=DEFAULT_ALLOWED)
    parser.add_argument("--block", type=int, default=DEFAULT_BLOCK)
    parser.add_argument("--block-allowed", type=float, default=DEFAULT_BLOCK_ALLOWED)
    parser.add_argument("--hard", type=int, default=DEFAULT_HARD)
    arguments = parser.parse_args(argv)
    margins = Margins(
        tolerance=arguments.tolerance,
        allowed=arguments.allowed,
        block=arguments.block,
        block_allowed=arguments.block_allowed,
        hard=arguments.hard,
    )
    report = compare(arguments.expected, arguments.actual, margins)
    print("\n".join(report_lines(report)))
    return 0 if report.same else 1


if __name__ == "__main__":  # pragma: no cover - the module is driven by the harness
    sys.exit(main())
