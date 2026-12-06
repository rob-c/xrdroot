---
title: "A bare catalogue ask resolves to a namespaced declaration"
kind: "discovery"
summary: "A bare ask for a namespaced class resolves by suffix - the scope rule's other side, or twrite's KeyError returns"
tags: [namespaces, catalogue, declared-classes, scope]
created: "2026-12-06T00:35:34.404Z"
updated: "2026-12-06T00:35:34.404Z"
---
A bare ask for a class declared inside a namespace now resolves by suffix in
`xrdroot`'s declared-class catalogue, because C++'s own name resolution runs both
ways and the file's layout is the seam that has to honor them both.

## The two directions

Round 211 made a class declared in a namespace carry its qualified name into the
file: `mytypes::Trajectory` is spelled `mytypes::Trajectory` in the streamer list,
while code *inside* the namespace still finds it by the bare `Trajectory`. That is
the look-down direction: a member written bare inside the namespace resolves to the
namespaced class.

The other direction is the ask a *user* of the class makes from outside — the tree
that reads a namespaced class by its bare name, as `roottest/root/tree/addresses/twrite`
does when `assert_twrite.cxx` asks `Catalogue.declared("Trajectory")`:

```text
ask "Trajectory"                      catalogue
     |                                edm2::B       -> "B" matches by suffix
     +------------------------------> mytypes::Trajectory
                                      ...
        bare ask, no "::" in it -----> suffix compare: key.rsplit("::", 1)[-1]
```

Without this arm the ask misses, the branch's class never resolves, and the test
dies on `KeyError: 'Trajectory'` — a regression the whole-kind tree run caught and
a clean subset diff had not, because no subset exercise asks a namespaced class by
its bare name.

## Why the suffix and not the map

The catalogue keys declarations by their qualified name. An unqualified ask could be
answered by a reverse map, but the suffix comparison (`rsplit("::", 1)[-1]`) keeps
the rule in one place and needs no second structure to keep in step with
`declarations`. The arm only fires when the ask itself carries no `::` — a qualified
ask means a qualified class, and a namespace whose own name ends in the class's
(`edm0::B::B`) is not what ROOT resolves.
