A `TTree`, its branches, leaves, player, friend index and reader buffers point back at the objects
that own them, as ROOT's C++ classes point without owning; keeping those pointers strong in Python
puts the tree and its file in a reference cycle that cyclic collection reaches only after the raw
`FileIO` handle is finalized, so closing is deferred and a `ResourceWarning` is emitted even though
the tree's own destructor closes the file. Give every such back-pointer a weak `_BackRef`
descriptor (falling back to a strong reference for test doubles without weak references), store
bound methods on long-lived objects as `partial(free_function, weakref.ref(owner))`, and in
`Group` keep only the member branches rather than the tree's full branch map. `TChain.__del__`
then runs as soon as the chain is dropped, closing the files it opened, and the PyROOT RDF `#var`
rewrite must not build a self-referential closure that keeps the frame alive past the statement.
The same ordering bites an event loop that fails: the engine keeps the error on its `Result` so a
second `GetValue` raises it again, and the error's traceback would hold the result's graph and source
alive until cyclic collection finalizes the raw handle first. PyROOT drops the traceback when it
catches the engine's error before raising its own; the source then closes when the frame is dropped.

```mermaid
graph LR
  Frame --> Graph --> Source --> Handle
  Graph --> Result --> Error --> Traceback --> Graph
```

`_BackRef` is a `property` subclass whose `fget`/`fset` are plain functions. The native-callback
check (`hfnative._attribute`) accepts only a `property` over plain `FunctionType` accessors, and a
custom descriptor instance is treated as an ordinary class attribute; making it a property keeps the
batched `TNtuple::Fill` path enabled. `ntuplefill._tree_backing` accepts both the
`partial(_batch_backing, weakref.ref(tree))` callback and the legacy bound `_batch_backing` method, so
the tests that inject a plain `Source` double still work.

`tests/test_pyroot_trees_read.py`, `tests/test_pyroot_trees_friends.py` and
`tests/test_cint_declared_classes.py` assert the source is dead immediately after the owning object
is dropped, and `tests/test_pyroot_rdf_sources.py` asserts it for a frame whose loop failed.
