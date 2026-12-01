# PyFormula

C-style expressions — parsed once, compiled to a small tree, and evaluated over
whole columns with NumPy. No ROOT, no `eval`, no Python loop over rows.

```python
import pyformula

f = pyformula.compile_formula("sqrt(px*px + py*py)", ["px", "py"])
f.branches                                    # ('px', 'py')
f.evaluate({"px": [3.0, 5.0], "py": [4.0, 12.0]})
# array([ 5., 13.])

f = pyformula.compile_formula("Sum$(pt > 30)", {"pt": 1})   # 1 dimension: a collection
f.evaluate({"pt": [[10.0, 40.0, 50.0], [5.0]]})             # array([2., 0.])
```

Names are resolved when the expression is compiled, so a typo is refused before
anything is read, and the columns it will need are known before they are:

```python
>>> pyformula.compile_formula("sqrt(px + pz)", ["px", "py"])
pyformula.errors.FormulaError: 'pz' in 'sqrt(px + pz)' is not a branch, an alias or a
name this language knows; the nearest are 'px', 'py'
```

## The language

C++'s expression grammar and precedence: `+ - * / %`, comparisons, `&& || !`,
`?:`, the bitwise operators, `^` as a power, C casts (`(int)x`, `int(x)`),
`std::` and the whole of `<cmath>`. Indexing and the implicit loop are here as
they are in ROOT's `TTree::Draw`, because that is the language this engine was
written for: `m[1]` of a `[3][3]` column is `m[1][]`, `@x.size()` is the size of
the collection itself, and `Sum$`, `Length$`, `Min$`, `Max$`, `MinIf$`, `MaxIf$`
and `Alt$` loop on their own to give one value per row.

## Columns

Whatever shape the caller has the data in — NumPy arrays of one or more
dimensions, `Jagged` rows of different lengths, lists of strings, lists of
lists — it is put into one layout before evaluation: every value at the bottom
in one flat array, and above it one offsets array per dimension. That is the
layout a columnar file already keeps a list in, and it is what makes indexing
and looping mean the same thing for all of them.

## Being embedded

Nothing here knows about any dialect but C's. A language on top installs what it
adds:

- `pyformula.functions.register({"TMath::Abs": ...})` — its own call names.
- `pyformula.functions.LOOKUP = f` — a resolver for names it knows at run time.
- `pyformula.errors.use_refusal(MyRefusal)` — the exception its refusals become.
- `pyformula.jagged.convert_with("awkward", make)` — how the rows become an
  Awkward or Arrow array, and what to say when that library is missing.
- a `Whole` (`pyformula.whole.Whole`) — an object the caller holds whole, whose
  members an expression may name.

## Install

```bash
pip install ./pyformula
```

NumPy and `pyrandom` (for the C library's transcendental functions to the last
bit) are the only dependencies. The tests need pytest:

```bash
cd pyformula && python -m pytest
```

## Licence

GPL-3.0-or-later.
