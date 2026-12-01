---
title: "The next projects to pull out after the four fitting engines"
kind: "architecture"
summary: "After pyminuit/pyminuit2/pyfumili (pyfoam is not built), the next pull-outs are pymathcore+pymathmore, pyntuple, pyspectrum, picture and pyrdf — on top of the committed plan's seven, rootwinfo and cxxinpy first."
tags: [split, packaging, components, maths, pymathcore, rntuple, spectrum, plot]
created: "2026-12-01T12:33:01.910Z"
updated: "2026-12-01T12:33:01.910Z"
---
Four fitting engines are already out of the tree (`src/pyminuit`, `src/pyminuit2`, `src/pyfumili` — and "pyfoam", which the question named, does not exist anywhere in the repository; TFoam is still an unimplemented MathMore class). With that pattern proven — pure Python, ROOT bit-exact, oracle-pinned, xrdroot keeping the name as a shim — the next separable projects are measured here against the 2026-12-01 tree (206 475 code lines, 18 components; the committed plan in `docs/architecture/the-component-sizes-and-which-parts-should-be-their-own-projects.md` named seven and this extends it, because the maths reorganisation postdates it).

```text
engines out:  pyminuit · pyminuit2 · pyfumili          (+ pyfoam: not built; TFoam is a TODO)
plan's seven: rootwinfo → cxxinpy → rootfile → rootcanvas → roofit → roottmva → xrdroot-base
new:          pymathcore(+pymathmore) · pyntuple · pyspectrum · picture · pyrdf
```

## The new candidates, measured

**pymathcore** — the strongest, because the door is already built: `xrdroot.maths`, `xrdroot.math`, `xrdroot.mathcore` and `xrdroot.mathmore` exist *today* as re-export layers over the engine (`random/` — TRandom, TRandom1/2/3, Ranlux, Tausworthe, Landau, Poisson and the libm-exact transcendental layer, ~1 000 lines; the special functions now in `function/` — bessel, legendres, ndtri, densities, `special.py`; GenVector and Smatrix in `pyroot/core/genvector.py`, `coordinates.py`, `linalg/matrixkinds.py`; `mathsmore.py` as **pymathmore**, the GSL-bit-exact half). The pull-out is the pyminuit2 move again: take the engine classes down to a sibling package, leave the shim re-exporting. Its value to anyone outside this project: reproducing ROOT/glibc random streams and special-function values bit for bit without ROOT installed.

**pyntuple** — RNTuple read and write (~1 000 lines of `io`): numpy/awkward out of an RNTuple file with no ROOT. The awkward/arrow community is the customer, not the ROOT community.

**pyspectrum** — TSpectrum, 3 166 lines: peak search, deconvolution, background estimation. Small, self-contained, genuinely useful to spectroscopists.

**picture** — the `plot/` model and its four backends (3 232 lines): backend-agnostic HEP plotting driven by ROOT's draw options — matplotlib, plotly, bokeh or text from one call. Depends only on the Picture data model, which the committed plan already moves down into `core` as step 1 of the rootcanvas cut.

**pyrdf** — RDataFrame (5 417 lines) over numpy/awkward. Real pull (df102-style analyses without ROOT), but it reads trees, so it ships *after* `rootfile`, not before.

## What not to pull out

`pycint` is ROOT's dialect — meaningless without `pyroot`. `pyroot` itself is the facade the whole product line fronts. The writer ships inside `rootfile`, not before it. `app`/`session` are the shell. `cppyy` is 316 lines. `xrdclient` is already external.

## Order by payoff

`rootwinfo` first (generated data, no imports, pays for every ROOT release), then `cxxinpy` (crosses nothing — the only candidate that is already a product), then **pymathcore**, then `rootfile`, `rootcanvas`, `roofit`; the four small ones slot in wherever a quiet week appears. Every cut keeps the plan's rules: the seam lands in this repository first, shims import rather than copy, the oracle tests stay here where the oracle lives.
