A character literal is a number to the translator (`' '` is `ord(' ')`) and a `std::string` joined to one is C++'s `operator+(char)`, so the joining side has to become `chr(n)` or Python adds a code point to a string and refuses. Both halves of the pair are easy to forget: the emitted Python looks arithmetic, and only a string on one side makes it a concatenation.

## Where it bites

`auto s = string(Col0) + ' ' + Col1;` in `gr109_timeSeriesFromCSV_RDF.C` translated to
`str(Col0) + ord(' ') + Col1`, which raises `TypeError: can only concatenate str (not "int") to str`
at run time, long after the translation looked right.

## The rule

- `pycxx/emit_expr.py::_character_joined` emits `chr(...)` for the character's side when the
  other side is a `std::string` (either order).
- `rdf/values.py::binary` joins two strings with `+`. A string and a number still refuses,
  because C++'s `std::string` has no `operator+(int)` — the wider rule would have made
  `s + 1` silently concatenate.

## The same shape elsewhere

`TDatime(const char *)` takes ROOT's SQL form, `YYYY-MM-DD HH:MM:SS` — the shape the column in
`SWAN2017.dat` holds — and a bare date means midnight. `pyroot/core/timing.py::TDatime._from_text`
reads both and refuses anything else by name. Verified against the oracle: `20170703`, `10000`,
`1499040000`.
