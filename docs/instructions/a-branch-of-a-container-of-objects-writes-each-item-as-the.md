A branch of a container whose items are objects writes each item as the
record its class streams for itself, and the shape of the head says which
reader takes it: a map's pairs keep the member-wise head and its checksum,
a sequence of one class's objects keeps a plain count, and both split
levels write the same whole shape.

## Which head, which reader

A class that streams itself by hand — a `TH1F` is one — carries sizes no row
of numbers can hold: its arrays are as long as its own `fNcells` says, so a
member-wise flattening of a container of them has no fixed item to lay out.
Each item is therefore written whole, the same bytes its own file key holds
(`writer.object_payload`), and only the container's head differs by kind:

- `map<int,TH1F>` — the member-wise head of the pair, `[byte count][version
  with the member-wise bit][a zero where a class version would be][the pair's
  checksum][count]`, then every key, then every value's record. The reader is
  `interp._pair_map`, which looks the pair up among the file's own records by
  name and each side by its member; the value's records are read through the
  pair's described `second` member.
- `vector<TH1F>`, `forward_list<TH1F>` — `[byte count][version][count]`, no
  member-wise bit and no checksum, then the records. The reader is
  `interp._objects`' first arm, which is reached from `_container_step`'s
  held-by-value tail; the member-wise arm needs columns the class cannot be
  field-read into, which is why a self-streaming class takes the whole-record
  arm whatever its file describes.

Both split levels take the same whole shape — the freedom this writer's
unsplit containers have kept since the split-pair work: nothing pins a
branch's structure to ROOT's split one, and the reader answers by name.

## The objects come back dressed twice

The record read answers member rows — that is what a described class reads
as — so the object a comparison against the one in memory needs is made at
two named places, in the order the value passes through them:

1. `interp._dressed_object` / `interp._dress_held` call `kinds.dress` at the
   read, which makes the *engine* object a class's members mean — a
   `Histogram` — exactly as `interp._key_object` does for a container key.
2. `reader._container_of` wraps the container's items through
   `files.items_dressed`, the same dressing a key's read goes through, so a
   `TTreeReaderValue` hands back the pyroot `TH1F` a comparison calls
   `GetName` on.

Skip either and the value arrives as a dict of members, which is the shape a
*split* object's members come back as — the contract `TTreeReaderValue` of a
declared class dresses itself, and not something `IsSame` can compare.

## What is next, and what refuses

A container whose *items are containers* — `vector<map<int,TH1F>>`, a map of
`vector<TH1F>` — is one level deeper than this: its item payload is the
nested container's own key shape, and both the writer's item function and
the pair's streamer kind for a container member are the pieces it needs.
Until then the branch refuses by name, in the sentence `tree.py::_undeclared`
gives, and `roottest/root/io/cpp11Containers` measures the wall at
`execUnorderedMap.C:80` and `execForwardList.C:93`.
