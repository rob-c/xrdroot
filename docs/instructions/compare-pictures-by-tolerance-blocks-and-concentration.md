---
title: "Compare pictures by tolerance, blocks and concentration"
kind: "instruction"
summary: "tools/tutorials/pixels.py compares pictures on per-pixel tolerance, worst 8x8 block and how concentrated the difference is — a single similarity score hides a moved label."
tags: [graphics, testing, pixels, tolerance, tutorials]
created: "2026-11-29T03:35:37.098Z"
updated: "2026-11-29T03:35:37.098Z"
---
A single similarity score cannot tell a drawing that is uniformly one shade off from one where a label moved two pixels — both can score 0.95. `tools/tutorials/pixels.py` measures the second thing explicitly: per-pixel channel deltas with a tolerance, the fraction outside it, the worst 8×8 block, and **how much of the difference sits in one place**, which is the number that separates anti-aliasing from a moved label.

```bash
python -m tools.tutorials.pixels ORACLE.png XRDROOT.png [--tolerance 2] [--allowed 0.002] \
    [--block 8] [--block-allowed 0.25] [--hard 64]
# same
#   pixels off: 0.0000%
#   worst delta: 0, mean 0.0
#   worst block: 0% at 0,0
#   in one block: 0% of the difference
```

```mermaid
flowchart LR
    A["two pictures, decoded to uint8 RGB"] --> B{"same size?"}
    B -->|no| X["different: sizes … differ"]
    B -->|yes| C["delta = max channel difference per pixel"]
    C --> D["fraction above tolerance"]
    C --> E["worst 8x8 block"]
    C --> F["share of the difference in one block"]
    D --> G{"inside every margin?"}
    E --> G
    F --> G
```

## The margins, and why each exists

| margin | default | catches |
|---|---|---|
| `tolerance` | 2 / 255 | rounding and anti-aliasing are *not* differences |
| `allowed` | 0.2 % of pixels | a whole panel in the wrong colour |
| `hard` | 64 / 255 | one wild pixel (a stray marker, an off-by-one coordinate) |
| `block` + `block_allowed` | 8×8, 25 % | text that moved a couple of pixels |
| `concentration` (+ `spot`) | 40 % of the difference in one block, above 8 pixels | the same, when the difference straddles several blocks |

Every broken rule is reported, not just the first: `a pixel differs by 255; 1.9531% of pixels are off`. A verdict that names one cause and hides the others sends the reader to the wrong place.

## What the tests pin

Nine cases in `tests/test_tools_tutorials_pixels.py`: identical pictures; a two-unit shade difference (inside the margin); a label shifted two pixels (fails, worst block ≥ 25 %, concentration ≥ 15 %); one wild pixel (fails the hard limit); different sizes (named); a globally wrong colour (fails the fraction); the CLI's verdict and exit code; greyscale and 0–1 float images decoded to three channels; and a picture too small for one block reporting no block rather than failing.
