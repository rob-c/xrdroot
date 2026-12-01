---
title: "An RNTuple record's holder is the object its class makes, or the dict where it is a facade"
kind: "discovery"
summary: "MakeField<UserClass> must hand back the class's own object (methods called on it are what Fill reads); facade classes keep the dict, probed by hasattr on the members."
tags: [rntuple, makefield, records, holders, pycint]
created: "2026-12-01T12:43:55.301Z"
updated: "2026-12-01T12:43:55.301Z"
---
Two RNTuple tutorials crashed with `'dict' object has no attribute 'SetXYZ'`/`'fX'` — `MakeField<UserClass>` handed translated macros a dict of member holders. In C++, `MakeField<T>` returns a `shared_ptr<T>` pointing at the entry's own slot, and the pycint translation of `p->SetXYZ(...)` is a plain attribute call on whatever MakeField returned — so the holder must BE the object whose methods the macro calls, with Fill() reading its members.

## What to do

`FieldType.holder()` for a record returns the default-constructed object of the translated class when it exposes the record's members under their C++ names (an `all(hasattr(made, name))` probe). The probe matters: **facade classes (TLorentzVector) hold their members under other names**, so they keep the dict-of-member-holders. The writer snapshots an object holder member-by-member through the field's own member list (`_snapshot(held, kind)`), `REntry.__setitem__` setattrs members via each member's `value()`, and the reader's `_load` does the same in reverse.

```text
MakeField<UserClass>("v3")
        |
holder(): _default_object(cxx) succeeds?
        |                \
  hasattr of every member?   no -> dict of member holders (unchanged)
   |          \
  yes           no (facade: members under other names)
   |             \
 the object itself   dict of member holders
   |
 p.SetXYZ(...) / p.fX = ...  -> Fill() reads getattr(member) through the field's list
```

## Scope note

The two tutorials this unblocks (ntpl005, ntpl017) then hit the *honest* refusal: `PrintInfo(kStorageDetails)` is refused because it would have to print ROOT's own writer's page and cluster sizes. And ntpl017 is unseeded anyway (`SetSeed()` per event, in the loop) — it will need a flaky recording once its refusal is lifted. ntpl004_dimuon, run D's timeout, passed in 233 s on a quiet machine — timeouts in the whole-run measure are load-sensitive; re-check before calling one a regression or a fix.
