---
title: "A write reaches no class through a transient member"
kind: "discovery"
summary: "A member marked //! is never laid out, and the class it names is never reached - measured on the oracle's split ltrack branch, whose file carries no LHCb::Node"
tags: [transient, streamer-info, declared-classes, warnings]
created: "2026-12-06T04:14:00.000Z"
updated: "2026-12-06T04:14:00.000Z"
---
`TStreamerInfo::Build` lays a class out through its persistent members only: a member
marked `//!` names no class, and the classes such members hold are never built, warned
for, or written into the file's schema. The describe walk that gathers the classes a
declared object reaches now skips transient members for the same reason.

## Measured on the oracle's own split branch

`cms-00`'s `LHCb::Track` holds an `LHCb::Node` by value and a `vector<LHCb::Node*>` by
pointer, and both are marked `///<!` - transient. A split `ltrack.` branch, written by
the oracle with the model's dictionary loaded:

```text
the run warns of:                    the file's schema carries:
  LHCb::Track  m_projections_file      LHCb::Track
  MatRepStd<2,5>  fRep                 SMatrix<double,2,5>, MatRepStd<2,5>
                                       LHCb::RefLeft, LHCb::RefRight
(no LHCb::Node anywhere)              (no LHCb::Node anywhere)
```

The warning the build prints - and the only one it prints - is for the persistent
`SMatrix` member; nothing of the `Node` the transient members name appears in the
output or in the file. The kit's gather walked every member, transient ones included,
so the `Node` the transient members named was reached, built, and warned for - four
warning lines the reference never has.

The gather in `xrdroot.pyroot.core.declared` now skips a field whose comment starts
with `!`, as `TStreamerInfo::Build` does, and the cms-00 `test1` output matches the
reference's two lines. The transient member's class can still be *written* - the
catalogue reaches it through any persistent member that holds it, and a branch of the
class's own reaches it by ask - only the walk from a transient member stops.
