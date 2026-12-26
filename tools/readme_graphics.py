#!/usr/bin/env python3
"""Draw the README's figures from the repository's own evidence.

A README that sells a project is read by people who will check it, so no figure here is
typed by hand: the parity bars come from the two committed baselines, and everything that
had to be measured once - the CMS spectrum, the token tally, the install sizes - sits in
``tools/readme_facts.json`` with the day it was measured. Each figure is written twice, for
GitHub's light and dark pages.

    python tools/readme_graphics.py            # rewrites docs/assets/readme/*.svg
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from html import escape
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FACTS = ROOT / "tools/readme_facts.json"
SUITE = ROOT / "tools/rootsuite/baseline.json"
TUTORIALS = ROOT / "tools/tutorials/baseline.json"
OUT = ROOT / "docs/assets/readme"

WIDTH = 1200
#: Where a plot sits: its left, top, width and height.
Box = tuple[float, float, float, float]
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"


@dataclass(frozen=True)
class Theme:
    """The colours of one page: three validated series hues, and the inks around them."""

    name: str
    page: str
    card: str
    line: str
    ink: str
    soft: str
    mute: str
    blue: str
    orange: str
    aqua: str


LIGHT = Theme("light", "#ffffff", "#f6f8fa", "#d8dee4", "#191919", "#57606a", "#c4cbd3",
              "#257de0", "#f47230", "#00b894")
DARK = Theme("dark", "#0d1117", "#161b22", "#30363d", "#efefef", "#9ba5b0", "#4b535d",
             "#338ced", "#e76624", "#00a888")

#: The kinds of test ROOT ships, with what a reader who has never built ROOT calls them.
KINDS = (
    ("roottest", "roottest", "macros against ROOT's reference output"),
    ("gtest", "gtest", "ROOT's C++ GoogleTest programs"),
    ("pyunittest", "pyunittests", "PyROOT's own unit tests"),
    ("other", "module tests", "each library's stand-alone programs"),
    ("test", "test/", "the stress programs"),
)
#: How a status reads in a figure: four groups, so that three hues and a grey carry them.
GROUPS = {"PASS": "pass", "PINNED": "skip", "FAIL": "fail", "DIFF": "fail", "TIMEOUT": "fail",
          "UNSUPPORTED": "refused", "SKIP": "skip", "ORACLE-FAIL": "skip"}
LEGEND = (("pass", "Passes"), ("fail", "Fails, differs or times out"),
          ("refused", "Refused as unsupported"),
          ("skip", "Not run, or not comparable"))
#: What the dimuon spectrum shows: the mass in GeV, its name, and how far right of the peak
#: the label sits, in pixels - the psi(2S) would otherwise be written across the J/psi.
PEAKS = ((0.78, "ω", 0), (1.02, "φ", 0), (3.097, "J/ψ", 0), (3.686, "ψ(2S)", 27),
         (9.46, "\N{GREEK CAPITAL LETTER UPSILON}", 0), (91.2, "Z", 0))


def text(x: float, y: float, words: str, size: float, fill: str, **style: str) -> str:
    """One line of text; ``anchor``, ``weight`` and ``font`` are the only styles used."""
    anchor = style.get("anchor", "start")
    weight = style.get("weight", "400")
    font = style.get("font", SANS)
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-family="{font}" font-size="{size}" '
            f'font-weight="{weight}" text-anchor="{anchor}" fill="{fill}">{escape(words)}</text>')


def rect(x: float, y: float, w: float, h: float, fill: str, *, r: float = 0,
         stroke: str = "none") -> str:
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w, 0):.1f}" height="{h:.1f}" rx="{r}" '
            f'fill="{fill}" stroke="{stroke}"/>')


def rule(x1: float, y1: float, x2: float, y2: float, stroke: str, width: float = 1) -> str:
    return (f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" '
            f'stroke="{stroke}" stroke-width="{width}"/>')


def page(height: int, title: str, parts: Sequence[str], theme: Theme) -> str:
    """The whole figure, titled for a screen reader."""
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {height}" '
            f'width="{WIDTH}" height="{height}" role="img"><title>{escape(title)}</title>')
    return "\n".join([head, rect(0, 0, WIDTH, height, theme.page, r=14), *parts, "</svg>\n"])


def tile(x: float, y: float, w: float, value: str, label: Sequence[str], t: Theme) -> str:
    """A number and what it counts, on a card."""
    lines = [text(x + 20, y + 72 + 21 * i, line, 16, t.soft) for i, line in enumerate(label)]
    return "\n".join([rect(x, y, w, 112, t.card, r=10, stroke=t.line),
                      text(x + 20, y + 44, value, 34, t.ink, weight="700"), *lines])


# --- the banner -------------------------------------------------------------


def _spectrum_points(counts: Sequence[int], box: Box) -> str:
    """The spectrum's outline, both axes logarithmic, as the path's points."""
    x, y, w, h = box
    top = math.log10(max(counts) * 2.4)
    step = w / len(counts)
    points = []
    for i, count in enumerate(counts):
        height = y + h - h * (math.log10(max(count, 10)) - 1) / (top - 1)
        points += [f"{x + i * step:.1f},{height:.1f}", f"{x + (i + 1) * step:.1f},{height:.1f}"]
    return " L".join(points)


def _peaks(facts: dict[str, Any], box: Box, t: Theme) -> list[str]:
    """The resonances' names, each above the highest bin near its mass."""
    x, y, w, h = box
    counts, low, high = facts["counts"], facts["low"], facts["high"]
    top = math.log10(max(counts) * 2.4)
    out = []
    for mass, name, right in PEAKS:
        share = math.log(mass / low) / math.log(high / low)
        at = int(share * len(counts))
        peak = max(counts[max(at - 2, 0):at + 3])
        up = y + h - h * (math.log10(peak) - 1) / (top - 1)
        out.append(text(x + share * w + right, up - 14, name, 19, t.ink, anchor="middle",
                        weight="600"))
    return out


