# A branch of a container names the container it was declared as

ROOT's own file says `list<double>` for a `std::list` branch and `set<double>` for a set —
in the branch's `GetClassName()` and its leaf's `GetTypeName()` alike, measured on the 6.40
oracle — and its `TClass::GetName` spaces a closing bracket that follows another:
`vector<vector<double>>` is `vector<vector<double> >` in a file, whatever the C++ wrote.
So a branch's record is written under the address's own `__cpp_name__`, `root_spelled` to
space the nested brackets — never under the `vector` spelling this writer once gave every
container, which was a lie a reader could have believed.

The gates that recognized a container by `startswith("vector<")` now ask the questions they
meant, and the two questions are different:

- `is_container_class` where any container counts: the whole branch's bits (a whole branch
  of a map or a set carries `kBranchAny`, the collection's bits — not the `kBranchObject`
  whose cast to `TObject*` is the segfault round 207 found in ROOT's own reader, which is
  what crashed the oracle on this kit's unsplit whole-container branches), a selector's
  "does this branch hold a collection", and the RDF's four-vector and objects columns.
- `element_spelling` — the one type parameter of a container that holds a single kind of
  element — where a leaf holds one whole container of values: the reader's leaf flag, the
  element a branch's record names. A `std::pair` stands among the containers but binds as
  an object, and a map's rows are no one element's, so neither answers; `complex` and
  `atomic` hold nothing to iterate, and neither answers either.

Two consequences a reader keeps: a null container pointer bound to a container's branch is
made *the container the leaf names* — a list for a list branch — and a clone's `Follow`
address carries the spelling of the container leaf it follows, so a `CopyTree` of a vector
column writes the vector's own name.

The question is the name's shape alone: a `vector<ROOT::Math::LorentzVector<...> >` names
its element even though no stand-in knows the class, and the element comes back out of the
name exactly as spelled, because a reader looks its class up by the very spelling the name
carries.
