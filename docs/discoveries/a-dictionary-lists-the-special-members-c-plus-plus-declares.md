A class's `GetListOfMethods()` describes the members C++ **implicitly declares** for
it, not the ones its source wrote. A class that declares no constructor at all gets
six rows, beginning with the default one; a user-declared destructor takes the move
pair away and leaves the copy pair; and a constructor **template** is not among the
rows at all - it lives in `GetFunctionTemplate`. Each row is labelled with its own
name, so the two `operator=` rows read `operator=` and not the class name.

## The six C++ declares

`reflection.py`'s `_implicit_specials()` described one row - the copy constructor -
for every class. The ROOT 6.40.04 oracle lists considerably more, and what it lists
follows C++'s own rules:

| Written in the source | Rows the dictionary lists |
|---|---|
| `struct Nothing { int a; };` - no constructor | `()`, `(const Nothing&)`, `operator=(const Nothing&)`, `(Nothing&&)`, `operator=(Nothing&&)`, `~Nothing()` |
| a constructor and nothing else | `(char*)`, `()`, the copy pair, the move pair, `~T()` |
| `~T()` of its own | `~T()`, `()`, the copy pair - and no move pair |
| a move constructor or assignment | the destructor, its own rows, the copy pair deleted-to-nothing |

So four decisions, each one line in `_own_specials()`:

- **the default constructor** is added when no constructor row is present at all
  (`default = not taken`), because a class that declares any constructor has
  suppressed C++'s own;
- **the copy pair** is added whenever any constructor is declared, since an ordinary
  constructor does not suppress it;
- **the move pair** is added unless the class wrote a move operation, a destructor, or
  a copy operation - any of which suppresses both;
- **the destructor** is always added (`~T()`, `void`, no arguments).

`_takes()` compares a normalised signature against what the row would have been
written as, so `(const T&)` and `(const T &)` are the same suppression.

## A constructor template is no constructor of the class

`Declared` in the note's test source declares

```cpp
template <class T = float> Declared(char) : fMember(T()) {}
Declared(char *) {}
Declared() = default;
```

and the oracle lists **four** constructors: `(char*)`, `()`, the copy pair member,
and the destructor - while `GetFunctionTemplate("Declared")` answers the template.
The Python attribute is no method of the class either, so `_made_methods()` filters
`_cxx_methods_`' template rows out of the list with `if not signature[7]` but still
counts the name as spelled, which is what keeps `hasattr(TClass, "Declared")` and the
listing consistent.

## A row's name is its own

`TMethod` is a `TNamed`, so `TMethod(name, self, each)` builds a method called *name*
and silently loses the row's own name: the first probe printed
`TheStruct (const TheStruct&)` twice and `TheStruct (TheStruct&&)` twice, with no
`operator=` rows at all. `TMethod(each[0], self, each)` is the fix, and it is the
reason a test that counts rows alone cannot see this bug - the count was right and
every label was wrong.

## Where it shows

`roottest/cling/dict/assertTmpltDefArgCtor` compares `GetListOfMethods()` against a
count for each of its three classes, and `tests/test_pyroot_reflection.py` now pins
all four oracle listings. The oracle probe needs `void <stem>()` in the macro and
runs interpreted (`-l -b -q`); ACLiC is unusable on this machine.

```mermaid
flowchart TD
    S["source declares ..."] --> C{"any constructor row?"}
    C -- no --> D["add () first"]
    C -- yes --> E["no default constructor"]
    S --> M{"move, destructor or copy written?"}
    M -- no --> F["add the move pair"]
    M -- yes --> G["no move pair"]
    S --> X{"constructor template?"}
    X -- yes --> Y["GetFunctionTemplate, not a method row"]
```
