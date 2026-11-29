---
title: "Spell it maths, never math - and everything else British"
kind: "rule"
summary: "House style: British spelling everywhere in our own text and names — maths, behaviour, centre, initialise — with the American spellings only inside the re-exporting shims and ROOT's own quoted names."
tags: [rule, spelling, maths, house-style, naming]
created: "2026-11-29T20:21:56.438Z"
updated: "2026-11-29T20:21:56.438Z"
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
