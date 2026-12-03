---
title: "A tree read from a folder has a bare name, so a session must be told its path"
kind: "gotcha"
summary: "TTree.name is the bare key name, so a macro or session written from it names a tree in a folder wrongly; set Session.tree to the file-relative path (TFile::Get takes it)."
tags: [treeviewer, viewsession, viewmacro, explorer, workbench]
created: "2026-12-03T13:58:44.399Z"
updated: "2026-12-03T13:58:44.399Z"
---
`read_tree` is handed the key's own name, so `TTree.name` is `DecayTree` even when the file keeps the tree at `Btree/DecayTree`. A `TTreeViewer` made from such a tree therefore records `Session.tree = "DecayTree"`, and both round trips fail: the macro asks ROOT for `input.Get("DecayTree")`, which exits with `Error in <viewmacro>: no tree DecayTree in ...`, and a saved session reopens the file at a key the top level does not have.

## What to do

Set `viewer.session.tree` to the path inside the file as soon as the viewer is made from a key the explorer knows — `key.partition(":")[2]`, which `Workbench._viewer` now does. Both readers already speak that spelling: ROOT's `TFile::Get("Btree/DecayTree")` descends the folders, and `Directory.__getitem__` partitions on `/` and walks down. Nothing in `viewmacro.py` or `viewsession.py` had to change.

```mermaid
graph LR
  K["item key f.root:Btree/DecayTree"] --> V["TTreeViewer.explorer.tree(key)"]
  K --> S["Session.tree = Btree/DecayTree"]
  S --> M["macro: input.Get(tree)"]
  S --> J["session json: tree"]
  S --> O["open_session: open_root(file)[tree]"]
```

## Checked against

ROOT 6.40.04 (`~/.local/root-oracle/bin/root`) on a tree two folders deep, and `tests/test_gui_bench_workbench.py::test_the_macro_for_a_tree_in_a_folder_runs_in_root_with_the_same_numbers`. A top-level tree is unaffected: its path equals its name.
