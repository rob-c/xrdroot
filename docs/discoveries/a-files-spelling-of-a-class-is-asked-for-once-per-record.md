# A file's spelling of a class is worked out once for a record, not once for each member

`_fill` asks the file how it spells each member of a class so it can refuse the conversions
`TStreamerInfo::BuildOld` refuses. That question was asked inside the member loop, and answering
it walks every layout the class has. A `TClonesArray` of six hundred `Track`s read entry by entry
therefore walked the class's layouts six hundred times for every member of it, and the answer
was the same every time.

The answer is now asked once for the object, and a member is only questioned when the answer names
it at all. `roottest/root/io/event`'s `Event` read fifty entries' worth of tracks in 21.3 s before
and 6.7 s after — the macro's own answer, `sum=29849.8`, unchanged — and the profile's 1.26 million
`_convertible` calls for that read became sixty thousand.

## What the shape of the hot path was

```mermaid
flowchart LR
  entry[GetEntry] --> put[_put per column]
  put --> rebuild[rebuild.rebuilt]
  rebuild --> converted[declared.converted]
  converted --> fill[_fill per object]
  fill -->|"once per object, now"| spelled[_file_spellings]
  fill -->|"once per member, before"| conv[_convertible]
  spelled --> conv
  conv -->|"once per class, now"| text[_CONTAINER.fullmatch]
```

`_file_spellings` itself was already cached by `(class, number of file records)`, so the cost was
never computing the spellings: it was the two function calls, the module-level import inside
`_file_spellings`, and the `fullmatch` per member, repeated for every member of every object.

## Where the seam is

`_fill` in `src/xrdroot/pyroot/core/declared.py` holds the whole change: `spelled =
_file_spellings(cls)` above the loop, then `if name in spelled and not _convertible(...)`. Every
member the file spells plainly — which is almost every member of almost every class — never reaches
`_convertible` at all, and its refusal is unchanged where it does.

`_file_spellings` then stopped handing back just the spelling and started handing back the pair the
match made: `dict[str, tuple[str, str]]`, the whole text and the class held inside it, parsed once
when the cache is filled. `_convertible` therefore no longer matches the container pattern again per
object, and its `if held is None: return True` arm — the answer for a member the cache could not
have stored — went with it, because a member that `_fill` asks about is by construction one the
file already spells as a collection.

`tests/test_pyroot_reflection.py::test_a_files_spelling_of_a_class_is_asked_for_once_for_each_record_filled`
pins the count at one question per record and fails at six when the hoist is removed.

## The next cost behind it

With the question hoisted, the whole-object rebuild dominates: 60,080 `_fill` calls, 898,210 member
conversions and 120,395 `find_class` calls for that read, and `find_class` normalises the name it is
given every time. A name-to-class memo cleared whenever a class is declared is the next saving, and
`from .schemarules import apply_code_rules` inside `_fill` is a second per-object import to hoist.