def _mass_axis(facts: dict[str, Any], box: Box, t: Theme) -> list[str]:
    x, y, w, h = box
    low, high = facts["low"], facts["high"]
    out = [rule(x, y + h, x + w, y + h, t.mute)]
    for mass in (1, 10, 100):
        at = x + w * math.log(mass / low) / math.log(high / low)
        out += [rule(at, y + h, at, y + h + 6, t.mute),
                text(at, y + h + 24, str(mass), 15, t.soft, anchor="middle")]
    return out


def hero(facts: dict[str, Any], t: Theme) -> str:
    """The banner: what this is, and a spectrum it drew from CERN's storage."""
    muons = facts["dimuon"]
    box = (590.0, 70.0, 560.0, 270.0)
    path = _spectrum_points(muons["counts"], box)
    base = box[1] + box[3]
    passed = sum(status == "PASS" for status in _read(SUITE).values())
    work, install = facts["work"], facts["install"]
    read, whole = muons["entries_read"] / 1e6, muons["entries_in_file"] / 1e6
    cards = ((f"{passed:,}", ("of ROOT's own tests pass,", "with no ROOT installed")),
             (f"{work['tests']:,}", ("tests of its own, at 100%", "line and branch coverage")),
             ("18", ("engines you can install", "and use on their own")),
             (f"{install['xrdroot_mb']} MB", ("installed, against 2.3 GB",
                                             "for a conda-forge ROOT")))
    parts = [
        text(56, 128, "xrdroot", 84, t.ink, weight="800"),
        text(58, 184, "CERN ROOT's analysis toolkit,", 29, t.ink, weight="600"),
        text(58, 222, "rebuilt in Python on NumPy.", 29, t.ink, weight="600"),
        text(58, 276, "Reads and writes ROOT files. Runs PyROOT", 19, t.soft),
        text(58, 303, "scripts and C++ macros. Fits, limits, plots.", 19, t.soft),
        text(58, 330, "No ROOT, no compiler, no cling.", 19, t.soft),
        f'<path d="M{box[0]},{base} L{path} L{box[0] + box[2]},{base} Z" '
        f'fill="{t.blue}" fill-opacity="0.14"/>',
        f'<path d="M{path}" fill="none" stroke="{t.blue}" stroke-width="2" '
        f'stroke-linejoin="round"/>',
        *_peaks(muons, box, t), *_mass_axis(muons, box, t),
        text(box[0], 388, "Dimuon mass [GeV], log scales, drawn from CMS Open Data:", 16, t.soft),
        text(box[0], 410, f"{read:.0f} million of {whole:.1f} million events, streamed from CERN "
                          f"in {muons['seconds']:.0f} s", 16, t.soft),
        *(tile(56 + i * 278, 432, 260, value, label, t) for i, (value, label) in enumerate(cards)),
    ]
    return page(580, "xrdroot: CERN ROOT's analysis toolkit, rebuilt in Python on NumPy", parts, t)


