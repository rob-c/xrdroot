"""What ROOT 6.40 says of the event-display macros in ``tests/data/eve7``, and what xrdroot does.

Beside each ``eve7_NAME.C`` is what ROOT printed for it and, for one that builds a scene, a dump
of every element there is at the end: the JSON a page is told of it, and the buffers sent beside
that. ROOT wrote the dumps with a walker of its own over the same tree :func:`elements` walks.
"""

from __future__ import annotations

import gzip
import json
import math
import re
import struct
from pathlib import Path
from typing import Any

import numpy as np

import xrdroot.pyroot as ROOT
from xrdroot import cint
from xrdroot.pyroot.eve7.element import live_manager

DATA = Path(__file__).parent / "data" / "eve7"
#: The displays' buffers are single precision, which a few operations on a coordinate have spent
#: some of: a difference of this share of the largest of them is rounding.
REL = 2e-5
#: A number in a line of text; whatever else is there is compared as it is.
NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d+\.?\d*(?:e[-+]?\d+)?|nan|inf)(?![\w])")


#: A line of a selection: what it is of, and the JSON of each element picked.
SELECTION = re.compile(r'[^{]* \[\{"')


def _selected(which: str, what: Any) -> None:
    """What the macros call to print a selection, for which ROOT's has a JSON library."""
    core: dict[str, Any] = {}
    getattr(live_manager(), which)().WriteCoreJson(core, 0)
    print(what, json.dumps(core["sel_list"]))


def run(name: str) -> None:
    """Run ``eve7_NAME.C`` with xrdroot."""
    ROOT.chosen = lambda what: _selected("GetSelection", what)
    ROOT.pointed = lambda what: _selected("GetHighlight", what)
    cint.run(str(DATA / f"eve7_{name}.C"))


def _read(name: str, kind: str) -> str:
    packed = DATA / f"eve7_{name}-6.40.{kind}.gz"
    if packed.exists():
        return gzip.decompress(packed.read_bytes()).decode()
    return (DATA / f"eve7_{name}-6.40.{kind}").read_text()


def printed(name: str) -> list[str]:
    """The lines ROOT printed for a macro."""
    return _read(name, "txt").splitlines()


def same_number(root: float, ours: float, rel: float = REL, size: float = 1.0) -> bool:
    both_odd = math.isnan(root) and math.isnan(ours)
    return both_odd or root == ours or abs(root - ours) <= rel * max(size, abs(root), abs(ours))


def _plain(value: Any) -> Any:
    """JSON without what depends on where ROOT's objects are in memory: the order of its sets."""
    if isinstance(value, dict):
        kept = {k: _plain(v) for k, v in value.items() if k != "fPublicFunctions"}
        return {k: sorted(v) if k in ("implied", "sec_idcs") else v for k, v in kept.items()}
    return [_plain(v) for v in value] if isinstance(value, (list, tuple)) else value


def _alike(root: Any, ours: Any, kind: type) -> bool:
    return isinstance(root, kind) and isinstance(ours, kind)


def _same(root: Any, ours: Any) -> bool:
    """Are two values equal, or two numbers but for rounding?"""
    numbers = all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in (root, ours))
    return same_number(root, ours) if numbers else bool(root == ours)


def told_apart(root: Any, ours: Any, at: str = "") -> list[str]:
    """Where two pieces of JSON differ by more than rounding."""
    if _alike(root, ours, dict):
        found = [f"{at}.{k} is in one alone" for k in root.keys() ^ ours.keys()]
        return found + [d for k in root.keys() & ours.keys()
                        for d in told_apart(root[k], ours[k], f"{at}.{k}")]  # fmt: skip
    if _alike(root, ours, list) and len(root) == len(ours):
        return [d for i, (a, b) in enumerate(zip(root, ours, strict=True))
                for d in told_apart(a, b, f"{at}[{i}]")]  # fmt: skip
    return [] if _same(root, ours) else [f"{at}: ROOT {root!r:.80}, here {ours!r:.80}"]


def _pieces(line: str) -> tuple[list[str], list[float]]:
    return NUMBER.split(line), [float(x) for x in NUMBER.findall(line)]


def line_differs(root: str, ours: str, together: bool = False) -> bool:
    """Do two printed lines differ by more than rounding, or than the order of a set? With
    ``together`` the numbers are coordinates, whose rounding is that of the largest."""
    if SELECTION.match(root) and SELECTION.match(ours):
        pairs = [line.partition(" [{") for line in (root, ours)]
        (a, _, there), (b, _, here) = pairs
        lists = [sorted(_plain(json.loads("[{" + text)), key=lambda one: one["primary"])
                 for text in (there, here)]  # fmt: skip
        return a != b or bool(told_apart(*lists))
    (words, theirs), (mine, numbers) = _pieces(root), _pieces(ours)
    size = max(map(abs, theirs), default=1.0) if together else 1.0
    return words != mine or any(
        not same_number(a, b, size=size) for a, b in zip(theirs, numbers, strict=True))


