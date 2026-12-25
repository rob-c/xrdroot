# A null pointer keeps the class its cast named

A C++ null pointer written `(T *)0` was translated to a bare `None`, and a `None` is a null
pointer to *every* class at once. Two overloads that both take a class pointer therefore had no
argument to choose by, and the ranking's last resort — the first declaration — took the call.
roottest's `io/newstl` declares `THelper *createDerived(const THelper *)` and
`HelperClassDef *createDerived(const HelperClassDef *)`, calls `createDerived((T *)0)` from its
fill template, and then reads members of the object: it got the `THelper`, and every read after
that was of a member the wrong object does not have.

The class a cast names is an argument's type like any other. pycxx v2.11.13 keeps it — the cast
spells `null_of("HelperClassDef")`, a `NullPointer` whose `cxx_name` is what `cpp_name_of`,
`_converts_to`, `_fits` and `_nearest` read — while the function of the overload set is still
handed `None`, through `_unpointed`, so nothing is dereferenced through the name.

```mermaid
sequenceDiagram
  participant M as "create((T *)0)"
  participant E as emitter
  participant O as Overloaded
  participant F as chosen function
  M->>E: Cast(T*, null)
  E->>O: create(null_of("T"))
  O->>O: rank by "T*" — _fits, _converts_to, _steps
  O->>F: create(None)
```

`(T *)0` and `(T *)nullptr` both name the class; an address of an object is passed as the object,
as before.

## The other side: a library that receives one

A null of a class has nothing of that class's own — no `GetNodes`, no `GetTopNode` — so a
method that guards only `if geometry is None` never sees it. `RGeomDescription::Build` was such
a method: `d.Build((TGeoVolume *)nullptr)` fell through to the branch that describes a volume
and died asking a `NullPointer` for its nodes. A null of the class a parameter expects means
"nothing here", exactly as `None` does, so `Build` answers both the same way — nothing
described, the limits the caller set untouched — and `eve7_geometry_keep` prints ROOT's
`novol 0 lev 7 n 70 f 77 seg 9 top 0 stack 0` again.
