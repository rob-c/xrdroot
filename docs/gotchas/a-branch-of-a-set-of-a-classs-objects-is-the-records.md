# A branch of a set of a class's objects is the records its elements stream, never the set's printed form

`Collection` — the address a tree keeps for a `std::set`, hashed or multi — once answered its
`text` question with "is the element kind not a number", so a set of a *class's* objects
(`unordered_set<TH1F>`) claimed to be text. The branch was built as one `Char_t` leaf and
every entry was `str(the_set)` — the container's printed form, `<unordered_set<TH1F>
[<cppyy.gbl.TH1F object at …>, …]>` — which the reader faithfully read back as that string.
Nothing refused: the write "succeeded" and the data was wrong, which is the worst shape a
writer can take.

The question `text` answers is "are the elements strings" — `set<string>` is text, joined
and split the way a `Char_t` leaf is — and nothing else. A set of a class's objects is
written the way `std::vector<TH1F>` is: the same members a vector of that element carries
(`_pair_members` / `_complex_members` / `_object_members` / `_nested_members` on the
element's spelling), one leaf typed with the container's own honest class name
(`unordered_set<TH1F>`, from `type_name`), and each element the record the class streams
for itself. ROOT writes a set member-wise exactly as it writes any other container of its
element — every element, one member at a time — so the set's branch is the vector's branch
with the set's own name on it.

The tell that this had happened, for any container spelling: a branch whose single leaf is
`Char_t` where the test declared a container of classes, and a read-back value that is a
`str` instead of a container. The reader's dressing (`_container_of`) can only rebuild what
the writer actually laid out, so the fix belongs on the write side — and the honest refusal
for a spelling this writer cannot lay out is the branch's own full-sentence error, not a
printed form nobody can read back.
