# A branch of a whole `std::vector` describes its items and never the container

`TTree::Branch("v", &v)` for a `std::vector<SomeClass>` at split level 0 writes
one leaf of the container's own type - `TLeafElement::GetTypeName` answers
`vector<SomeClass>` - and each entry is the container itself. The file's
streamer information then describes `SomeClass` and says **nothing about
`vector<SomeClass>`**: `GetStreamerInfoList()` has no entry for it, so a reader
that insists on a layout for the branch's type refuses a file that holds
everything it needs.

Measured on ROOT 6.40.04 with `tests/data/vector_of_class.C`, whose branch
`whole` holds three `VectorItem`s of `(fInt, fDouble)` `(0, 0.0)`, `(10, 1.5)`
and `(20, 3.0)`, the entry is

```
40 00 00 30 | 40 0a | 00 00 | dd 1c 56 74 | 00 00 00 03 | fInt of 3  | fDouble of 3
byte count  | ver 10| i16 0 | the item's  | how many    | member 1    | member 2
            |MEMBER_| means | checksum    |             | across every| across every
            |WISE   | a     |             |             | item        | item
```

so the members are **member-major**: every item's `fInt`, then every item's
`fDouble`. The `i16` is the discriminator a `std::vector<std::pair<A,B>>`
carries as `1`, which is why a container of pairs holds its version there and
this one holds a `0` and then the item class's checksum. ROOT reads its own file
back as `(0,0.000) (10,1.500) (20,3.000)`, which is what the tip decodes from
the same bytes.

The reader's answer is `interp._whole_container`: the branch's type is handed to
`_container_step`, the same member-wise column reader a container held inside a
described class already goes through, and the entries come back as one dict per
item. A container of a class the file does *not* describe keeps its refusal by
class, because the item's own reader cannot be built.

The same branch at the default split level **99** is not this shape at all: it
is a `Group` - a count leaf `split_` of `Int_t`, then a leaf per member named
`split.fInt` and titled `fInt[split_]` - which this reader already decoded. So a
test that pins one shape must pin the other too, which
`tests/test_root_vector_of_class.py` does.

## Rerun

```bash
PYTHONPATH=$PWD/src .venv/bin/python -m pytest -q tests/test_root_vector_of_class.py
```

`tests/data/README.md` carries the three commands that remade the fixture, and
`tests/data/vector_of_class.h` the `#pragma link` lines `rootcling` needs before
ROOT can write a branch of a container at all: without a compiled
`TVirtualCollectionProxy` for `std::vector<VectorItem>`, `TTree::Branch` writes
nothing and says so in a warning.
