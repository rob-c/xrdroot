---
title: "The four image-DIFF tutorials need pycanvas FreeType hinting and Symbol-face parity"
kind: "discovery"
summary: "latex5/tmathtext/df105/rf608 image DIFFs are FreeType hinting and Symbol-face parity in pycanvas; Arial Bold already matches ROOT exactly."
tags: [pycanvas, graphics, fonts, hinting, latex5, tutorials]
created: "2026-12-21T04:31:39.032Z"
updated: "2026-12-21T04:31:39.032Z"
---
The four image DIFFs among the tutorials baseline's eight (`latex5.C` similarity 0.9417, `tmathtext.C` 0.801, `df105.py` 0.727, `rf608_fitresultaspdf.py` 0.668, threshold 0.95) are font-rendering fidelity work in the pycanvas engine, now characterised. In `latex5` the canvas text (font 62) already resolves to macOS "Arial Bold.ttf", which is *metrically identical* to ROOT's own `arialbd.ttf` — every glyph bbox and advance of "#club" matches exactly — so the face chain in `pycanvas/fonts.py` is not the problem for plain text. What remains is ±1-pixel placement and anti-aliasing differences on nearly every glyph: ROOT rasterises through FreeType with its own hinting and load flags, pycanvas through matplotlib's FT2Font with `hinting_factor=1` and its own rasteriser, and at 16 px em that moves glyph edges by a pixel everywhere — 7.7 % of `mathsymb.png`'s pixels differ, which the harness's `strict_comparer` (tolerance 2/255, at most 0.2 % of pixels beyond it, worst-8×8-block share) will not forgive. The symbol fallbacks differ more grossly: ROOT's `symbol.ttf` draws ♣ at 5.5 px wide (advance 448/64) while macOS "Symbol" — which the chain picks by family name — draws it 11.5 px wide (advance 768/64), and matplotlib's bundled STIXGeneral.ttf is not ROOT's STIX `.otf` cut either.

## What to do

The path to passing is pycanvas renderer parity with ROOT's FreeType pipeline: the same load flags and hinting mode as `TTF::LayoutGlyphs`, and a Symbol face whose glyphs match ROOT's `symbol.ttf` (which may need metric data or a face shipped with the engine, as Arial cannot be). Each tutorial then needs pixel-by-pixel verification against the oracle's PNGs, which live in the content-addressed oracle cache (`~/.cache/xrdroot-tutorials/oracle/6.40.04/<sha>/files/`). `tmathtext.C` is a different renderer again (ROOT's TMathText TeX engine), and `df105`/`rf608` add RCanvas and RooPlot paths on top.

```text
tutorial         symptom                     root cause layer
latex5.C         0.9417  glyphs ±1px, ♣ 2x wide   FreeType hinting + Symbol face
tmathtext.C      0.801   TeX engine output     TMathText renderer (pycanvas)
df105.py         0.727   RCanvas render        RCanvas path (pyroot/rcanvas)
rf608….py        0.668   RooPlot curves        RooPlot draw path
                  │
   knobs: pycanvas/fonts.py FONTS/SYMBOL/face_of (faces),
   fonts.py face_file/extent + text.py glyphs (hinting, em),
   pycanvas/latex.py (TLatex::Analyse layout)
   targets: ~/.local/root-oracle/fonts/ (ROOT's arialbd.ttf,
   symbol.ttf, STIX*.otf); verdicts by
   tools/tutorials/compare.py image_similarity
```
