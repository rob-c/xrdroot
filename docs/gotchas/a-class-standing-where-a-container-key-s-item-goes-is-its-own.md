---
title: "A class standing where a container key's item goes is its own record, with the checksum where a version would be"
kind: "gotcha"
summary: "A container key whose items are a class writes each item as its own record — [u32 byte count | 0x40000000][u16 0][u32 checksum] then its members — and describes the class in the file."
tags: [root, io, file-key, stl, complex, streamer]
created: "2026-11-29T15:38:18.754Z"
updated: "2026-11-29T15:38:18.754Z"
---
A file key holding a `std::vector<int>` is `[u32 count]` and then the numbers, but the same key of a **class** is a count and then, per item, that class's own streamed record: a byte-count word, a version word of `0` meaning "no version of its own", the class's checksum, and then its members. Writing the items as a flat run of their numbers produces a file nothing can read back.

## The bytes, measured on ROOT 6.40.04

`f.WriteObject(&cd, "cd")` of a two-item `std::list<std::complex<double> >` is 56 bytes:

```text
00 00 00 02                                                      count = 2
40 00 00 16  00 00  db 23 71 a1   3ff0…(1.0) 4000…(2.0)          item 0
40 00 00 16  00 00  db 23 71 a1   4008…(3.0) 4010…(4.0)          item 1
```

- the item's first word is `byte_count | 0x40000000`, and the count is the bytes **after** it:
  `0x16 = 22 = 2 + 4 + 16` (version word, checksum, two doubles).
- `u16 0` is the "the class has no version of its own" marker; the `u32` after it is the checksum
  - `3676533153` (`0xDB2371A1`) for `complex<double>`, `777799176` (`0x2E5C4608`) for
  `complex<float>`.
- the members then come in declaration order, `_real` and `_imag`, both `TStreamerBasicType`.
  Because each item is a record of its own they are **not** gathered across items - all the
  `_reals` then all the `_imags` is the shape a *branch* of the same container has, not a key's.

```text
key "cd":  [u32 count]  item[0]  item[1] ...          a KEY: one record per item
                       \__ [u32 bcount|mask][u16 0][u32 cksum][members] __/

branch entry:          [u32 bcount|mask][u16 version|MEMBER_WISE]
                       [i16 0][u32 cksum][u32 count]  then every member's run
```

ROOT describes the class in the file as well (`info [complex<double>] v1 cksum=3676533153
elements=2`); this kit gets that from the same catalogue `_ValueObject` uses for one value, so a
container key is its count and then one `_ValueObject` payload per item.

## Where the work went

| place | what it does |
|---|---|
| `pyroot/core/files.py::_CollectionKey` | `of()` claims a container only (a `complex<double>` is not one, though the factory answers it), and `described` carries the item class's name so `root_payload` writes the records |
| `interp.py::_key_container`/`_key_item`/`_key_object` | the read side: a class item is read by the same `_streamed(_members(...))` step `whole_object` uses, and a `std::complex` comes back as the complex, not as its two numbers |
| `pyroot/core/reflection.py::_modelled` | `complex<...>` is a class ROOT's libraries carry a streamer of, so opening a file describing one must print no `TClass::Init` warning |

`tests/data/complex-key-6.40.root` is written by ROOT through a `rootcling` dictionary (see
`tests/data/complex_key.h` for the three commands), because ROOT refuses to write a container of
a class at all without a compiled collection proxy.

## A gap this leaves

An item whose class has no Python object here - `vector<TNamed>` - is written correctly and read
back as its members by name (`row["fName"]`), not as a `TNamed`. The bytes are right; the object
is what is missing.
