---
title: "How xrdroot renders, and how much plotly and Qt could add"
kind: "architecture"
summary: "Rendering is three layers — plot backends over a Picture model, the canvas rasteriser, pyroot/graphics names; ROOT's 213-class Gui tier is absent, where PyQt adds most and plotly adds interactivity."
tags: [rendering, plotting, plotly, qt, canvas, architecture, roadmap]
created: "2026-11-30T14:45:55.390Z"
updated: "2026-11-30T14:45:55.390Z"
---
xrdroot draws in three layers that never import upward into the GUI: `plot/` (2 733 code lines) renders a library-agnostic `Picture` through matplotlib, plotly, bokeh or plain text; `canvas/` (5 531 code lines) is ROOT's own rasteriser for pixel fidelity — fonts, TLatex, gradients, LEGO/SURF, colour levels; `pyroot/graphics/` (4 489 code lines) carries ROOT's names (`TCanvas`, `TPad`, `TLegend`, `TPave*`, the `.C` macro writer) and installs `TObject::Draw`'s hook. No module in `src/` imports PyQt or PySide; `TVirtualX` is a recorded batch no-op, so ROOT's window system is a name that answers questions and draws nothing.

```mermaid
flowchart TD
  A["macro: h.Draw('COLZ')"] --> B["pyroot/graphics/hook.py<br/>AppendPad semantics"]
  B --> C{"ROOT-fidelity<br/>or library?"}
  C -->|"png/svg/pdf, pixels"| D["canvas/ rasteriser<br/>fonts · TLatex · gradients"]
  C -->|"plot(backend=...)"| E["plot/model.Picture"]
  E --> F["matplotlib"]
  E --> G["plotly"]
  E --> H["bokeh"]
  E --> I["text"]
  E --> J["notebook.figure()"]
  D -.-> K["Qt window (absent)"]
  G -.-> L["HTML / Dash (absent)"]
```

## How much of ROOT's drawing surface exists

`~/.cache/xrdroot-runs/api/api-coverage.json` (4 086 classes over 99 libraries) is the honest denominator:

| library | classes have / total | methods have / missing |
|---|---|---|
| Graf (TGraph, TF1 drawing) | 32 / 42 | 1 119 / 4 296 |
| Hist (TH1, TH2, TProfile drawing among the rest) | 61 / 149 | 7 511 / 13 136 |
| Gpad (TCanvas, TPad, TView) | 7 / 22 | 467 / 4 134 |
| Graf3d (TGraph2D, LEGO, SURF) | 25 / 34 | 1 517 / 2 460 |
| HistPainter (internal painters) | 0 / 7 | 0 / 535 |
| ROOTGpadv7 (RCanvas, RPad) | 26 / 44 | 118 / 244 |
| ROOTGraphicsPrimitives | 7 / 10 | 54 / 41 |
| **Gui (TG\*, TBrowser, TRootCanvas)** | **0 / 213** | **0 / 40 479** |
| FitPanel | 0 / 5 | 0 / 1 148 |

The user-facing 2-D path is the strong part; the **GUI tier is absent**, and that is the tier PyQt can supply. `plot/options.py` refuses 20 ROOT draw options in full sentences (`PIE`, `POL`, `CYL`, `SPH`, `PSR`, `TRI`, `GL`, `ARR`, `HBAR`, `SCAT`, `E5/E6`, `PADS`, `LOGX/Y/Z`, `[]`, `|>`, `>`).

## What Plotly buys, beyond parity

- The interactivity a rasteriser cannot have: hover with bin/entry context, box-zoom, legend toggling, `rangeslider`.
- **WebGL** for the sizes ROOT struggles with: `scattergl`/`heatmapgl` keep 10⁶-point graphs live.
- **Shareable output**: `plot/notebook.py`'s `figure()` already builds an HTML figure; `write_html` and a Dash wrapper turn an analysis into a URL.
- **Composition**: `make_subplots` with linked axes replaces `TPad` gymnastics, and `backends/__init__.py`'s `panels`/`joined` already model that.

## What PyQt buys, and the cheaper way to spend it

ROOT's GUI is 213 classes and 40 479 methods of `TG*` widget code. Reimplementing it verbatim is the wrong shape: the payoff is one modern window, not 40 000 methods. One `QMainWindow` per canvas, a widget that shows the existing `canvas/` output, and an editor that writes back through `gStyle`/`TStyle` covers what tutorials do interactively (`c1->Draw()`, `gPad->SetLogy()`, `TFitPanel`, `TRootBrowser`).

## Staged plan, each step with a check

| stage | what | acceptance |
|---|---|---|
| 1 | `TVirtualX` becomes a seam with a `Batch` implementation (today) and a `Qt` one | `gVirtualX.GetName() == "Qt"`; batch unchanged |
| 2 | `xrdroot.gui`: `QMainWindow` + `CanvasView` painting `canvas.render(...)`; menu-driven range/log edits write to the pad | a widget test opening, setting `logy`, saving a PNG and comparing with batch |
| 3 | Plotly HTML: `write_html`, hover templates with bin content, `rangeslider` on time axes | an HTML diff test on a fixed histogram |
| 4 | Dash adapter (`xrdroot[gui]`): one callback per pad, driving the same `Picture` | a headless Dash client redrawing after a range change |
| 5 | GUI tier as recording objects: `TRootCanvas`, `TRootBrowser`, `TFitPanel` answering state instead of refusing | the classes resolve and no test needs a display |
| 6 | 3-D: plotly `surface`/`mesh3d` behind `LEGO`/`SURF`/`TRI`, `canvas/` pixels as the reference | image comparison at the existing tolerance |

## Why this adds rather than imitates

ROOT's plot is a raster by construction; xrdroot's `Picture` is a data model with four renderers, so one draw call becomes a PNG for a paper, an interactive HTML for a talk, a Dash app for a shift crew, or a text table in a terminal — with `canvas/` still producing ROOT's exact pixels when a test demands them. Nothing in `plot/` imports Qt, so headless CI keeps working and the GUI stays a leaf, which is what keeps the component graph acyclic.
