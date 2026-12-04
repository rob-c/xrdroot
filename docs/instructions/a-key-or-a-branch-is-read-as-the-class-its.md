# A key or a branch is read as the class its pointer asked for

`TFile::GetObject(name, ptr)` reads the key *as the class `ptr` is declared with*, and a
tree's `SetBranchAddress` reads each entry into the same; an older model's record fills the
class the session declares now, member by name, where the two classes differ. That is
what ROOT's `GetObjectChecked` does with the pointer's own class, and what its
data-model-evolution tests - `roottest`'s `datamodelevolution/stl` among them - are for:
one session writes a file whose `Values` carries five members, another declares a
three-member `Values` and a two-member `Track`, and reads the same file into `Track`s.

The pointer's declared type reaches the read through the cell the translator hands over:
the cell carries the *full* class its pointer names - `vector<Track>`, not bare `vector` -
because a template's arguments are part of the class, and a pointer to a
`std::vector<Track>` is a pointer to a `vector<Track>` and not to whatever `vector` alone
might mean.

## What the asked-for class answers

- **A class the session declares** is made from the record's members, by name: a `Track`
  read from a `Values`' record takes `fX` and `fY` and leaves the members the new model
  does not have at their defaults, exactly as ROOT's automatic schema evolution fills
  them.
- **A container whose element is a declared class - or a plain number or text value -** is
  rebuilt as the container asked for, each item the class or value its element names. One
  `vector<Values>` reads into a `vector<Track>`, a `list<Track>` and a `set<Track>` alike,
  and the set iterates in the order the class's own `operator<` gives, because that is the
  order a `std::set` keeps.
- **Where the asked-for class is the file's own, or is not one the session declares**, what
  the read dressed already is the answer: ROOT reads an undeclared class by the file's
  streamer information, and so does this kit.

A tree's branch keeps the same law. A container pointer bound null to a container's branch
is made the container the pointer was declared as - a `set<float>` for a `set<float> *` on
a `vector<int>` branch - and a whole object's branch is read into the class the pointer
asked for where the session declares it, so the `holder` branch read into a `listHolder *`
prints `listHolder`'s own `Print`.

## What the cast table answers

A cast of a class to a number - `(int)obj` - converts by an `operator` of the class's own
or one it inherits, or is refused in a sentence at translation, because C++ refuses the
same cast: Python's `int()` of the object was only ever the same refusal in the wrong
words. The conversion makes the whole number first - by `operator int()`, or through
`operator double()` or `operator bool()` and then to the integer - and the target's width
narrows it after, as C++ narrows a converted value.
