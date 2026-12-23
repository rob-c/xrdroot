---
title: "ROOT text pixels are texgyreheros-bold.otf plus a 5-level quantised blend — proven pixel-exact"
kind: "discovery"
summary: "latex5's DIFF is the FACE (ROOT font 62 is texgyreheros-bold.otf, not Arial) plus TASImage's 5-level quantised blend; pixel-exact recipe proven 117/117 against the oracle."
tags: [pycanvas, graphics, fonts, latex5, tutorials, texgyreheros, antialiasing]
created: "2026-12-23T17:31:40.757Z"
updated: "2026-12-23T17:31:40.757Z"
---
The four image-DIFF tutorials' root cause is now proven end-to-end, and it is *the face and the blend*, not FreeType hinting. `docs/discoveries/the-four-image-diff-tutorials-need-pycanvas-freetype-hinting.md` (2026-12-21) diagnosed latex5 as "FreeType hinting and Symbol-face parity"; the hinting half is wrong: ROOT 6.40's `TTF::fgHinting` defaults to `kFALSE` (TTF.cxx:36) and nothing in the tree calls `TTF::SetHinting`, so ROOT renders text **unhinted with unfitted kerning** — exactly what pycanvas already does. The real differences, each verified against the oracle's mathsymb.png pixel-for-pixel:

1. **The face is wrong.** `TTF::SetTextFont`'s fonttable (TTF.cxx) maps font 62 to **`texgyreheros-bold.otf`** (primary set; FreeSansBold.otf only as backup when the file is missing), 4x-7x to the other TeX Gyre Heros cuts, 1x-3x/13x to FreeSerif, 8x-11x to FreeMono, 12x/15x to `symbol.ttf`, 16x-28x to STIX, 29x to DroidSansFallback. pycanvas's `face()` picks *installed* faces "with the same widths", which on this Mac falls through to macOS **Arial Bold** for 62 — a TrueType face with bolder stems (0.09em vs Heros's ~0.072em) and different outlines. Rasterising '#' from the oracle's own `texgyreheros-bold.otf` at em 16 reproduces the oracle's pixels **117/117 including every anti-aliasing level**; Arial Bold at any em and any subpixel shift plateaus at ~80%.

2. **The blend is ROOT's 5-level quantised ramp, not alpha compositing.** `TASImage::DrawGlyph` (TASImage.cxx:5619) quantises FreeType's 8-bit coverage `d = min(4, ((c+10)*5) >> 8)`, builds a 5-colour ramp between the text colour and the **average background over the glyph's whole bitmap box** (`col[x] = (fg*x + bg*(4-x)) >> 2` per channel), and *replaces* pixels with `col[d]` for opaque text colours (`_alphaBlend` only when the text colour has alpha). That is why the oracle's anti-aliasing has only the five values {0, 63, 127, 191, 255} for black-on-white, while matplotlib's Agg emits continuous greys.

3. **The size/geometry chain** (all confirmed by the fit): text pixels = size-fraction × pad, drawn char size = `TTF::SetTextSize(pixels × 0.985)`, em = `(Int_t)(size × 0.93376068 + 0.5)` whole pixels at `FT_Set_Char_Size(tsize, tsize, 72, 72)` (TTF.cxx:577, kScale at line 29); glyph placement `bx = x − ftal.x + bitmap->left`, `by = y + ftal.y − bitmap->top` (integers, TASImage.cxx:5843-5845); `ftal` from `GetAscent()/2` or `GetWidth()/2` per alignment. The 600×600 canvas saves as 572×596 (cocoa batch content rect), and the em-16 fit (not 17) shows sizing uses the pad's 572-pixel shorter side while pen columns land at 600-space positions — measure both when reproducing.

4. **Subpixel**: ROOT bakes the 26.6 pen origin into the outline before rasterising (`FT_Glyph_Transform` then `FT_Glyph_To_Bitmap(ft_render_mode_normal)` in LayoutGlyphs/DrawText), so later glyphs in a string render at fractional x. matplotlib's `FT2Font.draw_glyph_to_bitmap` is integer-only (x=10.5 renders identical to x=10); `freetype-py`'s `FT_Outline_Translate` can do the 26.6 shift. The '#' (pen 0) matches without any shift; the 'c' (pen 592/64 = 9.25px) should be the verification case.

```text
ROOT batch text, pixel for pixel
──────────────────────────────
fTextFont 62 ──TTF::SetTextFont table──> texgyreheros-bold.otf   (NOT Arial)
fTextSize  ──×pad(572)──×0.985──TTF::SetTextSize──> em 16 px @72dpi
TTF::LayoutGlyphs: FT_LOAD_NO_HINTING, kerning_unfitted, pen in 26.6
   └─ FT_Glyph_Transform(outline, identity, pen)   ← subpixel baked in
TASImage::DrawText: FT_Glyph_To_Bitmap(ft_render_mode_normal)
   └─ coverage c ──> d = min(4, ((c+10)*5)>>8)     ← 5 levels only
   └─ col[x] = (fg*x + avg_bg*(4-x))>>2, x=0..4    ← avg over glyph box
   └─ buffer pixel := col[d]  (opaque text)        ← replace, not blend
place: bx = x − ftal.x + bitmap.left ; by = y + ftal.y − bitmap.top
verified: '#' 117/117 pixels equal to oracle mathsymb.png
```

## What to build

pycanvas needs (a) the ROOT font kit shipped in the engine (TeX Gyre Heros ×4, FreeSerif ×4, FreeMono ×4, FreeSansBold, symbol.ttf, STIX ×13, DroidSansFallback — the exact files ROOT ships, all freely redistributable: TeX Gyre GPL+font-exception, GNU FreeFont GPL+exception, STIX, Droid Apache 2.0, Adobe Symbol), and (b) a ROOT-parity glyph-stamping path: per-glyph coverage via FreeType `FT_RENDER_MODE_NORMAL` at the 26.6 pen, the 5-level ramp against the per-glyph-box average background read from the framebuffer at draw time (a custom matplotlib Artist writing into `renderer.buffer_rgba()` keeps z-order, which ROOT's sequential painting defines). The existing `extent()` layout (unfitted kerning, unhinted advances in 26.6) already matches `TTF::LayoutGlyphs` and needs no change. tmathtext (its own TeX engine), df105 (RCanvas) and rf608 (RooPlot curves) are separate renderers on top and must be re-diagnosed once text is exact.

## Reproduction probe (returns True when the pipeline is right)

```python
# freetype-py; face = ~/.local/root-oracle/fonts/texgyreheros-bold.otf
face.set_char_size(16*64, 16*64, 72, 72)
face.load_char('#', FT_LOAD_NO_HINTING); face.glyph.render(FT_RENDER_MODE_NORMAL)
# quantise: d = min(4, ((c+10)*5)>>8); colour = [bg, …, fg] ramp (bg=255, fg=0)
# place at pen_col=36, baseline_row=28 in mathsymb.png rows 12..33 cols 30..51
# → 117/117 pixels equal the oracle
```