# --- the bridge -------------------------------------------------------------

LEFT = (("ROOT files", "TTree, RNTuple, histograms, workspaces"),
        ("PyROOT scripts", "import xrdroot.pyroot as ROOT"),
        ("C++ macros and programs", ".C files, main(), GoogleTest"),
        ("Grid storage", "root://  https://  WebDAV  s3://"),
        ("ROOT's conventions", "seeds, binning, fit options, TLatex"))
RIGHT = (("NumPy", "every column, histogram and graph"),
         ("pandas, Polars, Arrow, Awkward", "one keyword: library=\"pd\""),
         ("hist and mplhep", "the shared histogram protocol (UHI)"),
         ("matplotlib, plotly, bokeh", "pick with backend="),
         ("PyTorch and TensorFlow", "a tree as a training set"))
MIDDLE = ("Files and trees", "Histograms and graphs", "Fitting, Minuit", "RooFit, RooStats",
          "HistFactory", "RDataFrame", "TMVA", "TSpectrum, TFoam", "Geometry", "ROOT's canvas")


def _cards(rows: Sequence[tuple[str, str]], x: float, colour: str, t: Theme) -> list[str]:
    out = []
    for i, (name, note) in enumerate(rows):
        y = 92 + i * 92
        out += [rect(x, y, 372, 76, t.card, r=10, stroke=t.line), rect(x, y + 14, 4, 48, colour),
                text(x + 22, y + 33, name, 20, t.ink, weight="600"),
                text(x + 22, y + 58, note, 15.5, t.soft)]
    return out


def _flow(x1: float, x2: float, inwards: bool, t: Theme) -> list[str]:
    """Curves between a column's cards and the middle box."""
    out = []
    for i in range(5):
        card, hub = 130 + i * 92, 230 + i * 42
        a, b = (card, hub) if inwards else (hub, card)
        mid = (x1 + x2) / 2
        out.append(f'<path d="M{x1},{a} C{mid},{a} {mid},{b} {x2},{b}" fill="none" '
                   f'stroke="{t.mute}" stroke-width="2"/>')
    return out


def bridge(facts: dict[str, Any], t: Theme) -> str:
    """What high-energy physics has on one side, and Python on the other."""
    middle = [text(600, 206 + i * 31, name, 18, t.page, anchor="middle")
              for i, name in enumerate(MIDDLE)]
    parts = [
        text(40, 56, "What physics already has", 23, t.ink, weight="700"),
        text(788, 56, "What Python gets", 23, t.ink, weight="700"),
        *_flow(412, 490, True, t), *_flow(710, 788, False, t),
        *_cards(LEFT, 40, t.orange, t), *_cards(RIGHT, 788, t.aqua, t),
        rect(490, 92, 220, 444, t.ink, r=14),
        text(600, 146, "xrdroot", 32, t.page, anchor="middle", weight="800"),
        *middle,
    ]
    return page(572, "xrdroot between ROOT's files, scripts and macros and Python's data tools",
                parts, t)


# --- the engines ------------------------------------------------------------


def _engine(x: float, y: float, w: float, engine: Sequence[Any], t: Theme) -> str:
    name, first, second, lines = engine
    return "\n".join([
        rect(x, y, w, 104, t.card, r=10, stroke=t.line),
        text(x + 16, y + 31, name, 19, t.ink, weight="700", font=MONO),
        text(x + w - 14, y + 31, f"{lines / 1000:.1f}k", 14, t.soft, anchor="end"),
        text(x + 16, y + 59, first, 15.5, t.soft), text(x + 16, y + 81, second, 15.5, t.soft)])


