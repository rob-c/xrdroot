"""What ``Draw`` does, which is whatever the graphics part of the kit says it does.

``TObject::Draw`` puts an object on the current pad. Pads are another part of
the kit's business, and may not be installed; until one installs a hook with
:func:`set_draw_hook`, drawing remembers what was drawn with which option in
:data:`DRAWN` and does nothing else - which is what ROOT in batch mode with
no canvas saved amounts to.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

__all__ = ["DRAWN", "draw_fitted", "draw_hook", "set_draw_hook", "set_pad_update",
           "set_pad_refresh", "update_pad"]  # fmt: skip

#: Every ``(object, option)`` drawn while no hook is installed, in order.
DRAWN: list[tuple[Any, str]] = []

Hook = Callable[[Any, str], Any]


def _remember(obj: Any, option: str) -> None:
    """The hook there is until another is installed: note what was drawn."""
    DRAWN.append((obj, option))


_installed: list[Hook] = [_remember]


def draw_hook(obj: Any, option: str = "") -> Any:
    """Draw ``obj`` with ``option`` through the hook installed now."""
    return _installed[0](obj, option)


def set_draw_hook(fn: Hook | None) -> None:
    """Install ``fn`` as what ``Draw`` does; ``None`` puts back remembering."""
    _installed[0] = _remember if fn is None else fn


#: What ``gPad->Update()`` does: nothing until the graphics install the pads.
_pad_update: list[Callable[[], Any]] = [lambda: None]


def update_pad() -> None:
    """``gPad->Update()``: the current pad brought up to date, when there are pads at all.

    ``TH1::Browse`` and ``TLeaf::Browse`` draw and then update the pad, and they live
    below the graphics; this is the way down to it.
    """
    _pad_update[0]()


def set_pad_update(fn: Callable[[], Any] | None) -> None:
    """Install ``fn`` as what ``update_pad`` does; ``None`` puts back doing nothing."""
    _pad_update[0] = fn if fn is not None else (lambda: None)


#: Whether the current pad already draws an object, which is then marked to be painted
#: again: it never does until the graphics install the pads.
_refreshed: list[Callable[[Any], bool]] = [lambda obj: False]


def draw_fitted(obj: Any, option: str) -> None:
    """Draw a histogram just fitted, as ``TH1::Fit`` does, unless the current pad has it.

    A macro that only fits still finds its histogram and the curve on the canvas, and one
    that drew it first keeps the option it was drawn with and whatever else is in the pad.
    """
    if not _refreshed[0](obj):
        draw_hook(obj, option)


def set_pad_refresh(fn: Callable[[Any], bool] | None) -> None:
    """Install ``fn`` as what finds an object in the current pad; ``None`` finds nothing."""
    _refreshed[0] = fn if fn is not None else (lambda obj: False)
