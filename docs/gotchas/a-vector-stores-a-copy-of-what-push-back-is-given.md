# A vector stores a copy of what `push_back` is given

`std::vector<Electron>::push_back(e)` in C++ **copies** `e` into the vector: the
caller's object is the caller's own afterwards, and the item the vector holds is
its own copy at the state `e` had at the push. The kit kept the *same Python
object*, so a caller that went on changing its own object changed the vector's
items too — roottest's cms-00 rename trio (`execWriteRename.cxx`) filled one
`Electron e` in a loop, and every item printed the **last** loop's members
(`fValue: 10, charged: 101, neutral: 102`) where ROOT prints each turn's own
(`0/1/2` then `10/101/102`).

The law a set and a map already held (`pycppstd.containers._held`, measured in
round 203: "C++ stores a *copy* of what `insert` and `m[k] = v` are given, so a
caller that goes on changing its own object does not change what the container
holds") is the vector's law as well: `_ObjectVector._stored` runs every value a
caller hands it through the same holding, at each of the five storage points —
`push_back`, `insert` (through `assign`), `assign`, `resize` and
`v[i] = value`:

- a **native** element (a number, a nested native vector) is already copied by
  its conversion, and is kept;
- a **string** is copied — `std::string` is mutable here, and C++ copies it too;
- a **class held by value** and anything else mutable is deep-copied,
  `_held`'s own law — but a **subclass of one of the kit's own containers**
  (a user's vector subclass, an object-storage vector, an adapter such as
  `RVec`) keeps its reference: the protocol those adapters measured pins it
  (`vectorvalue.native`'s docstring: "Pointer, user-class, subclass and
  object-dtype elements keep ordinary conversion"), and a nested container a
  factory of this kit made keeps the reference it always kept;
- a **pair** copies member by member, as C++'s copy of one does — a pointer it
  holds keeps naming its original object, a member held by value is its own
  copy. The blast radius named this arm: roottest's `readauto` pushes pairs of
  a branch and its `TClonesArray` into a `std::list` (which is a vector here),
  and the deep-copy of the first law followed both into fresh objects — the
  read filled the `TClonesArray` the address was set to while the loop
  iterated a copy, and `io/tree/test-rcrr123`'s `r3` references resolved to
  objects the `r1` pass had not renamed;
- a **pointer** keeps naming its original object, which is what copying a
  pointer means.

`emplace_back` constructs its element from the arguments, so the object it
stores is fresh already; the one-argument fall-through goes through
`push_back` and copies like any other.

The measure of the fix is the trio's own print: `Electron #0` answers
`fValue: 0, charged: 1, neutral: 2` again, `WriteRename` and both of its
readers PASS, and nothing else in the io or tree kinds moves — a rule worth
keeping in mind when a container's items print the *last* state of anything.
