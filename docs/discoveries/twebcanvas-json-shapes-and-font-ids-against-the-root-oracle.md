---
title: "TWebCanvas JSON and font ids are checkable against the ROOT oracle, and its fonts are data xrdroot lacks"
kind: "discovery"
summary: "A TWebCanvas snapshot's key order, fKind numbers, TList forms and font ids are all readable off the ROOT oracle, and its font files are data xrdroot does not ship."
tags: [twebcanvas, json, tbufferjson, webcanvas, tutorials, fonts]
created: "2026-12-04T17:47:43.430Z"
updated: "2026-12-04T17:47:43.430Z"
---
`TWebCanvas`'s batch JSON (`CreateCanvasJSON`, `CreatePadJSON`) has shapes that can be read off the ROOT 6.40.04 oracle in one line, and its `AddFont` ids are numbered there too — do that rather than guessing, because ROOT's own C++ is in `gui/webgui6/src/TWebCanvas.cxx` only after `git -C rootsrc sparse-checkout add gui/webgui6`.

```python
# oracle: what a TCanvasWebSnapshot really looks like
~/.local/root-oracle/bin/python -c "import json,ROOT; ROOT.gROOT.SetBatch(True); c=ROOT.TCanvas('c','c',300,200); h=ROOT.TH1I('h','x',10,0,1); h.Draw(); d=json.loads(str(ROOT.TWebCanvas.CreateCanvasJSON(c))); print(list(d)); print([(e['_typename'],e['fKind']) for e in d['fPrimitives']])"
```

```text
TCanvasWebSnapshot            fKind 3, the pad's members in streamer order
├── fPrimitives  [ TWebSnapshot kColors(4) → TWebPainting
│                   TWebSnapshot kStyle(5)  → TStyle
│                   TPadWebSnapshot kSubPad(3) → fSnapshot: TPad
│                                                fPrimitives: [TWebSnapshot kObject(1) → TH1I] ]
├── fScripts, fHighlightConnect, fFixedSize     ← a canvas's own, after fPrimitives
└── fSnapshot → TCanvas, whose own fPrimitives streams as an empty TList and fExecs as null
```

## What the shapes are

- Top-level order is `_typename, fUniqueID, fBits, fObjectID, fOption, fKind, fSnapshot, fActive, fReadOnly, fWithoutPrimitives, fHasExecs, fPrimitives`, then a canvas's own `fScripts, fHighlightConnect, fFixedSize`. `fPrimitives` comes *before* `fScripts`.
- `fKind` is `TWebSnapshot`'s enum: 1 `kObject` (a class the client can paint), 2 `kSVG`, 3 `kSubPad`, 4 `kColors`, 5 `kStyle`, 6 `kFont`.
- The pad's own `fPrimitives` member streams as `{"_typename": "TList", "name": "TList", "arr": [], "opt": []}` — TBufferJSON's empty-`TList` form — and `fExecs` as `null` when the pad made none.
- `AddFont` numbers ids `index * 10 + precision` with `index` starting at 23 (so the first is 232), and a repeated *name* keeps its index at whatever file it was given first.
- `ProduceImages` puts a pad's place where a `%d`/`%03d` in the name asks, else inserts it before the extension (`pad0.png`); a PDF name with no qualifier is one multi-page file.

## The fonts are missing data, not missing code

`visualisation/webcanv/fonts_ttf.cxx` loads `TROOT::GetDataDir() + "/fonts/trebuc.ttf"` and its kin. Those files ship in ROOT's install and source tree under `fonts/`; xrdroot has no data directory of its own, so `GetDataDir()` is `$ROOTSYS` or `.` and the macro prints ROOT's own `Error in <TWebCanvas::AddFont>: Not possible to read font file …` lines. That is why that tutorial is a FAIL in `tools/tutorials/baseline.json` while the other six `visualisation/webcanv` tutorials pass: set `ROOTSYS` to an installed ROOT and it runs clean, which is how to check the font path by hand.
