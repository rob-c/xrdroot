# An `RVec<char>` is a vector of numbers, and `data()` is not

`std::vector<char>::data()` is a `char *`, and PyROOT hands a `char *` back as a `str` — so
pycxx's `vector["char"].data()` answers the text of the elements, which is what ROOT's own
tests read a buffer back through. `ROOT::VecOps::RVec<char>` inherits that `data()`, and
everything that compared or printed an `RVec` read it: `orig == copy` over two `RVec<char>`s
went through `np.equal(<U3 array, int8 array)` and died with a `UFuncNoLoopError`.

An `RVec` is a vector of *values*. ROOT's `RVec<T>::operator==` is elementwise over the
elements, whatever `T` is, and `RVec<char>` is a vector of characters — numbers, not text. So
`RVec` reads its elements with `_elements()`, which is the array itself rather than the text
`data()` spells, and compares with `_compared_with()`: another `RVec`'s elements, a string's
characters as the numbers a `char` vector holds, or the array a sequence is.

What this fixes, and where it is reached from, is roottest's `io/newstl`: its `IsEquiv` template
compares written and read-back `ROOT::RVec<char>`s, and the run died inside the comparison long
before it could judge the file.

```mermaid
flowchart LR
  P["pycxx vector&lt;char&gt;.data()"] --> T["text, as C++'s char *"]
  T --> R["RVec.data() inherits it"]
  R -.->|"np.equal(text, int8)"| E["UFuncNoLoopError"]
  R --> S["RVec._elements() = the array"]
  S --> C["compared and printed as numbers"]
```

`RVec["std::string"]` is unaffected: an object vector's `data()` was already its array, and the
elementwise comparison of two of them is unchanged.
