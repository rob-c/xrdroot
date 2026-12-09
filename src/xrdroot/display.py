"""``.plot()`` and what a notebook shows, for everything that is drawn.

A histogram, graph, profile, efficiency, stack, multigraph and function all
draw the same way, through :mod:`xrdroot.plot`, which is imported the first
time something is drawn or shown rather than when the library is.
"""

from __future__ import annotations

from typing import Any, cast

from pyhist.display import Displayed, use_display_hooks

from .notebook import _preformatted
from .plugins import lookup, require

__all__ = ["Displayed"]


def _plot_hook(
    obj: Any, ax: Any = None, backend: str | None = None, option: str = "", **style: Any
) -> Any:
    return require("display.plot")(obj, ax, backend, option, **style)


def _html_hook(obj: Any) -> str:
    figure = lookup("display.html")
    return _preformatted(repr(obj)) if figure is None else cast(str, figure(obj))


use_display_hooks(_plot_hook, _html_hook)
