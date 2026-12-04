# A branch of a container of a macro's classes is written whole as ROOT writes a collection of them

`vector<ClassA>` — the class a *program* declared, loaded from a dictionary — has nowhere to
go through the address layer: `_object_members` answers only the classes the writer itself
carries layouts for (`INFOS`, a `TH1F`), and the branch was refused as "elements carry sizes
of their own". But the write of one already exists at the layer that owns the class's
description: `wdobjects.write_value` writes a container member-wise — the class's version and
checksum once, then every object's first member, second member and so on — or, for a
container of pointers, each object naming the class it is, a null pointer a zero. Both are
exactly the shapes ROOT writes and the reader's `_container_step` reads.

So the branch is a *kind* (`DeclaredRecords` in `pyroot/trees/objects.py`), not an address:
its `entry()` builds each item as the plain data its own class declares (`instance_of`, so a
derived item under its own name) and hands the row to `write_value`; its spec is a
`DescribedCollection` beside it, one leaf typed with the container's own name, carrying the
`Described` tuples the file has to record for a reader to lay the objects out again. The
same whole shape whatever the branch's split level — the freedom this writer's unsplit
containers keep, and nothing in `datamodelevolution` pins the branch structure a split would
make.

Two things the describing has to reach, both measured on `01/test1`:

- a class *below* the one branched — `vector<ClassC>` derives from a base the catalogue
  described — reaches members the walk to it never saw (`ClassA::m_d`), so
  `_describe_pointed_at` merges the derived class's own gather (`catalogue_of`) rather than
  its declaration alone;
- the classes a pointer in the collection may hold when the entry is filled — every declared
  class deriving from one described — because the file that left `ClassB` out could not be
  read back where a `ClassA*` holds one.

The read dresses the items where a `TTreeReaderValue` of the same branch does: the branch is
read into the container's own address, and `Vector.put`/`Collection.put` make each row the
object its members say (`made_from`) — a row the stream *named* its own class for (a
pointer's item, which may be of a derived class) is made that class. A `nullptr` reads back
`None`, and `ptr == 0` in the translated C++ does not answer true for it — a translator
edge, not a reader one.
