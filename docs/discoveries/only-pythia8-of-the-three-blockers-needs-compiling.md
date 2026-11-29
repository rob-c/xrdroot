---
title: "Only PYTHIA8 of the three blockers needs compiling"
kind: "discovery"
summary: "TControlBar/TSlider are recording objects that flip five tutorials to PASS, pyzmq is a wheel, and pythia8 is the only real build — not on PyPI, so conda-forge or ./configure && make."
tags: [gui, zmq, pythia8, widgets, build]
created: "2026-11-29T03:30:36.366Z"
updated: "2026-11-29T03:30:36.366Z"
---
Of the three "platform blockers", only PYTHIA8 needs compiling: `pyzmq` installs as a universal2 wheel, and `TControlBar`/`TSlider` are widgets a macro **builds**, which a batch run never shows — so implementing them as recording objects flipping five tutorials from UNSUPPORTED to PASS.

```bash
pip install pyzmq                                   # pyzmq-27.3.0-…-macosx_10_15_universal2.whl
pip download --no-deps -d /tmp/py8 pythia8           # No matching distribution: it is not on PyPI
micromamba install -p ~/.local/pythia8 -c conda-forge --override-channels pythia8
# or build: ./configure --prefix=~/.local/pythia8 && make -j && make install   (PYTHIA 8.3 is C++-only)
python -m tools.tutorials run … --only geom/geodemo.C
```

```mermaid
flowchart LR
    A["TControlBar / TSlider"] --> B["objects a macro builds; no window in batch"]
    B --> C["geodemo, csgdemo, gldemos, hist007, hsumTimer: PASS"]
    D["pyzmq"] --> E["wheel, no compile"]
    F["pythia8"] --> G["not on PyPI: conda-forge package or ./configure && make"]
```

## What each needs

| item | reality |
|---|---|
| `TControlBar`, `TSlider` | implement as recording objects (`AddButton`, `SetRange`, `Show`, `Draw` doing nothing) plus `gROOT::SaveContext()`; five tutorials then pass against ROOT's output |
| ZMQ | `pip install pyzmq` — a well-supported wheel; wire it as an optional extra. ROOT 6.40's tutorial tree contains **no** ZMQ tutorial, so nothing to verify it against yet |
| `libEGPythia8` | **not on PyPI** (`from versions: none`); either the conda-forge `pythia8` package into its own prefix, or build the tarball — `gfortran` is absent but unnecessary, PYTHIA 8.3 being C++ |

## The batch-GUI rule

A widget that exists only to be clicked is not a reason to refuse a macro: construct it, record its state, draw nothing, and the macro's real physics still runs and still compares against ROOT — which is what `geodemo.C` and `hist007_TH1_liveupdate.C` do, and what turned five refusals into passes.
