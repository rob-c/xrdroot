A braced initialiser is built by what it initialises, one level at a time: an array of the
program's classes takes one object per clause, an aggregate one field per clause, and a string
class the text its braces spell. Leaving any level as a Python list makes the level below read
its items where members were expected, which is how ROOT's own `test_material_units.cxx` died.

## What the translator now does

`pycxx` v2.11.19 and v2.11.20 (pinned here as `v2.11.20`) settle three shapes that a C++ braced
list has and a Python list does not:

| C++ | Translated |
|---|---|
| `std::string s{"abc"}` | `cstr('abc')` |
| `std::string s{'a', 'b'}` | `chr(ord('a')) + chr(ord('b'))` |
| `Row rows[2] = {{"Si", 14.0}, {"Fe", 26.0}}` | `array('Row', 2, [Row(cstr('Si'), 14.0), Row(cstr('Fe'), 26.0)], make=Row)` |

A string class is no container: `{"abc"}` is the `const char *` constructor and `{'a','b'}` the
`initializer_list<char>` one, so `_string_of_items` is consulted before `is_container`. A
variable's `{}` is handled apart from its `()`, since `s('a','b')` is `count, char` and spells
`"bbb"`. An array's clauses are elements, at the depth the declared rank gives them - a rank-2
array is a row of clauses - and `new T[n]{…}` is an array's clauses too, not one list handed to
`make`.

## Why it matters beyond the one test

ROOT's own test sources brace aggregates freely: `geom/test/test_material_units.cxx` writes
`{{{"Si"}, 14, 9.370, …}, …}` and reads `pdg.name`, `pdg.density`. A list there raised
`'list' object has no attribute 'name'`, which the harness can only report as a FAIL at the last
`EXPECT_EQ`. With both pins `gtest/geom/material_units` goes FAIL to PASS.

## Checking it

```bash
pytest -q -p no:cacheprovider tests/test_cint_run_program.py -k brace
python -m tools.rootsuite run --root rootsrc-6.40 --only 'gtest/geom/*'
```
