"""``TFile::Map``: every record of a file in the order they lie in it, gaps and all.

ROOT walks the file from its first record, reading each key's header and stepping over as many
bytes as it says it takes - or, for a gap, the negative number it was left with. It asks the
list of keys nothing, which is what makes the map worth printing when the two disagree.
"""

from __future__ import annotations

import math
import struct
from collections.abc import Iterator
from typing import Any, NamedTuple

from ...errors import UnsupportedFeatureError
from ...file import single

__all__ = ["print_map"]

#: How much of a record ROOT reads to find what it is: its key, if the names are not long.
HEADER = 512
#: A key's front: its length, version, unpacked length, date, own length and cycle.
FRONT = struct.Struct(">ihiIhh")
#: The key version above which its two places in the file are eight bytes each.
WIDE = 1000


class _Node(NamedTuple):
    """One record: where it is, how long, and what its key says - nothing, for a gap."""

    at: int
    nbytes: int
    objlen: int = 0
    datime: int = 0
    keylen: int = 0
    classname: str = ""
    name: str = ""
    title: str = ""


def print_map(reading: Any, option: str = "") -> None:
    """``TFile::Map(option)``: ``"forcomp"`` leaves the dates out and shows the keys' and
    objects' lengths, to set two files side by side; ``"extended"`` adds names and titles."""
    if reading is None:
        raise UnsupportedFeatureError(
            "TFile::Map walks the records of a file open for reading; close this one, which "
            "is still being written, and open it again to see its map."
        )
    asked = str(option).lower()
    compare, extended = "forcomp" in asked, "extended" in asked
    end = _header(reading._source)[0]
    width = int(math.log10(end) + 1) + 1
    datime = 0
    for node in _nodes(reading._source):
        datime = node.datime
        extra = f" name: {node.name:<16}  title: {node.title}" if extended else ""
        print(_compared(node, width, extra) if compare else _dated(node, width, extra))
    if compare:
        print(f"At:{end:<{width}}  N={1:<8} K=    O=          {'END':<14}")
    else:
        print(f"{_when(datime)}  At:{end:<{width}}  N={1:<8}  {'END':<14}")


def _keyless(node: _Node) -> str:
    """What is said of a place with no key: a gap, or a length of nothing, which is an error."""
    what = "G A P===========" if node.nbytes else "E R R O R======="
    return f"Address = {node.at}\tNbytes = {node.nbytes}\t====={what}"


def _dated(node: _Node, width: int, extra: str) -> str:
    if not node.classname:
        return _keyless(node)
    factor = f"CX = {_factor(node):5.2f}" if _packed(node) else " " * 10
    front = f"{_when(node.datime)}  At:{node.at:<{width}}  N={node.nbytes:<8}"
    return f"{front}  {node.classname:<14} {factor} {extra}"


def _compared(node: _Node, width: int, extra: str) -> str:
    if not node.classname:
        return _keyless(node)
    factor = f"CX = {_factor(node):5.2f}" if _packed(node) else "CX =  1   "
    front = f"At:{node.at:<{width}}  N={node.nbytes:<8} K={node.keylen:<3} O={node.objlen:<8}"
    return f"{front}  {node.classname:<14} {factor} {extra}"


def _packed(node: _Node) -> bool:
    """Is the object compressed: shorter in the file than it is unpacked?"""
    return node.objlen != node.nbytes - node.keylen


def _factor(node: _Node) -> float:
    return float(single(single(node.objlen + node.keylen) / node.nbytes))


def _when(datime: int) -> str:
    """``TDatime::GetDateTime``: the packed word as ``yyyymmdd/hhmmss``."""
    year, month, day = (datime >> 26) + 1995, datime >> 22 & 15, datime >> 17 & 31
    hour, minute, second = datime >> 12 & 31, datime >> 6 & 63, datime & 63
    return f"{year * 10000 + month * 100 + day}/{hour * 10000 + minute * 100 + second:06d}"


def _header(source: Any) -> tuple[int, int, dict[int, str]]:
    """Where a file ends and its first record begins, and the records with names of their own:
    the free list, the streamer information and the list of keys."""
    front = source.read(0, 100)
    version, begin = struct.unpack_from(">ii", front, 4)
    form = ">qqiiiBiq" if version >= 1000000 else ">iiiiiBii"
    found = struct.unpack_from(form, front, 12)
    end, free, info = found[0], found[1], found[7]
    record = source.read(begin + found[4], 60)  # past the file's own key, name and title
    wide = struct.unpack_from(">h", record, 0)[0] > WIDE
    # past the version, two dates and two lengths, a directory keeps its own place, its
    # mother's and its keys'
    keys = struct.unpack_from(">qqq" if wide else ">iii", record, 18)[2]
    return end, begin, {free: "FreeSegments", info: "StreamerInfo", keys: "KeysList"}


def _nodes(source: Any) -> Iterator[_Node]:
    """``ROOT::Detail::TKeyMapIterable``: the records one after another, until the end or a
    place that says it is of no length at all, past which nothing can be found."""
    end, at, named = _header(source)
    while at < end:
        node = _node(source.read(at, min(HEADER, end - at)), at)
        yield node._replace(classname=named.get(at, node.classname))
        at = at + abs(node.nbytes) if node.nbytes else end


def _node(header: bytes, at: int) -> _Node:
    nbytes = struct.unpack_from(">i", header, 0)[0]
    if nbytes <= 0:
        return _Node(at, nbytes)
    _, version, objlen, datime, keylen, _cycle = FRONT.unpack_from(header, 0)
    place = FRONT.size + (16 if version > WIDE else 8)
    words = []
    for _ in range(3):
        word, place = _string(header, place)
        words.append(word)
    return _Node(at, nbytes, objlen, datime, keylen, *words)


def _string(header: bytes, place: int) -> tuple[str, int]:
    """A ``TString`` in the header, or as much of it as was read, and where the next one is."""
    length = header[place] if place < len(header) else 0
    start = place + 1
    if length == 255:
        length, start = struct.unpack_from(">I", header, start)[0], start + 4
    return header[start : start + length].decode("utf-8", "replace"), start + length
