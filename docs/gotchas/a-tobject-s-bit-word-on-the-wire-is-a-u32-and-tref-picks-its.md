---
title: "A TObject's bit word on the wire is a u32, and TRef picks its process by a bit"
kind: "gotcha"
summary: "known.py's TObject/TRef/TRefArray readers use `>HII` (fBits is a u32), kIsReferenced=1<<4 adds a u16 process, kHasUUID=1<<5 makes it a TString - craft the record with struct and assert the row."
tags: [known, buffer, tref, tobject, records, io]
created: "2026-11-28T23:18:38.549Z"
updated: "2026-11-28T23:18:38.549Z"
---
``xrdroot.known`` reads four classes ROOT never describes in the file — ``TObject``, ``TProcessID``, ``TRef`` and ``TRefArray`` — and the layouts they read are not what a member-by-member reading of the C++ headers suggests. All four were measured against the engine's own unpacking while writing ``tests/test_reference_readers_engine.py``; nothing here needs ROOT or a data file, only ``Buffer`` and a ``struct``.

## The bits and the shapes that are easy to get wrong

| fact | value | why |
|---|---|---|
| ``TObject`` on the wire | ``>HII`` — version u16, ``fUniqueID`` **u32**, ``fBits`` **u32** | ``Buffer._TOBJECT``; the bit word is a u32 although many descriptions write it small |
| ``kIsReferenced`` | ``buffer.IS_REFERENCED`` = ``1 << 4`` (0x10) | set ⇒ one more u16 follows: the ``ProcessID`` number, which ``read_tobject`` returns as ``pidf`` |
| ``kHasUUID`` | ``known.HAS_UUID`` = ``1 << 5`` (0x20) | set in a ``TRef`` ⇒ the process is a ``TString`` (one length byte, then the bytes), not a u16 |
| ``Buffer.header()`` | ``u32`` byte count **with** ``BYTE_COUNT_MASK``, then ``u16`` version | a count without the mask means "no byte count"; ``resume(end)`` then leaves the cursor |
| ``Buffer.string()`` | one length byte, or ``255`` and then an ``i32`` | a name longer than 254 bytes |

```text
TRefArray::Streamer, byte for byte
  u32 count|BYTE_COUNT_MASK   u16 version        <- Buffer.header()
  u16 version  u32 fUniqueID  u32 fBits          <- Buffer._TOBJECT, ">HII"
  u8 namelen   name                             <- Buffer.string()
  i32 fSize    i32 fLowerBound  u16 process     <- the array's own members
  u32 uid[0] ... u32 uid[fSize-1]                <- one identifier per slot
```

```python
TOBJECT = struct.Struct(">HII")                      # version, fUniqueID, fBits
body = (TOBJECT.pack(1, 3, 0)
        + bytes([len(name)]) + name
        + struct.pack(">iiH", 2, 1, 0)               # fSize, fLowerBound, process
        + struct.pack(">II", 101, 202))              # one u32 per slot
row = read_trefarray(None)(Buffer(_record(body)))    # _record adds the masked count + version
```

## How to test a reader with no file

``Buffer(payload)`` takes plain bytes and ``read_*(None)(buf)`` returns the member dictionary, so a reader with no described class in any ``tests/data`` file is tested by **crafting its record** rather than by finding a file that holds one. Keep the ``struct`` format in the test next to the assertion: a u32 that should have been a u16 is then visible in one line, which is the mistake this doc exists to prevent. ``tests/crafted.py`` does the same at file level, for classes whose *key* no data file holds.
