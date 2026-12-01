"""Drawing a widget tree as HTML: one panel per widget, laid out as the macro nested it.

A PNG needs a toolkit and a window system; a file a browser can open needs neither. The HTML
backend is the one that always works where plotly or bokeh is installed, and it keeps the nesting
a macro wrote rather than flattening it.
"""

from __future__ import annotations

from typing import Any

from .tree import Node

__all__ = ["available", "render"]

#: What one kind of widget looks like: the CSS a panel is drawn with.
STYLE = {
    "button": "background:#e8e8f0;border:1px solid #404060;border-radius:3px;padding:4px 10px;",
    "slider": "background:#dfe6f2;border:1px solid #40607f;height:18px;",
    "frame": "border:1px dashed #808080;padding:6px;margin:4px;",
}


def available() -> bool:
    """True when plotly is installed, which is what draws the panels' captions."""
    import importlib.util

    return importlib.util.find_spec("plotly") is not None


def _style(node: Node) -> str:
    """The CSS for one node, chosen by what kind of widget it is."""
    lowered = node.kind.lower()
    for key, css in STYLE.items():
        if key[:-2] in lowered:
            return css
    return STYLE["frame"]


def _pad_image(canvas: Any) -> str:
    """The pad as the page carries it: a turning plotly figure where the option asked
    for three dimensions, and its own renderer's pixels as a ``data:`` URL otherwise."""
    from . import pads

    if pads.deep(canvas):
        return pads.page(canvas, full_html=False)  # LEGO, SURF, ISO: the one div that turns
    import base64
    import os
    import tempfile

    path = os.path.join(tempfile.mkdtemp(), "pad.png")
    canvas.SaveAs(path)
    with open(path, "rb") as handle:
        encoded = base64.b64encode(handle.read()).decode()
    return f'<img alt="pad" src="data:image/png;base64,{encoded}">'


def _panels(node: Node, depth: int = 0) -> str:
    """The nested HTML for one node and everything inside it."""
    size = f"width:{node.width}px;height:{node.height}px;" if node.width else ""
    caption = node.text or node.kind
    inner = _pad_image(node.canvas) if node.canvas is not None else ""
    inner += "".join(_panels(child, depth + 1) for child in node.children)
    return (f'<div class="w" data-kind="{node.kind}" style="{_style(node)}{size}">'
            f'<span class="c">{caption}</span>{inner}</div>')


def render(node: Node, path: str) -> str:
    """Write the layout as a self-contained HTML page, returning the path written."""
    document = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>{node.kind}</title>
<style>
body{{font-family:system-ui,sans-serif;background:#f7f7fa;color:#202030;margin:16px}}
.w{{display:inline-block;vertical-align:top}}
.c{{font-size:12px;display:block;padding:2px}}
</style></head>
<body>{_panels(node)}</body></html>
"""
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(document)
    return path