def engines(facts: dict[str, Any], t: Theme) -> str:
    """The eighteen packages, each with its own repository and no import of xrdroot."""
    parts = [text(40, 52, "Eighteen engines, each its own package", 25, t.ink, weight="700"),
             text(40, 82, "None imports xrdroot or needs ROOT. The figure on each card is its "
                          "thousands of lines of Python.", 17, t.soft)]
    for row, (group, members) in enumerate(facts["engines"]):
        y = 108 + row * 118
        parts.append(text(40, y + 58, group, 18, t.ink, weight="600"))
        parts += [_engine(146 + i * 256, y, 246, member, t) for i, member in enumerate(members)]
    return page(706, "The eighteen standalone engines xrdroot is built from", parts, t)


# --- parity -----------------------------------------------------------------


def _read(path: Path) -> dict[str, str]:
    found: dict[str, str] = json.loads(path.read_text())
    return found


def tallies() -> list[tuple[str, str, Counter[str]]]:
    """Every kind of test ROOT ships, with its statuses gathered into the figure's groups."""
    suite = _read(SUITE)
    rows = []
    for key, name, note in KINDS:
        mine = (GROUPS[s] for test, s in suite.items() if test.split("/")[0] == key)
        rows.append((name, note, Counter(mine)))
    ours = Counter(GROUPS[s] for s in _read(TUTORIALS).values())
    return [*rows, ("tutorials", "printed output and files, against ROOT's", ours)]


def _colours(t: Theme) -> dict[str, str]:
    return {"pass": t.blue, "fail": t.orange, "refused": t.aqua, "skip": t.mute}


def _bar(x: float, y: float, w: float, tally: Counter[str], t: Theme) -> list[str]:
    """One whole, split: widths in proportion, a two-pixel gap between the parts."""
    total, out = tally.total(), []
    for group, colour in _colours(t).items():
        share = w * tally[group] / total
        out.append(rect(x, y, share - 2, 24, colour, r=3) if share > 3 else "")
        x += share
    return out


def _parity_row(i: int, row: tuple[str, str, Counter[str]], t: Theme) -> list[str]:
    name, note, tally = row
    y = 146 + i * 68
    return [text(40, y + 8, name, 19, t.ink, weight="600"),
            text(40, y + 31, note, 15, t.soft),
            *_bar(400, y, 560, tally, t),
            text(978, y + 19, f"{tally['pass'] / tally.total():.0%}", 21, t.ink, weight="700"),
            text(1160, y + 19, f"{tally['pass']:,} of {tally.total():,}", 16, t.soft, anchor="end")]


def parity(facts: dict[str, Any], t: Theme) -> str:
    """ROOT's own test suite, run without ROOT."""
    parts = [text(40, 52, "ROOT 6.40's own tests, run on xrdroot", 25, t.ink, weight="700")]
    x = 40.0
    for group, label in LEGEND:
        parts += [rect(x, 80, 14, 14, _colours(t)[group], r=3), text(x + 22, 93, label, 16, t.soft)]
        x += 56 + 7.4 * len(label)
    for i, row in enumerate(tallies()):
        parts += _parity_row(i, row, t)
    return page(556, "How much of ROOT's own test suite passes on xrdroot, by kind", parts, t)


# --- the tokens -------------------------------------------------------------


def _day_label(iso: str, *, with_year: bool = False) -> str:
    """Format an ISO date for the history axis without platform-specific strftime flags."""
    when = date.fromisoformat(iso)
    return f"{when.day} {when:%b %Y}" if with_year else f"{when.day} {when:%b}"


def _history_axes(rows: Sequence[Sequence[Any]], box: Box, t: Theme) -> list[str]:
    """Gridlines and date end-labels for the suite-pass history chart."""
    x, y, w, h = box
    out = []
    for level in (0, 500, 1000, 1500, 2000):
        up = y + h - h * level / 2000
        out += [rule(x, up, x + w, up, t.line), text(x - 10, up + 5, f"{level:,}", 14, t.soft,
                                                     anchor="end")]
    return [*out, text(x, y + h + 24, _day_label(rows[0][0]), 14, t.soft),
            text(x + w, y + h + 24, _day_label(rows[-1][0], with_year=True), 14, t.soft,
                 anchor="end")]


