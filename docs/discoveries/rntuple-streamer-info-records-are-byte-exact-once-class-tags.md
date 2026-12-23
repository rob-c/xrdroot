---
title: "RNTuple streamer-info records are byte-exact once class tags count from the buffer head"
kind: "discovery"
summary: "SerializeStreamerInfos is byte-exact with ROOT once class tags count from the buffer head (WBuffer origin=14); ntuple_serialize passes 27/27."
tags: [rntuple, streamer-info, serialize, class-tags, on-disk-format, ntuple-serialize]
created: "2026-12-21T17:17:23.555Z"
updated: "2026-12-21T17:17:23.555Z"
---
`RNTupleSerializer::SerializeStreamerInfos` writes the streamer-info record a footer's extra type info holds: the map of layouts as `TBufferFile::WriteObject` writes a `TList` of them. The format's one non-obvious rule cost a byte-level diff to find: **class tags are positions, not sequence numbers**. ROOT maps every class at the byte position of its tag plus `kMapOffset` (2), counted from the head of the whole buffer — the length word, the `0xffffffff` tag and the `"TList\0"` name in front of the list body included. xrdroot's `WBuffer(origin)` carries exactly this displacement ("ROOT counts a reference from the start of the record, key and all"), so the serializer builds the body in `WBuffer(4 + 4 + 6)` — fourteen bytes of head — and every reference back to a class's first spelling then lands where ROOT's does. With that, the whole record for `ROOT::RNTuple`'s own layout is ROOT's bytes exactly (1240 of 1240, verified against the oracle's own `SerializeStreamerInfos` output; the empty map's 35 bytes likewise). The reader side is the existing `pyrootfile.streamers` machinery: strip the head, then `Buffer.tlist(FULL)`, whose `_info_in_full` yields name plus the full layout in the registry's element shape — so reading ROOT's own bytes needs no new parser.

## What the implementation rests on

`TClass.GetClass("ROOT::RNTuple").GetStreamerInfo()` already yields the correct layout (checksum 0x4BA21BF5, version 2, 11 elements) from the runtime's catalogue, even though the harvested `winfo.INFOS` registry has no entry for the class — the serializer reads the layout off the `TStreamerInfo` object (`_layout`) rather than the registry, which is why unregistered classes work. The code lives in `src/xrdroot/pyroot/ntuple/serialize.py` (commit 9e45634 on `fix/gtree`), with `StreamerInfoMap_t = std.map["unsigned int", "TStreamerInfo*"]` (pycxx's template subscript — `pycxx.std.containers`'s `std`, not a call), `TStreamerInfo.GetNumber()` (the slot a layout takes, its version — ROOT's `fNumber`), and `ROOT::RNTuple::Class()` (the `TClass.GetClass` pattern from `TString::Class`). The committed golden tests hold ROOT's measured bytes inline (`tests/test_pyroot_ntuple_serialize_infos.py`).

## What it unlocks

This closes `ntuple_serialize` 27/27 and is the on-disk-format groundwork the `ntuple_compat`, `ntuple_endian` and `ntuple_packing` work builds on: the record a footer carries for class-typed fields is now writable and readable byte-exactly, and the reference numbering rule (positions from the head) is the same one every envelope in the format uses.

```text
 SerializeStreamerInfos(map)                DeserializeStreamerInfos(bytes)
 ┌──────────────────────────┐              ┌────────────────────────────┐
 │ head (14):               │              │ read u32 length           │
 │  [0x40000000|n][ffffffff] │   byte-for-  │ expect ffffffff, "TList"  │
 │  ["TList\0"]              │   byte with  │ Buffer.tlist(FULL)        │
 │ body: WBuffer(origin=14)  │   ROOT       │  per entry: _info_in_full │
 │  TList v5 frame, entries  │              │  -> TStreamerInfo(name,   │
 │  by _entry_into, tags     │              │     layout), BuildCheck,  │
 │  counted from the head    │              │  kept by the class,       │
 └──────────────────────────┘              │  by version number        │
                                           └────────────────────────────┘
```
