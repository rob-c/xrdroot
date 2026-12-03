---
title: "An LHCb DST's Event branches are whole objects, and nothing under them is a column"
kind: "gotcha"
summary: "Before assuming a `_Class.` LHCb branch has members, check `TTree.groups()`: the DST's 102 Event branches are whole `DataObject`/`LHCb::RecHeader` objects with 0 drawable leaves."
tags: [lhcbdst, tree, explorer, workbench, objects, groups]
created: "2026-12-03T15:04:51.791Z"
updated: "2026-12-03T15:04:51.791Z"
---
An LHCb DST's `Event` tree holds 102 branches and every one is a *whole* object, not a split one: `viewer.columns()` reports all 102 as type `dict`, `TTree.groups()` is empty, and nothing under any of them is a column of numbers. A DST is the standing example of a tree the Files column can list but cannot draw from, so check `TTree.groups()` before assuming a `_Class.`-looking branch has members.

## What the file actually says

- `/Users/rcurrie/.cache/xrdroot-bigfiles/lhcb/00041840_00009308_1.ew.dst` (5.2 GB, read-only): trees `Refs` (4 string branches, 0 entries), `Event` (73,275 entries, 102 branches) and `FileRecords` (1 entry, 14 branches).
- Every `Event` branch is a `Branch` whose `record.whole` is true and whose `record.classname` is `DataObject` (`_Event.`) or `LHCb::RecHeader` (`_Event_Rec_Header.`) and so on. The reader decodes the object with the file's own streamer info, per entry - `_Event.` gives `{'m_version': 0}`, `_Event_Rec_Header.` gives `m_evtNumber`, `m_gpsTime` and `m_rawID` - but those members are **not branches**, so no name draws them.
- Only 23 of the 102 decode to anything but a base-class stub, and none of them decodes to numbers that `TTree::Draw` can reach: `Explorer` reports 0 of the 102 expandable and 0 plottable.

## What to do with it

- Do not infer "split object" from a trailing dot in a branch name. `record.whole` says it; `TTree.groups()` lists the ones that really are split.
- The member-duplication trap: when an object *is* split, `TTree.keys()` lists every member as a branch of the tree as well as under its object, so listing every key draws each column twice. See `a-split-objects-members-are-branches-of-the-tree-so-list-only-the-top-of-it.md`.
- For three leaves of the same experiment's data that *can* be drawn, use `B2JpsiK_2016_MagDown.dvntuple.root`: its tree is at `Btree/DecayTree`, 319 flat `float64`/`int32` branches, 1,267,649 entries, about 0.1 s a draw.

```mermaid
graph LR
  DST["00041840_..._1.ew.dst"] -->|"keys()"| E["Event: 102 branches"]
  E --> W["each record.whole = true<br/>classname DataObject / LHCb::RecHeader"]
  W --> D["column of dicts, one object an entry<br/>no member is a branch"]
  W -->|"a click"| S["the branch, its class, and 'read it with LHCb's own software'"]
```
