---
title: "A non-deducible second template parameter makes the generic overload win"
kind: "discovery"
summary: "A template overload whose pattern takes a parameter the argument cannot deduce (an ALLOCATOR never bound) is dropped, and the generic a==b wins where C++ partial ordering would take the container overload."
tags: [c, overloads, translation, roottest]
created: "2026-12-01T23:22:30.711Z"
updated: "2026-12-02T00:58:00.000Z"
---
A function template whose parameter is `const std::vector<T,ALLOCATOR>&` is more
specialised than one whose parameter is `const T&`, and C++ partial ordering picks it —
in real C++ `ALLOCATOR` deduces from the vector's own second slot. This kit's containers
are one-parameter (`vector[T]`), so `deduce_call` finds nothing for `ALLOCATOR` and
refuses the overload, leaving the generic to answer: identity `a == b` on two distinct
objects, false.

```text
 C++ (real vector<T, allocator<T>>)         this kit (vector[T])
 ------------------------------         -------------------------------
 pattern: vector<T,ALLOCATOR>     ->    pattern: vector<T,ALLOCATOR>
 arg:     vector<pair<int,TH1F>,        arg:     vector[pair[int,TH1F]]
          allocator<...>>                        (no second slot)
 ALLOCATOR deduces                    ALLOCATOR never deduces
 partial ordering picks the           deduce_call refuses the overload
 container IsSame                     the generic IsSame<const T&> runs
 -> fields compared                   -> a == b, identity, false
```

Measured in the roottest's own `commonUtils.h` (`io/cpp11Containers`): `IsSame(v1,v2)`
over `vector<pair<int,TH1F>>` printed `GENERIC-IsSame<St6vectorISt4pairIi4TH1FEE>` with
an instrumented marker, and every RowWise histogram-map compare answered "not identical"
although the read-back was byte-verified right. A probe pair pins it: the one-parameter
pattern answers 1, the two-parameter pattern answers 0 where the 6.40 oracle answers 1
to both.

The fix direction (queue `W0-308`): a trailing template parameter that fails to deduce
but appears only in the parameter types is satisfiable — bind a placeholder — and the
partial ordering that already ranks one-parameter overloads then picks the container
overload. Any header with `template<class T, class ALLOCATOR>` over STL containers has
this shape.

## Why the read-back looked wrong

The failure message ("read from file and in memory are not identical") pointed at the
reader; the reader was right. `gVerboseComparison = true` printed nothing — the
per-field prints live in the TH1F overload, which never ran. When a verbose flag
prints nothing, suspect the overload, not the data.

**Fixed in round 200.** `deduce_call` now settles a spare trailing parameter that no
argument deduces — to the standard allocator of the container's first argument, as real
C++ deduces from the vector's own second slot — and the runtime dispatcher's shape rank
dropped the same spare bare parameter from a declared pattern (`vector<T,ALLOCATOR>`
shaping `vector<pair<int,double>>`). With both layers carrying the rule, ROOT's
`commonUtils.h` container overloads dispatch as C++ partial ordering has them.
