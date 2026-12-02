---
title: "A PySide6 model's index pointer and a visible widget's death are both ways to segfault the suite"
kind: "gotcha"
summary: "In PySide6, keep model rows as nodes the model owns (never a Python object's pointer across a reset), and close a shown widget before Python drops it, or the test suite segfaults."
tags: [pyside6, qt, segfault, model-view, tests, gui]
created: "2026-12-02T13:06:14.946Z"
updated: "2026-12-02T13:06:14.946Z"
---
Two Qt lifetime mistakes cost hours in `gui/qtbench` and both end in `Fatal Python error: Segmentation fault` rather than an exception, so a test that trips them takes the whole pytest worker with it. The first is a model's private pointer: `createIndex(row, column, obj)` stores `obj` as the index's internal pointer and `internalPointer()` hands it back, but the reference is not kept for you, so after `beginResetModel()`/`endResetModel()` a `QModelIndex` somebody still holds points at freed memory — an integer passed instead is read as a raw address (0, 1, 2 …), which segfaults on the first `internalPointer()`. The second is a widget: a parentless `QWidget` that is still visible when Python drops the last reference to it is destroyed by PySide while Qt may still be painting it, and the crash lands in whatever `paint` runs next.

```mermaid
flowchart TD
  model["FilesModel (QAbstractItemModel)"] --> rows["_Node objects the model owns"]
  rows --> index["createIndex(row, col, node)"]
  index --> pointer["internalPointer() gives the node back"]
  pointer --> parent["parent() reads node.parent.row (no search)"]
  reset["reload(): beginResetModel ... endResetModel"] -.->|invalidates every index| index
  test["test fixture"] --> show["dock.show() - visible"]
  show --> drop["fixture value dropped"]
  drop -.->|PySide deletes a visible widget| crash["segfault inside the next paint"]
  test --> teardown["teardown: close() then pump()"]
  teardown -.->|hidden before deletion| safe["no crash"]
```

## The two shapes that are safe

- Model rows: give each row a node object the model owns (`_Node` with item, parent, row, children) and pass *the node* as the index's pointer, holding the nodes in the model's own lists. `parent()` then reads `node.parent.row` with no search, and a stale index is the only remaining hazard — Qt's contract already says an index is invalid after a reset, so never write a test that keeps one across `reload()`.
- Widgets in tests: fixture teardown does `made.close()` (or `deleteLater()`) and then pumps events, *before* the fixture's value is dropped. `tests/qtbenchsupport.py` does this for the docks, and `close_windows()` closes and unhooks every window in `gui.browser.qt.OPEN` and closes the workbench's file.

## How it shows up

- `pump()` → `processEvents` → the traceback's top frame is a line inside a `paint`, `parent` or `_check`, which reads as a painter bug and is not one.
- pytest reports `Fatal Python error: Segmentation fault` and exit code 139 with the worker's stack still on stdout, so the failing *test* is the one being set up when the crash happened, not the one that left the state behind.
