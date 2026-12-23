---
title: "The tutorials' image similarity is the NumPy SSIM fallback, and latex5's loss is measurable window by window"
kind: "discovery"
summary: "The tutorials' image score is the NumPy 8×8-window SSIM fallback; latex5's 306 lost points are mostly ±1px hinting edges, reproducible offline without rerunning."
tags: [ssim, tutorials, image-comparison, latex5, graphics]
created: "2026-12-21T04:33:07.556Z"
updated: "2026-12-21T04:33:07.556Z"
---
The tutorials harness's image similarity is the NumPy SSIM fallback in `xrdroot/pyroot/graphics/compare.py` (8×8 windows, the window's mean over the picture; scikit-image is not installed in the session venv, so the fallback is what produced every recorded score). For `latex5` the number decomposes exactly: 5254 windows, mean 0.9417, so 306 "lost points" (1 − SSIM summed over windows) against the 263 the 0.95 threshold allows. The loss is spread across the whole text — x-bands lose 41/41/77/78/69 points left to right, so only about a quarter sits in the symbol column — and the worst windows (SSIM as low as −0.44, clustered at x≈312 and at the ∑/∫ glyphs at the bottom of column one) are the gross glyph-shape differences. Two consequences: no single fix (symbol face, operator sizing) can be assumed to reach 0.95 — the ±1px hinting edges carry most of the loss — and any experiment can be judged cheaply by computing window SSIM against the oracle PNG without rerunning the tutorial, since the harness's number is reproducible offline with `_windows` from that module.

## Reproducing the number offline

```text
PYTHONPATH=<worktree>/src python - <<'PY'
from xrdroot.pyroot.graphics.compare import _windows, C1, C2
# grey both PNGs, then per 8x8 window:
# ((2 mx my + C1)(2 cov + C2)) / ((mx^2+my^2+C1)(vx+vy+C2)), mean
PY
```

The two PNGs for latex5: the oracle's at `~/.cache/xrdroot-tutorials/oracle/6.40.04/7b5f50686ca83a57bfa9575005f654d59d8b3349698b800626fcbecbc2ea5bc8/files/mathsymb.png`, xrdroot's at the run directory's `xrdroot/visualisation/graphics/latex5.C/files/mathsymb.png`.
