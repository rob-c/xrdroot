---
title: "A graph's layers reach three writer layouts, and a round trip proves them"
kind: "gotcha"
summary: "A TGraphMultiErrors is the only path to vector&lt;TArrayD&gt;, vector&lt;TAttFill&gt; and vector&lt;TAttLine&gt;; a container of attribute classes is written version-once then member-over-member, and only a round trip proves it."
tags: [writer, graph, layers, trefarray, round-trip, io]
created: "2026-11-28T23:41:29.271Z"
updated: "2026-11-28T23:41:29.271Z"
---
A ``TGraphMultiErrors`` is the only object in this project whose layout carries a **container of ROOT's attribute classes**: ``fAttFill`` is a ``vector<TAttFill>`` and ``fAttLine`` a ``vector<TAttLine>``, one of each per layer of y errors, and its errors are two ``vector<TArrayD>``. Writing it is therefore the one path that reaches three of ``writer.py``'s layouts, and each has a shape that is easy to get wrong in a way a matching reader hides: only a round trip through a file proves them.

## The three shapes

| member | written as | why |
|---|---|---|
| ``fEyL``, ``fEyH`` | ``vector<TArrayD>``: a u32 count, then per element an ``i32`` length and that many doubles | ``TArray::Streamer`` writes the counter and the values, with **no record round them** |
| ``fAttFill``, ``fAttLine`` | the class's version **once**, the count, then **member over member**: every layer's fill colour, then every layer's fill style | ROOT writes a container of attribute objects that way, not one object after another |
| a ``TRefArray`` | ``TObject``, the name, ``fSize``, ``fLowerBound``, the process, then one u32 per slot | ``TRefArray::Streamer`` |

```mermaid
flowchart LR
    A["Graph.from_layers(...)"] --> B["fEyL/fEyH: vector&lt;TArrayD&gt;"]
    A --> C["fAttFill: vector&lt;TAttFill&gt;"]
    A --> D["fAttLine: vector&lt;TAttLine&gt;"]
    B --> E["write"]
    C --> E
    D --> E
    E --> F["open and compare field by field"]
```

## How to reach them

``Graph.from_layers(name, xs, ys, layers=[([low...], [high...]), ...])`` builds the object; writing it with ``xrdroot.create(path).write(name, graph)`` and re-opening it gives back ``fEyL``/``fEyH`` as a list of arrays, ``fAttFill``/``fAttLine`` as a list of member dicts, and the points unchanged - that is ``tests/test_writer_reference_objects_engine.py``, seven tests over one, two and three layers. A ``TRefArray`` needs no tree at all: ``Record("TRefArray", {...})`` names the members ``read_trefarray`` gives back, and the round trip proves the writer's layout and the reader's agree.
