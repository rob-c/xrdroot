---
title: "A member-wise record's checksum names the layout that wrote it"
kind: "gotcha"
summary: "A member-wise record's head carries a version or a checksum; the checksum names the file's own layout, while a plain version leaves the layout to the class in memory."
tags: [io, member-wise, streamer-info, checksum, schema-evolution]
created: "2026-12-04T19:20:57.428Z"
updated: "2026-12-04T19:20:57.428Z"
---
A member-wise record's checksum names the layout that wrote it. A collection written member-wise carries, once at its head, the *version of the class its items are* — or, for a class with no `ClassDef`, a zero and a checksum — and which of the two the head carries is what picks the layout the items are read by in xrdroot's reader (`src/xrdroot/interp.py`, `_member_wise_choice`).

A checksum head names the very layout the file recorded: ROOT looks the streamer info up by it (`TBufferFile::ReadVersionForMemberWise` → `cl->FindStreamerInfo(checksum)`) and reads the items by that layout, converting each row into the class in memory once it is read. A plain-version head — the shape a `ClassDef`'d class writes — leaves the layout to the class in memory, which is where the tolerated `CheckByteCount` overshoot (`execMixedBaseClass_v2`) comes from: the memory layout takes more bytes than the record holds, ROOT says so and carries on at the end the record named.

## The 320-byte refusal this explained

`roottest/root/io/datamodelevolution/stl` writes a `vector<Values>` member-wise with a five-member `Values`; the reading session declares a three-member `Values`. Reading by the session's layout left 320 bytes of the record unread — a refusal — where ROOT's own run reads the file cleanly and prints nothing (no `CreateReadMemberWiseActions` warning either: that warning belongs to the memory-layout path alone). The kit's earlier law "read such a collection by the class in memory" was measured only on the MixedBaseClass shape and was half the story.

```mermaid
flowchart LR
    H[member-wise record head] -->|version 0 + checksum| C{checksum found in file?}
    H -->|plain version| M[memory layout + warning]
    C -->|yes| F[file layout, read cleanly]
    C -->|no| M
    M --> O[CheckByteCount overshoot tolerated]
```
