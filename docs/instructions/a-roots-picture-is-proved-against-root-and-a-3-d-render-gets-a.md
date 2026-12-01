---
title: "A ROOT picture is proved against ROOT, and a 3-D render gets a measured floor"
kind: "instruction"
summary: "Draw the reference PNG with the ROOT oracle in batch mode, name it after the version in tests/data, and assert both a golden render and a measured SSIM floor when the picture is not pixel-identical (LEGO2Z: 0.815)."
tags: [canvas, compare, oracle, ssim, lego, reference-image, tests]
created: "2026-11-30T16:53:39.594Z"
updated: "2026-11-30T16:53:39.594Z"
---
A picture that claims to be ROOT's must be proved against ROOT's own bytes, and the repository already has the shape for it: a PNG named after the ROOT version in `tests/data/`, a row in `tests/data/README.md` saying what it is for, and a test that compares with `xrdroot.pyroot.graphics.compare.compare_images` (SSIM, 1.0 for identical). Two-dimensional canvases and geometry are held to **pixel equality**; a shaded three-dimensional view is not, and the difference is measured rather than papered over.

```text
~/.local/root-oracle/bin/root -l -b -q /tmp/lego2z.C     # writes /tmp/lego2z-root-6.40.png
cp /tmp/lego2z-root-6.40.png tests/data/                 # named for the ROOT version
python -c "…compare_images('tests/data/lego2z-root-6.40.png', ours)…"   # 0.815 for LEGO2Z
```

## The macro that draws the reference

Batch mode, a fixed canvas size, a histogram built from a formula so nothing is random:

```cpp
void lego2z() {
   gROOT->SetBatch(kTRUE);
   TH2F h("h2lego", "", 10, 0.0, 10.0, 10, 0.0, 10.0);
   for (int i = 1; i <= 10; ++i)
      for (int j = 1; j <= 10; ++j)
         h.SetBinContent(i, j, 1.0 + 0.5 * h.GetXaxis()->GetBinCenter(i)
                                + 0.25 * h.GetYaxis()->GetBinCenter(j));
   TCanvas c("c", "c", 700, 500);
   h.Draw("LEGO2Z");
   c.SaveAs("/tmp/lego2z-root-6.40.png");
}
```

The Python side builds the same histogram by `SetBinContent` on a `ROOT.TH2F` — not from the engine `Histogram`, which has no `Draw`.

## What the measurement said, and what the test therefore asserts

`LEGO2Z` agrees with ROOT at **SSIM 0.815**: the same blocks and colour scale, differing in antialiasing and in how the palette interpolates across a face. So `tests/test_canvas_lego_against_root.py` asserts two separate things — a golden render (two renders compare at exactly 1.0, catching a silent change) and a **floor** of 0.80 against ROOT's PNG, with the 0.815 measurement in the docstring and the README. Pixel equality on a shaded 3-D view is not achieved and is not claimed; the docstring says lowering the floor is not how that gap would be closed.

## Two traps

`compare_images` resizes to the smaller picture, so a different canvas size is not a failure — assert the geometry separately. And writing the README row through `busybox sh -c` with backticks lets the shell eat them: `|  | ROOT 6.40.04's own  of a 10x10 histogram…`. Write the row with the editor, not a one-liner.
