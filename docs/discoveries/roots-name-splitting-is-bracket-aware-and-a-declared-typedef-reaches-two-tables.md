ROOT splits a type name at the brackets it is actually in: a `>` written inside a template argument's own parentheses — `std::conditional<(1 < 32), int, float>` — closes no bracket, so the argument is `(1<32)` whole and the commas after it separate real arguments. The scope of a declaration is the **last** top-level `::` of its last space-delimited word, an array's own `[`/`]` count as brackets too, and two closing brackets are never written together: `ShortType` answers `Bar::Ref<vector<int> > >`.

## What each half of the gtest needed

`gtest/core/foundation/testClassEdit`'s eleven cases now split 10/11, and each failure it opened was a different half of the same story.

- **`SplitFunction`** wants one scanner that knows three kinds of bracket at once. `_outermost(text, wanted)` counts `<>`, `()` and `[]` separately and takes the last match outside all of them, so `abc<xyz>::bar<foo> cde::fgh<ijk>::foo<bar>` splits at the `::` before `foo` and `ret fgh<(i > 2 ? 3 : 4)>()` keeps `(i > 2 ? 3 : 4)` as one template argument.
- **`TSplitType`** runs the same scan over a template's argument list, so `std::conditional<(1 < 32), int, float>` is five elements — `std::conditional`, `(1<32)`, `int`, `float` and ROOT's trailing empty string — and `Foo<int[3]>` is three.
- **`ShortType`** drops the whitespace a name was written over several lines with, and separates adjacent closing brackets.

## A typedef a session declared has to reach both tables

`gInterpreter->Declare("typedef const int mytype_t;")` must make `TClassEdit::ResolveTypedef` answer `const int`, and `GetNormalizedName("MyMap")` must see through a `std::map<int,int,std::less<int>,MyAlloc>` alias. The parser already collects a program's own `typedef`/`using` into `Program.aliases`, so `pycint.declaring.declared_aliases` hands them back and `pycint.execute.run_source` fans them into **both** resolvers — `pyroot.core.reflection.TYPEDEFS` and `pyroot.core.interpmeta.REGISTERED_TYPEDEFS` — before the declaration runs, the same way a loaded library's aliases are fanned in.

## A container's default argument is only default while its neighbours are

`map<int,int,std::less<int>>` normalises to `map<int,int>` and `set<char,std::less<int>>` to `set<char,less<int> >`, but `map<int,int,less<int>,MyAlloc>` keeps `less<int>`. The defaults are asked about **last index first** and the dropping stops at the first argument that is not one, so a real allocator keeps the comparator in front of it. `classedit` has its own table (`_DEFAULTS`) and asks `IsDefAlloc`/`IsDefComp`/`IsDefPred`/`IsDefHash`; `cppstd.typenames.normalize_name` alone is wrong here — it drops `less` over a `set` unconditionally.

## A macro's `std::string` local is a cell, so the call that fills it needs an out-parameter

```mermaid
graph LR
    A["std::string out;"] --> B["out = '' in the translation"]
    B --> C["split.ShortType(out, mode)"]
    C -->|"no OUT_PARAMETERS entry"| D["a str has no assign: nothing written"]
    C -->|"('ShortType', 2): (0,)"| E["out is a Cell: _written_into sets .value"]
    E --> F["std::cout << out prints the answer"]
```

ROOT's `TSplitType::ShortType(std::string &answer, int mode)` writes through its first argument, and the value form `TClassEdit::ShortType(name, mode)` reads its first argument. One entry in `pycint.dialect.OUT_PARAMETERS` covers the writing form; `classedit`'s `_spelling` unwraps the cell the reading form may then arrive in.

## What is still open

- `ShortType` on a spelling that carries a `>` inside parentheses — `std::conditional<(1 < 32), int, float>` — answers `std::conditional<(1<32),int,floa> >`. The truncation is in `cppstd.typenames`'s parser, which is not paren-aware; the fix belongs in that project.
- `ResolveTypedef("const mytype_t&")` answers `const const int&` where ROOT answers `const int&`: the `const` of the typedef's target is not collapsed against the one in front of it.

## An ACLiC `#pragma link` may name a template instance the translation only stubbed

`SplitType`'s last line runs `.L file_16199.C+` and asks `TClass::GetClass("o2::dataformats::AbstractRef<25,5,2>")` for its `TStreamerInfo`. `_aclic_selected` used to drop the whole selection whenever its length was not smaller than the classes the translator found, so a `#pragma link` naming a template instance that the translator wrote as an uninstantiated stand-in vanished from `Library.selected` and no dictionary was noted for it. The selection now survives whenever it differs from the translated class list, and loading notes any selected name carrying `<` through `note_selected_instance`, which gives `TClass` an empty layout so `GetStreamerInfo()` answers a `TStreamerInfo` whose `ls` runs (the template's members are not translated for the stand-in).
