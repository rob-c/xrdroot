"""ROOT 7's event display, ``ROOT::Experimental::REve...``: its scenes, built and never shown.

``REveManager::Create`` makes a display whose pages a web browser shows. In batch mode, which is
how xrdroot runs, ROOT builds everything and serves it to nobody, and so does this: elements with
their numbers, their buffers and what a page would be told of them, tracks through a field,
projections, calorimeters, collections of a macro's own objects. The drawing itself is arithmetic
that names no class of ROOT's, and is :mod:`xrdroot.eve`.
"""

from __future__ import annotations

from typing import Any

from . import (
    aunts,
    calo,
    calodata,
    collections,
    compound,
    digits,
    element,
    extracts,
    geoshape,
    geotop,
    linesets,
    manager,
    palette,
    points,
    polyshape,
    projected,
    projections,
    propagator,
    proxies,
    scene,
    selection,
    solids,
    tables,
    tracks,
    trans,
    vectors,
)

#: The modules whose classes are ROOT's, each with its own list of them.
_PARTS = (aunts, calo, calodata, collections, compound, digits, element, extracts, geoshape,
          geotop, linesets, manager, palette, points, polyshape, projected, projections,
          propagator, proxies, scene, selection, solids, tables, tracks, trans,
          vectors)  # fmt: skip

#: Every class of the display, by the name it has in ``ROOT::Experimental``.
EXPERIMENTAL: dict[str, Any] = {
    name: getattr(part, name) for part in _PARTS for name in part.__all__ if name.startswith("RE")
}

__all__: list[str] = []  # nothing of it is in ROOT's global namespace

REveManager = manager.REveManager
live_manager = element.live_manager


def found(name: str) -> Any:
    """What ``ROOT::Experimental`` has under a name of the display's, or ``None``: one of its
    classes, or ``gEve``, the display there is."""
    if name == "gEve":
        return live_manager() if live_manager() is not None else _Unmade()
    return EXPERIMENTAL.get(name)


class _Unmade:
    """``gEve`` before ``REveManager::Create``: false, and nothing can be asked of it."""

    def __bool__(self) -> bool:
        return False

    def __getattr__(self, name: str) -> Any:
        raise AttributeError(f"gEve is null - REveManager::Create has made no display - so it "
                             f"has no {name}")  # fmt: skip

