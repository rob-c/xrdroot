# PyCppStd

C++'s standard library behaviours in Python: containers with value semantics, streams and
`printf`, the filesystem, clocks, `cmath`, cells and references — one module per header, NumPy
underneath where the C++ is arithmetic.

This is what a translated C++ program still needs after a translator has turned it into Python.
`std::vector` copies when you copy it; `std::string` has `substr`, `find`, `compare` and the
formatters; `std::ostringstream` respects `std::fixed` and `setprecision`; `printf` rounds and
pads by C's rules, not Python's; `std::filesystem::path` joins and splits; `std::map` keeps its
order. The point is not to be idiomatic Python — it is to be what the C++ said.

```python
from pycppstd.containers import std

v = std.vector["int"]([1, 2, 3])     # std::vector<int> v{1, 2, 3};
w = std.vector["int"](v)             # a copy, as C++'s copy constructor makes one
w.push_back(4)
len(v), len(w)                       # (3, 4)

from pycppstd.printf import sprintf
sprintf("%d items at %.2f", 3, 1.5)  # '3 items at 1.50'

from pycppstd.filesystem import path
path("/tmp") / "x.root"              # an operator/ that joins, as C++'s does
```

## The modules

| header | module | what it is |
|---|---|---|
| `<vector>`, `<map>`, `<set>`, `<deque>`, `<list>` | `containers` | the standard containers, with value semantics and `std::`'s type names |
| `<string>` | `strings` | `std::string`'s methods on Python `str` |
| `<iostream>`, `<sstream>` | `istreams`, `streams` | formatted input and output over a text buffer |
| `<cstdio>` | `cstdio`, `printf`, `cformat` | `printf`/`fprintf`/`snprintf` to C's rules |
| `<cmath>`, `<cstdlib>` | `cmath`, `stdlib`, `arith` | the maths and the integer arithmetic, C's way |
| `<filesystem>`, `<unistd.h>` | `filesystem`, `unistd` | paths, directories, the process's own file calls |
| `<chrono>`, `<thread>` | `chrono`, `threads` | clocks and durations |
| `<bitset>`, `<array>`, `<span>` | `bitset`, `span`, `buffers` | fixed-size things and views over memory |
| `<type_traits>` | `typenames` | what a type is, and what it can be built from |
| — | `cells`, `references`, `valuecopy`, `objects` | the value model: addresses, references, copies |
| — | `units`, `random` | the units of the standard, and its engines |

## It knows nothing of any library

There is no `T` name here and no interpreter: `from pycppstd.containers import std` imports
NumPy and nothing else. A translator that emits these names brings its own library knowledge;
a program that wants `ROOT.std` gets the same objects through the package that wraps it.

## Install

```bash
pip install ./pycppstd
cd pycppstd && python -m pytest        # 136 tests, no other package needed
```

## Licence

GPL-3.0-or-later.
