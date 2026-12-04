---
title: "A vector of strings is the collection the oracle writes, not a column of text"
kind: "gotcha"
summary: "A vector<string> branch is the collection the oracle writes - the address's text flag once routed the container to a one-string text column."
tags: [writer, vector, strings, branches, ttree]
created: "2026-12-04T21:57:02.061Z"
updated: "2026-12-04T21:57:02.061Z"
---
`Branch("vstr", &vs)` of a `std::vector<std::string>` is a `TBranchElement` whose class is `vector<string>` with one `TLeafElement` typed `vector<string>` - a collection, each entry the container as `TStreamerSTL` streams it. The kit wrote a text column instead: a `TLeafC` typed `Char_t`, titled `vstr/C`, one string an entry.

```text
 Branch("vstr", &vs)                      the file the oracle writes
 ----------------------                  ------------------------------------
 address: Vector(text=True)         -->   TBranchElement  class "vector<string"
 store._kind:  sized?  text?                  TLeafElement type "vector<string"
   before:      --      TEXT   [claimed]      entry: [count][len][bytes]...
   after:       TEXTS   --           [vector<string> holds one collection]
```

## Why it happened

The address of a `vector<string>` carries the `text` flag, and `store._kind`'s `address.text` arm claimed every text-valued thing for the TEXT kind before the `address.sized` arm could see its container. The routing now asks `sized` first: a container of its own is the collection kind whatever it holds - `TEXTS` for strings, `VECTOR` for numbers - and the `text` flag is left to what is not a container, a `std::string` or a `char[n]` alone.

## What to do

The bytes were already known - the kit's reader read the oracle's own `vector<string>` branch correctly before anything changed (`[u32 count]` then `[u8 len][bytes]` per string, `_tstring`'s two forms) - so the writer only had to produce them: `TextsColumn` packs the head `VectorColumn` gives a container of numbers, with `_tstring` in place of the values, and the basket is byte-identical to the 6.40 oracle's own. ROOT cannot split the collection (a collection of `string` is refused a split, its own level-99 branch the same single one), so the shape is the same whatever the split level asked. A `set<string>` follows the same law under its own name - the rule every container's branch followed since round 208, which a text element had been silently exempt from.