def elements() -> list[tuple[int, dict[str, Any], Any]]:
    """Every element of the display: how deep it is, what a page is told of it, its buffers."""
    display = live_manager()
    found: list[tuple[int, dict[str, Any], Any]] = []

    def walk(element: Any, depth: int) -> None:
        core: dict[str, Any] = {}
        element.BuildRenderData()
        element.WriteCoreJson(core, 0)
        found.append((depth, _plain(core), element.fRenderData))
        for child in element.RefChildren():
            walk(child, depth + 1)

    for top in (display.GetWorld(), display.GetViewers(), display.GetScenes(),
                display.GetSelection(), display.GetHighlight()):  # fmt: skip
        walk(top, 0)
    return found


def _dumped(line: str) -> tuple[int, dict[str, Any], list[list[float]] | None]:
    """One element of ROOT's dump: its depth, its JSON, and its buffers as they were sent."""
    depth, _, _, core, *rest = line.split("\t")
    if not rest:
        return int(depth), _plain(json.loads(core)), None
    vertices, normals, indices, matrix = map(int, rest[:4])
    words = bytes.fromhex(rest[4])
    ends = np.cumsum([0, matrix, vertices, normals, indices]) * 4
    kinds = ">f", ">f", ">f", ">i"
    parts = [[x for (x,) in struct.iter_unpack(kind, words[a:b])]
             for kind, a, b in zip(kinds, ends[:-1], ends[1:], strict=True)]  # fmt: skip
    return int(depth), _plain(json.loads(core)), parts


def _buffers_differ(root: list[list[float]], buffers: Any, unordered: bool) -> list[str]:
    ours = [buffers.matrix, buffers.vertices, buffers.normals,
            [(int(i) + 2**31) % 2**32 - 2**31 for i in buffers.indices]]  # fmt: skip
    found = []
    for what, a, b in zip(("matrix", "vertices", "normals", "indices"), root, ours, strict=True):
        size = max((abs(x) for x in a), default=0.0)
        if len(a) != len(b):
            found.append(f"{len(a)} {what} in ROOT, {len(b)} here")
        elif not (what == "indices" and unordered) and not all(
                same_number(x, float(np.float32(y)), size=0.1 * size)
                for x, y in zip(a, b, strict=True)):  # fmt: skip
            found.append(f"its {what}")
    return found


def _filled(vertices: Any) -> Any:
    """The least box round some vertices: its two corners."""
    places = np.asarray(vertices, dtype=float).reshape(-1, 3)
    return np.vstack([places.min(axis=0), places.max(axis=0)])


def _fill_differs(root: list[list[float]], buffers: Any) -> list[str]:
    """Whether a shape that was cut fills another box than ROOT's, or is placed elsewhere."""
    theirs, ours = _filled(root[1]), _filled(buffers.vertices)
    near = np.allclose(ours, theirs, rtol=0, atol=1e-4 * float(np.abs(theirs).max()))
    placed = len(root[0]) == len(buffers.matrix) and np.allclose(root[0], buffers.matrix, atol=1e-4)
    return ([] if near else ["the box it fills"]) + ([] if placed else ["where it is"])


def scene_differs(
    name: str, unordered: tuple[str, ...] = (), cut: tuple[str, ...] = ()
) -> list[str]:
    """How the display differs from ROOT's dump of a macro's. The triangles of the elements
    called ``unordered`` are counted only, GLU having found others that cover the same faces, and
    those called ``cut`` are asked only which box they fill."""
    theirs, ours = [_dumped(line) for line in _read(name, "dump").splitlines()], elements()
    if len(theirs) != len(ours):
        return [f"{len(theirs)} elements in ROOT, {len(ours)} here"]
    found = []
    for (depth, core, buffers), (here, told, drawn) in zip(theirs, ours, strict=True):
        differs = told_apart(core, told) + ([] if depth == here else ["its depth"])
        if buffers is not None and core["fName"].removesuffix(" [P]") in cut:
            differs = _fill_differs(buffers, drawn)
        elif buffers is not None:
            differs += _buffers_differ(buffers, drawn, core["fName"] in unordered)
        found += [f"{core['_typename']} {core['fName']!r}: {one}" for one in differs]
    return found
