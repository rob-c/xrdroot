---
title: "importCode.C walks the tree ROOT is installed beside, whatever the env says"
kind: "discovery"
summary: "ROOT 6.40's GetTutorialDir ignores $ROOT_TUTORIAL_DIR, so importCode.C's walk is bound to the oracle's installed tree — a harness divergence, not an xrdroot gap."
tags: [importcode, tmacro, gettutorialdir, harness, oracle]
created: "2026-12-01T11:50:01.103Z"
updated: "2026-12-01T11:50:01.103Z"
---
`io/importCode.C` files a whole directory tree of source away as `TMacro` objects, and its output is bound to the tree ROOT walks. The walk is `gROOT->GetTutorialDir()`, and ROOT 6.40's `GetTutorialDir` **ignores `$ROOT_TUTORIAL_DIR`** — it answers `$ROOTSYS/tutorials` (verified on the oracle: with `ROOT_TUTORIAL_DIR=/some/dir` set, it answers the install's own tutorials; a `.rootrc` `Root.TutorialDir:` is ignored too). xrdroot's pyroot `GetTutorialDir` honours `$ROOT_TUTORIAL_DIR` on purpose — the tutorials harness points it at a per-checkout overlay so both sides find the same data files — and that is right for every tutorial that reads files. But importCode's *stdout and its written file* are the walk itself: the oracle's cached run is of the tree it is installed beside (including `__pycache__`, `visualisation/webgui`, and a top directory named `tutorials`), which no xrdroot run can reproduce.

## What this means

importCode.C is a harness-divergence case, not an xrdroot gap: with `TMacro` and the `char_pointer` null fix (commit 8da4a8fa) it runs end to end and writes its file; it differs from the oracle because the two sides walked different physical trees. Making it pass needs a harness change: either run the oracle with a `ROOTSYS` whose `tutorials/` is the same overlay (risky — the oracle's startup leans on ROOTSYS), or teach the harness to normalise/skip this tutorial's tree-shaped output.

```text
importCode.C
   |
   gROOT->GetTutorialDir()
   |                     \
   xrdroot: $ROOT_TUTORIAL_DIR    ROOT 6.40: $ROOTSYS/tutorials (env ignored)
   |                     \
   the harness's overlay        the oracle's own installed tree
   (rootsrc checkout + links)   (__pycache__, webgui/, "tutorials" as the top dir)
```

## What to do

Treat any tutorial whose output is a directory walk as oracle-environment-bound; check what ROOT 6.40 actually consults for a path before assuming an env override reaches it. The `TMacro` streamer layout comes from `tests/data/macro.root`, a donor written by the oracle — the harvest pipeline is `tools/harvest_infos.py`, and `winfo.py`'s entry is the harvest's numbers verbatim.
