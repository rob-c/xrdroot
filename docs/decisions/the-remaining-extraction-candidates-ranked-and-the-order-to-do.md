---
title: "The remaining extraction candidates, ranked, and the order to do them"
kind: "decision"
summary: "Ranked survey of what remains extractable after the twelve engine projects: pyrootfile first, then pybinned, pyquaf interpolation, phased pypdf, pytmva, pylinalg, pycost, rdf - and what stays"
tags: [engines, extraction, architecture, roadmap, planning]
created: "2026-12-03T12:44:33.555Z"
updated: "2026-12-03T12:44:33.555Z"
---
With pyrandom, pyquaf, pyformula, pycppstd, pycxx, pymaths, pyspectrum,
pygeom, pyrntuple, pyfoam, pyminuit, pyminuit2 and pyfumili out, the tree was
re-surveyed (line counts at HEAD 6658a696) for what is still worth pulling out
as an engine project. The answer, in the order the work should be done, is
below. The sizes are a snapshot; the ranking rationale is not.

```text
pyrootfile (file codec) ──► pybinned (hist algebra) ──► pyquaf +interp/smooth
        │                             │
        ▼                             ▼
  rdf's source/sink            pypdf (roofit core) ──► pytmva
  becomes cheap                roostats/histfactory follow
```

## The ranked candidates

1. **pyrootfile — the classic ROOT file codec (~18k lines)**: `file.py` (566),
   `buffer.py` (596), `streamers.py` (334), the writer family (`writer.py`
   2,595; `winfo.py` 7,720; `wtree.py` 1,627; `wbranch.py` 987; `wdeclared.py`
   994; `wdobjects.py` 981; `wcolumns/wmeasure/wobjects/wpacking/wclasses/
   wupdate` ~1,460), `compression.py` (396), `transport.py`, `tree.py` (868),
   `friends.py`, `leaflist.py`, `merging/` (1,982). Same shape as pyrntuple
   one format earlier: streamer-info class names are format data, not
   ROOT-isms. Highest standalone value of anything left (a pure-Python reader
   is "uproot without dependencies"; a writer ROOT can open is something
   uproot does not attempt). It also absorbs two roadmap items: the transport
   becomes a pluggable byte-source/sink, and hadd/merging ships with its
   codec. Seams follow pyrntuple: a streamer-registry slot the host fills,
   compression as an installed hook. **Do it first** — every other
   candidate's persistence seam hangs off it.
2. **pybinned — histogram/graph algebra (~8k)**: `hist.py` (1,364),
   `graph*.py` (802), `profile.py`, `sparse.py`, `polybins.py`, `stacks.py`,
   `reshaping.py` (506), `arithmetic.py`, `moments.py`, `filling.py`,
   `distribution.py`, `efficiency.py`'s remainder. The n-D binned container
   with ROOT's semantics (under/overflow, rebin, profile binning,
   Clopper–Pearson via pymaths.beta) under neutral names; persistence through
   a host-registered sink.
3. **Interpolation/smoothing into pyquaf (~4.6k)**: `spline.py` (1,029),
   `interp.py` (2,633), `supsmu.py`, `graphsmooth.py`, `graphmaths.py`,
   `delaunay.py` — pure numpy+math today (delaunay's refusal type is its one
   edge, rewired like the other engines'). Grow pyquaf with `interpolate/`
   and `smooth/` subpackages rather than minting a project; the QR spline
   solver (2133e692) lands here.
4. **pypdf — roofit's core (~31k total, phased)**: 67 modules. Phase (a) the
   numeric core — `integration.py`, `kronrod.py`, `cubature*.py`, `partint.py`,
   `generation.py`, `rng.py`, `binning.py`, `pdf.py`'s composition graph —
   over pyquaf/pyrandom/pymaths; (b) the pdf zoo (`pdfs.py`) follows the core;
   (c) `workspace.py` + `hs3.py` (HS3 is a published schema, standalone-facing);
   (d) `factory.py`/`cmdargs.py`/`cout.py`/`formatting.py` are dialect and
   stay. **Open risk:** the wrapper is class-aliasing (`RooAddPdf` = engine
   `Mixture`), a pattern no extraction has exercised yet — prototype it on
   one family before committing to all ~200 classes. RooStats and HistFactory
   follow behind.
5. **pytmva (4–6k of the 16k)**: the weight-XML codec (read TMVA weights
   without ROOT — the real-world tmva-stats effort) plus the native methods
   (Cuts, Fisher, likelihood/PDERS, HMatrix). The sklearn/XGBoost/torch-backed
   methods are adapters and stay. `xmldoc.py` goes with it.
6. **pylinalg** — build the engine first (only `pyroot/linalg` the wrapper
   exists): numpy-backed TMatrix semantics, packed symmetric storage, SVD/
   Cholesky/QR, error-propagation matrices. Small.
7. **pycost (~1.5k)**: `fit/cost.py`, `data.py`, `linear.py`, `fraction.py`,
   `unbinned.py` — ROOT's FCN shapes over pyminuit/pyminuit2; or live as
   `pyminuit2.cost` if a separate project is unwanted.
8. **pycolumnar (rdf, 7k) — last**: standalone it re-competes with
   awkward-array; the value is the boundary, and it only gets cheap once the
   file codec is its source/sink.

## Rejected, with reasons

`plot/` (it exists only to bridge matplotlib to ROOT's draw hook — it *is*
wrapper), `pycint/` (it is the ROOT dialect), everything under `pyroot/` (the
wrapper layer by definition), the gui workbench and CLI layer (user-facing
applications), `compare.py`/`treedraw.py`/`cutflow.py` (ROOT-facing glue),
and `canvas/` (9k) for now — the rasteriser/fonts/TLatex are technically
separable but their only customer is xrdroot's pixel fidelity, so extraction
buys a boundary, not a user. TMVA's adapter methods and roofit's dialect
modules stay host-side for the same reason every engine's adapter does.
