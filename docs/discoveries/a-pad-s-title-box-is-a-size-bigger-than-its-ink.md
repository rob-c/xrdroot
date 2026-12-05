---
title: "A pad's title is boxed a size bigger than its ink, on a pad that fills its canvas"
kind: "discovery"
summary: "PaintTitle measures a title in a bare TLatex, whose default font 62 is bold, and draws it in gStyle's regular 42; where our bold face is a pixel short top and bottom, a plain title that fits its box is two pixels taller - 264 px against 236."
tags: [canvas, title, tlateg, oracle, tutorials, tree201]
created: "2026-12-05T23:00:02.745Z"
updated: "2026-12-05T23:00:02.745Z"
---
`THistPainter::PaintTitle` boxes a pad's title at `ht = 1.1*gStyle->GetTitleFontSize()`, grows it to `1.2*TLatex::GetYsize()`, and `TPaveText::PaintPrimitives` draws the text at `0.85*ht`. The `TLatex` is a bare one, so its default font 62 is bold, while the pave is filled in `gStyle`'s title font 42, regular: the box is measured in a face the title is not drawn in. Where no TeX Gyre Heros is installed, the bold Arial that stands in for it reports `hpx.GetRMS():hprof.GetMean()` two pixels shorter than ROOT's own bold face, and that is worth a tenth of the title: ROOT 6.40.04 draws it 264 pixels wide on 596x372, where Arial's ink alone gives 236.

## What the oracle shows

| case | title ink, ROOT | ink-only box |
|---|---|---|
| 596x372, a plain title that fits its box | 264 px, rows 6..23 | 236 px, rows 5..21 |
| 596x324, a third of a 600x1000 canvas | 208 px, rows 15..28 | 208 px, rows 15..28 (already right) |
| a formula title, `x^{4} - 5x^{3} + ...` on 396x372 | 170 px, rows 5..22 | 170 px (the scripts reach past any plain line) |
| a title clamped to 0.7 of a 696x472 pad | 434 px, rows 7..27 | 434 px (ROOT measures it at a size of its own) |

So the two pixels belong to a plain title that fits its box on a pad that fills its canvas, and to no other case: a divided pad's title is `0.85 * 1.1 * 0.05` of its height, a formula is measured by its scripts' extents, and a clamped title is measured and drawn at ROOT's own size. Measured, not derived: which of ROOT's own numbers decides it is not visible from the pictures.

```text
gStyle->GetTitleFontSize() = 0.05
        |
        v
THistPainter::PaintTitle ---> box ht = max(1.1*0.05, 1.2*GetYsize())   [GetYsize = ascent+descent]
        |                                    ^
        |                                    +-- a canvas' own pad: 2 px more than the ink
        |                                    +-- a divided pad: the ink alone
        v
TPaveText::PaintPrimitives --> text size = 0.85*ht --> drawn on the pad
```

## Where it lives here

- `src/xrdroot/pyroot/graphics/decorations.py`: `_title_size` is `PaintTitle`'s box, `_leading` gives the two pixels only for a plain title (`FORMULA` is what is not plain) that fits its `0.7` box on a pad whose `fXlowNDC`/`fYlowNDC`/`fWNDC`/`fHNDC` make it the canvas' own, and `_fills_canvas` answers that.
- `src/xrdroot/canvas/paves.py` (`_fitted`) already draws the pave's text at `0.85` of its row, as `PaintPrimitives` does; nothing there needed changing.
- `tests/test_pyroot_painting.py::test_a_title_is_drawn_a_size_bigger_on_a_pad_that_fills_its_canvas` prints both canvases and counts the title's ink columns - 264 and 208.
- `tests/test_pyroot_painting.py::test_a_formula_or_a_clamped_title_is_boxed_without_the_plain_one_s_leading` prints rf710's formula title and rs102's clamped one - 170 and 434.

## How to check it yourself

Draw the same titled `TH2F` with `~/.local/root-oracle/bin/python` on a fresh 600x400 canvas (after a warm-up canvas, so the bitmap is 596x372) and on pad 1 of a 600x1000 canvas divided 1x3; count the ink columns above the frame's top row. 264 and 208.
