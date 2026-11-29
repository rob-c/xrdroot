---
title: "The project says maths, and Math is a shim of the same objects"
kind: "decision"
summary: "xrdroot.maths is the canonical maths namespace, xrdroot.math and ROOT.Maths are aliases of the same objects, and the contract gives both to hist."
tags: [maths, naming, shim, components, space]
created: "2026-11-29T19:02:44.928Z"
updated: "2026-11-29T19:02:44.928Z"
---
This project says *maths*, ROOT says `Math`. Both now exist and are the same objects: `xrdroot.maths` is the project's own namespace (the free functions `ROOT::Math` declares, `Delaunay`, `libm`), `xrdroot.math` re-exports its `__all__` for anyone who writes the American spelling, and the ROOT-compatible wrapper carries `ROOT.Maths` beside `ROOT.Math` - `ROOT.Math is ROOT.Maths`, and `xrdroot.maths.landau_pdf is xrdroot.math.landau_pdf is ROOT.Math.landau_pdf`.

```text
xrdroot.function.rootmath        the arithmetic itself (79 free functions)
        |                                 |
        v                                 v
xrdroot.maths  (British, canonical)   xrdroot.math  (American shim, same objects)
        |                                 |
        v                                 v
ROOT.Math      (ROOT's spelling)      ROOT.Maths     (this project's spelling)
```

## Where the shim goes in the component contract

Both modules are owned by `hist`, not `core`: they gather `xrdroot.function.rootmath`, and `hist` is the component that owns `xrdroot.function`; putting them in `core` makes `core -> hist`, which the contract refuses as an undeclared edge. If a future session moves the free functions down into `core`, the two shims move with them.

## Why a shim and not two copies

A second copy would drift the moment somebody fixes a density in one place. The American module imports the British one and re-exports `__all__`; a test asserts object identity for `landau_pdf`, `Pi` and `erf`, so drift is a failing test rather than a quiet difference.
