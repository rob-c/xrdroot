---
title: "A container written member-wise heads with the checksum of the class its items are"
kind: "gotcha"
summary: "A member-wise container's head carries the checksum of the class its items are, and ROOT looks that class up by it — write the same value in the head and the file's record."
tags: [root-file, ttree, branch, checksum, member-wise, pairs, complex]
created: "2026-12-02T12:58:12.431Z"
updated: "2026-12-02T12:58:12.431Z"
---
A container written member-wise heads with the checksum of the class its items are, not
with a version of its own, and the reader looks that class up by the checksum — which is
why the head and the file's own record of the class must carry the same value.

```text
TTree::Branch("m", &map<int,double>, bufsize, 0)
        |
        v   one leaf typed map<int,double>, its basket per entry:
        +--------------------------------------------------------------+
        | u32 bytecount | u16 0x400a | i16 0 | u32 checksum | u32 count |
        |               (version | MEMBER_WISE)  (no version:          |
        |                                  pair<int,double>'s checksum) |
        +--------------------------------------------------------------+
        | every key, then every value                                   |
        +--------------------------------------------------------------+
              |                                    |
              v                                    v
   wbranch.element_of(members)      the file's streamer record for
   computes the checksum the        pair<int,double> carries the SAME
   head writes                      value, which FindStreamerInfo finds
```

## The head ROOT writes

`TBufferFile::WriteVersionMemberWise` writes the content class's version with the
member-wise bit, and for a class with no class version of its own — a `std::pair`, a
`std::complex`, a macro's class — a zero where the version would be and then the class's
checksum. `TBufferFile::ReadVersionForMemberWise` reads that checksum and calls
`TClass::FindStreamerInfo(checksum)`, so a file that does not describe the content class
leaves the reader matching nothing: the 6.40 oracle reads a kit-written
`vector<pair<int,double>>` branch whose head claimed a version of 1 as a garbage count,
and a `map<int,double>` branch not at all.

## What the kit writes

`wbranch.element_of` builds the class a container's items are (a `pair<K,V>` or a
`complex<T>`) with the checksum `wclasses.checksum` computes from its members — which
reproduces the oracle's own values for every pair the tests branch but the one of a
`Long64_t` key (190822226 from the oracle against the kit's 2320983866, by a rule over
libc++'s members that has not been reproduced). Both readers read by the checksum being
the same in the head and in the file's record, so the kit's value goes in both places.

## The verification trap

The oracle's `SetBranchAddress` of an STL branch is broken in its own interpreted mode for
its own files (a garbage count, then a hang), so both-directions checks go through
`TTreeReaderValue`. The oracle's `TTreeReaderValue<map>` still crashes on the kit's
unsplit map branch with every structural field measured equal to its own file — see
`W0-309` in `TODO.md`; the kit's split branch and the same-head pair-vector branch are
oracle-verified, and the tests themselves read through the kit.
