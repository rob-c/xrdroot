# An overload set must choose by the argument's declared C++ type, not by "it is an object"

Every object parameter in a C++ overload set accepts every object here, so a
`Print(const Values &)`, a `Print(const std::vector<Values> &)` and a
`Print(const std::vector<int> &)` all *fit* a `std::vector<Values>` - and the
first one written wins. That is how roottest's `io/datamodelevolution/stl/WriteFile`
printed a vector through the single-value overload and died
`'vector<Values>' object has no attribute 'fX'`, and how `Print(fMap)` reached
for `Values` as well. The arity matched, the kind `AN_OBJECT` matched, and the
call went to a function the program never meant.

C++ ranks an **exact match over a conversion**. A value here knows the C++ type
it is, so the dispatcher can rank the same way:

| the value | where its C++ name is |
|---|---|
| a `std::vector<Values>`, a `std::map<string,int>` | `__cpp_name__` on the class `cppstd.containers` makes, spelled without `std::` |
| an object of a class the translation declared | `_cxx_layout_[0]`, the name the class's own layout carries |
| a number, a string, a null pointer | nowhere - they are read by kind alone |

and the candidate carries the type each object parameter is declared with,
emitted by `pycxx/emit_funcs._spelling` in the container classes' own spelling
(`vector<Values>`, `map<string,int>` - no `std::`, no spaces, so both sides of
the comparison are the same text). `cppstd.objects.Overloaded` then prefers

1. a candidate whose declared types all **equal** the arguments' types,
2. a candidate whose **shape** matches - the same head and the same number of
   template arguments, which is what C++ deduces for a function template, since
   `Print(const std::map<key,value> &)` is emitted with its own parameter names
   and no argument's type can ever equal that text,
3. the first candidate that fits, as before - which is also what happens when
   no parameter was named, so no program without such a name changes behaviour.

```mermaid
graph TD
    A[call f x] --> B{arity fits?}
    B -- no --> X[TypeError: no overload takes N]
    B -- yes --> C{Python kind fits?}
    C -- no --> X
    C -- yes --> D{declared types all equal?}
    D -- yes --> E[that candidate - C++'s exact match]
    D -- no --> F{head and argument count equal?}
    F -- yes --> G[that candidate - a template's deduction]
    F -- no --> H[the first candidate that fits]
```

## Why the emitted text and not the class object

The candidate tuple is written at module level, where the `Overloaded(...)` call
is made, so naming a **class** in it would be a name the module may not have yet
- an overload set can be emitted before one of its parameters' classes. C++
type names are plain strings, compare without any import, and are what
`__cpp_name__` already carries, which is why the ranking is done on text.

## The measurement

`roottest/root/io/*` measured whole either side of the change is **527 -> 529
PASS, 0 lost** (`io/evolution/enums/WriteVectorOfNonDefaultEnums`,
`io/issue-7754/write_cmssw_class_v2`), and `io/issue-7754/read_cmssw_class_v3`
moved FAIL -> DIFF. `tests/cppstd/test_cppstd_pure_objects.py` pins the three
ranks and the fall-back.
