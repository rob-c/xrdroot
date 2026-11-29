---
title: "Spell it maths, never math - and everything else British"
kind: "rule"
summary: "British spelling everywhere in our own text and names — maths, behaviour, centre — with American spellings only in re-exporting shims and ROOT's quoted names; nine modules renamed, old paths kept as shims."
tags: [rule, spelling, maths, house-style, naming]
created: "2026-11-29T20:21:56.438Z"
updated: "2026-11-29T20:34:18.239Z"
---
This project spells it **maths**, never *math*, and it spells everything else British too: *behaviour*, *colour*, *centre*, *initialise*, *serialise*, *neighbour*, *licence* (the noun), *analyse*. That is the author's opinion and it is the house style for prose, docstrings, comments, commit messages and every new public name.

The reason is not sentiment: this is a British project, and a single spelling throughout is worth more than any individual preference. There is no "American spelling" in this repository's own text, only in the shims described below, where ROOT's own spelling has to be reproduced exactly.

```text
what you are writing                     write this            never this
prose, docstrings, comments              maths, behaviour       math, behavior
a new module for maths                   xrdroot.maths          xrdroot.math
the layer ROOT calls libMathCore         xrdroot.mathscore      xrdroot.mathcore
the layer ROOT calls libMathMore         xrdroot.mathsmore      xrdroot.mathmore
ROOT's own namespace, quoted             ROOT::Math, ROOT.Math  ROOT::Maths
ROOT's own library name, quoted          libMathCore            libMathsCore
file formats, JSON keys, CLI flags       whatever the format says
```

## The shims are the only place the other spelling is allowed

`xrdroot.math`, `xrdroot.mathcore` and `xrdroot.mathmore` exist so that code written with ROOT's spelling - and a user who types it out of habit - keeps working; `ROOT.Maths` exists beside `ROOT.Math` because a caller may write either. They *re-export*, they never hold a second copy, and a test pins that the objects are identical. Nothing new is to be *named* in the American spelling: a shim is a door, not a room.

## What not to rename

ROOT's own names are data. `ROOT::Math` is ROOT's namespace, `libMathCore`/`libMathMore` are its libraries, `MathCore`/`MathMore` are the library names in `tools/maths_survey.py` and `tools/tutorials/api_coverage.py` because they come from ROOT's dictionary, and `tools/maths_api.json` is ROOT's own dump. Renaming any of those would make the survey stop finding ROOT's classes and the tests stop matching ROOT's output. Quote them as they are; spell everything of *ours* with the s.

## The nine modules the deep-dive renamed

Every module of ours whose name was the single word now carries the s, and its old path survives as a four-line shim: `graphmath` → `graphmaths`, `function/mathformula` → `mathsformula`, `roofit/mathfuncs` → `mathsfuncs`, `pyroot/core/mathtools` → `mathstools`, `pyroot/core/mathformula` → `mathsformula`, `pyroot/core/mathmore` → `mathsmore`, `pyroot/mathfit` → `mathsfit`, `pyroot/core/rmath` → `maths` (the `ROOT.Math` namespace's own module), `pyroot/core/tmath` → `tmaths` (whose attribute is still `TMath`). `tests/test_maths_shims.py` imports all nine old paths and asserts every exported name is the same object.

Twelve test files followed them (`tests/test_graphmaths_engine.py`, `test_graph_maths.py`,
`test_filling_graphmaths_tail_engine.py`, `test_pyroot_mathstools.py`, four `test_pyroot_maths_*`,
`test_pyroot_tmaths.py`, `test_pyroot_mathsmore.py`, `test_roofit_core_mathsfuncs.py`,
`test_pyroot_formulas_maths.py`), and two identifiers of ours: `function/mathsformula.py`'s alias for
ROOT's module is now just `rootmath`, and `rdf/functions.py`'s helper is `_maths_function`.

Three names stay as they are, deliberately: `cppstd/cmath.py` and `pycxx/runtime/cmath.py` are C++'s `<cmath>`, `function/rootmath.py` is `ROOT::Math`'s free functions, and `pyroot/core/tmaths.py`'s attribute is ROOT's `TMath`. Renaming those would rename ROOT's or the standard library's thing rather than ours.