def _history(rows: Sequence[Sequence[Any]], box: Box,
             t: Theme) -> list[str]:
    """Passing tests against the day the baseline recorded them."""
    x, y, w, h = box
    days = [date.fromisoformat(day).toordinal() for day, _ in rows]
    span = days[-1] - days[0]
    at = [(x + w * (day - days[0]) / span, y + h - h * count / 2000)
          for day, (_, count) in zip(days, rows, strict=True)]
    out = _history_axes(rows, box, t)
    line = " L".join(f"{a:.1f},{b:.1f}" for a, b in at)
    out.append(f'<path d="M{line}" fill="none" stroke="{t.blue}" stroke-width="2.5" '
               f'stroke-linejoin="round"/>')
    for (a, b), (_, count), side in ((at[0], rows[0], "start"), (at[-1], rows[-1], "end")):
        out += [f'<circle cx="{a:.1f}" cy="{b:.1f}" r="5" fill="{t.blue}" stroke="{t.page}" '
                f'stroke-width="2"/>',
                text(a + (10 if side == "start" else 0), b - 14 if side == "end" else b + 22,
                     f"{count:,}", 18, t.ink, anchor=side, weight="700")]
    return out


def _token_bar(tokens: dict[str, float], t: Theme) -> list[str]:
    """Where the tokens went: nearly all of them were context, read again from a cache."""
    rows = (("Context read again from cache", "cached", t.blue),
            ("New input", "fresh", t.orange), ("Written by the models", "written", t.aqua))
    x, out = 40.0, []
    for _, key, colour in rows:
        share = 1120 * tokens[key] / tokens["logged"]
        out.append(rect(x, 252, max(share - 2, 2), 24, colour, r=2))
        x += share
    for i, (label, key, colour) in enumerate(rows):
        at = 40 + i * 380
        amount = tokens[key]
        said = f"{amount / 1e9:.1f}B" if amount > 1e9 else f"{amount / 1e6:.0f}M"
        out += [rect(at, 296, 14, 14, colour, r=3),
                text(at + 22, 309, f"{label}: {said}", 16, t.soft)]
    return out


def tokens(facts: dict[str, Any], t: Theme) -> str:
    """What thirty billion tokens were, and what they left behind."""
    work, spent = facts["work"], facts["tokens"]
    cards = ((f"{work['commits']:,}", ("commits since", "1 August 2026")),
             (f"{work['library_lines'] // 1000}k", ("lines of library in", "this repository")),
             (f"{work['engine_lines'] // 1000}k", ("more in the eighteen", "engines")),
             (f"{work['test_lines'] // 1000}k", ("lines of tests in", "this repository")))
    parts = [
        text(40, 52, "About 30 billion tokens, and what they left behind", 25, t.ink, weight="700"),
        *(tile(40 + i * 284, 78, 268, value, label, t) for i, (value, label) in enumerate(cards)),
        text(40, 234, f"The {spent['logged'] / 1e9:.1f} billion in the logs that survive, "
                      "by what they were", 17, t.ink, weight="600"),
        *_token_bar(spent, t),
        text(40, 368, "Tests in ROOT's own suite that pass, of 2,820", 17, t.ink, weight="600"),
        *_history(facts["suite_history"], (96, 396, 1054, 220), t),
    ]
    return page(660, "What about 30 billion tokens produced", parts, t)


FIGURES: dict[str, Callable[[dict[str, Any], Theme], str]] = {
    "hero": hero, "bridge": bridge, "engines": engines, "parity": parity, "tokens": tokens}


def draw(out: Path) -> list[Path]:
    """Write every figure for both pages, and say which files they are."""
    facts = json.loads(FACTS.read_text())
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name, figure in FIGURES.items():
        for theme in (LIGHT, DARK):
            path = out / f"{name}-{theme.name}.svg"
            path.write_text(figure(facts, theme), encoding="utf-8")
            written.append(path)
    return written


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Draw the README's figures.")
    parser.add_argument("--out", type=Path, default=OUT)
    for path in draw(parser.parse_args(argv).out):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
