---
title: "A QPixmap and a QImage rasterise antialiased polygons differently"
kind: "gotcha"
summary: "Compare grab() with grab() and render_image with render_image: antialiased polygons rasterise differently into a QPixmap and a QImage, and QImage equality also compares the format."
tags: [qt, pyside6, painting, testing, gui]
created: "2026-12-02T18:25:23.225Z"
updated: "2026-12-02T18:25:23.225Z"
---
A `QWidget`'s `grab()` hands back a `QPixmap`, and painting the same code into a `QImage` can differ by a pixel on every antialiased polygon edge, so two renderings of one picture are not equal even when the painter is. Expect this when writing pixel tests for the workbench's pad.

## What the difference is, and what it is not

Painting the same `paint_plot` twice — once into a `QImage(900, 600, Format_ARGB32)` and once into a `QPixmap` of the same size — gives byte-identical images for a histogram and 1,388 differing pixels for a 30×30 lego. Only antialiased *polygons* differ: rectangles, lines drawn from integer coordinates and unantialiased fills agree exactly, and so do gradients (a `QLinearGradient` was the one thing that differed for a heat map, by one unit per channel).

So a test that asserts "what is on the screen is what `render_image` writes" is a claim about two rasterisers, not about the painter. It holds for `HIST`, `E1`, `COLZ` (bar the palette axis) and `SCAT`, and does not hold for `LEGO2`, `SURF1`, `P`, `PCOL`.

```mermaid
flowchart LR
    A["paint_plot(painter, plot, look)"] --> B{"paint device"}
    B -->|"QImage"| C["render_image, thumbnail"]
    B -->|"QPixmap"| D["widget.grab()"]
    C --> E["antialiased polygons: one coverage"]
    D --> F["antialiased polygons: another coverage"]
    E --> G["1388 pixels apart on a lego, 0 on a histogram"]
    F --> G
```

## What to do instead

- Compare `grab()` with `grab()`: "drawn at once" is the same picture a moment later, and "mid-way differs from both ends" needs no second rasteriser.
- Compare `render_image` with `render_image`: that is the painter's own output and it is exact.
- For the "the screen equals `render_image`" claim, use a picture whose drawing is rectangles and lines (`HIST` is the natural one), where the two do agree.
- Convert the pixmap before comparing — `grab().toImage()` is `RGB32` and `render_image` is `ARGB32`, and Qt's `QImage.__eq__` compares the format: `grab().toImage().convertToFormat(QImage.Format.Format_ARGB32)`, otherwise the comparison fails before any pixel is looked at.

## The same trap in a drag

`QTest` presses and moves are delivered through the widget's backing store, which is the pixmap path: a test that grabs the widget *during* a drag and compares it with `render_image` fails for the turned kinds for this reason alone. `tests/test_gui_qtbench_plot.py` keeps a `grabbed()` helper that does the conversion, and `tests/test_gui_qtbench_plotpictures.py` compares one `render_image` with another.
