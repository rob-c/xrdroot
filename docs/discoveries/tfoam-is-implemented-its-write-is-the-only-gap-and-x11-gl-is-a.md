---
title: "TFoam is implemented; its Write and the X11/GL backend are two different jobs"
kind: "discovery"
summary: "TFoam sampling already works; only TFoam::Write is missing (a donor-winfo job). X11/OpenGL is a window+GL subsystem, not a lifted refusal, and the oracle cannot compare window output."
tags: [tfoam, x11, opengl, gui, streamer]
created: "2026-11-29T16:02:24.237Z"
updated: "2026-11-29T16:02:24.237Z"
---
`TFoam` is already implemented — sampling works — and the only real gap is `TFoam::Write`, which needs a donor round for ROOT's own `Streamer` layout rather than more sampling code. The X11/OpenGL "backend" is not a refusal to lift: xrdroot draws pictures with its own rasteriser and has no X11 or GL client at all.

```bash
rg -ln "TFoam" src/xrdroot                     # mathfit.py + roofit/generation/{foam,foamcells,foamverbosity,acceptreject}.py
rg -n "class TFoam" -A20 src/xrdroot/pyroot/mathfit.py   # line 472: name ctor, SetRho, Initialize, MakeEvent, GetMCvect/GetMCwt, Finalize, GetIntegMC, GetWtParams
rg -n "TFoam" src/xrdroot/pyroot/mathfit.py | sed -n '/638/p'   # the writer's refusal, about Streamer() not sampling
```

```mermaid
flowchart LR
    A["TFoam"] --> B["sampling: implemented (roofit/generation/foam*.py)"]
    A --> C["Write: refused — ROOT streams internal cell tables"]
    C --> D["donor round: winfo layout + writer tables"]
    E["X11/OpenGL"] --> F["canvas/ already computes ROOT's pixels"]
    E --> G["no X11 client, no GL context in pure Python + NumPy"]
    G --> H["would need pyvista/VTK or Qt window + TGL scene graph + TEve"]
```

## What TFoam still needs

`TFoam::Write` — the four-step recipe: harvest a donor `TFoam` written by ROOT 6.40.04 into `winfo.INFOS`, add the writer layout, verify `tools/io_matrix` reads ROOT's file and ROOT reads ours. Nothing about the sampler changes. A claimed "multi-dimensionally correlated sampling" gap was checked this session and could **not** be substantiated in the code, so do not code against it without a failing tutorial first.

## Why X11/OpenGL is a subsystem, not a switch

XQuartz/XMing provide an X *server*; ROOT's X11 backend is C++ linking `libX11` and `libGL`. xrdroot renders canvases itself in `src/xrdroot/canvas/` and never opens a window. Displaying that output needs a toolkit window (pyvista/VTK or Qt/matplotlib), event routing back onto pads for `TExec`, a `TGL*` scene graph with picking for `TGLViewer`, and `TEve*` on top — while keeping the headless record-and-do-nothing path that every gtest depends on. The oracle cannot validate it: the harness runs ROOT in batch, so there is no window output to compare against.
