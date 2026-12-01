---
title: "An RNTuple field walk shares field types, so precision changes reach the file"
kind: "discovery"
summary: "ntpl018's field-walk: subfields share the parent's FieldType (a walk's changes reach the file), RField[T] is cached per type so dynamic_cast works, and VectorSpec carries item precision to the writer."
tags: [rntuple, field-walk, dynamic_cast, low-precision, vectorspec]
created: "2026-12-01T14:49:14.231Z"
updated: "2026-12-01T14:49:14.231Z"
---
ntpl018 needed the one thing the RNTuple layer refused: walking a field's hierarchy. The design that made it work has three parts worth keeping straight for the next field feature.

## The three parts

- **Subfields share the parent's own `FieldType`.** A record's members come from the parent's `members` tuple; a vector's items are a fresh element `FieldType` the vector's own type owns (added as `FieldType.element`, built in `field_type`). Because a walk's `SetTruncated` mutates that shared type's `precision`, a model holding the parent writes what the walk changed — nothing copies, nothing replumbs.
- **`RField[T]` is one class per type.** `__class_getitem__` caches in a class-level dict, so the translated `dynamic_cast(ROOT.RField['double'], field)` — which tests `isinstance` — works even though the macro names the type twice. A subfield is *instantiated* as the cached class its CXX type names (model.py `_child`), so the cast sees the type, not a plain `RField`.
- **The engine takes a `VectorSpec`** (`src/xrdroot/rntuple/writer.py`) for a vector whose items keep fewer bits: `_rows` writes the leaf column in ROOT's lossy kind, as `_precision` does for a plain float field. The reader needs no new path — its model now includes record fields where the interpreter declared the class (`_model_of`), so `LoadEntry` fills an object's members through iteration 6's `_load`.

## Verified against the oracle's arithmetic

A float truncated to a Real32Trunc column's 20 bits round-trips bit-exactly (1.23456789 → 1.234375, the top-20-bits truncation computed by hand and read back equal). ntpl018 itself now runs end to end; its status is FLAKY (its floats are an unseeded `gRandom` draw), recorded in flaky.json.

```text
RField['Event']('myEvents')
   walk: self, then subfields depth-first (len + __getitem__, as the translation iterates)
        myEvents -> myEvents.fPt -> myEvents.fPt._0 (vector item, shares FieldType)
   SetTruncated on _0 -> element.precision -> VectorSpec -> lossy leaf column
```
