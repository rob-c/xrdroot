# A declared member's property bits come from the translator's metadata row

ROOT's clang reflection knows a data member's access, storage kind and flags from the C++ AST; xrdroot's declared classes get them from a metadata row the translator emits. Without that row protected and private members, using-declarations, enum constants, static/constexpr fields, anonymous unions and `int *const` all collapse to the same public ordinary field.

## What carries the bits

pycxx v2.11.53 emits `_cxx_member_meta_` on a declared class, and `namespace_members_of` records `__cxx_members__` on a declared namespace, each row as `(name, type spelling, comment, dims, kind, access, flags)`. The spelling keeps `const`, `&`, array dimensions and `*const` (through `CType.const_pointer`) so `TDataMember.Property()` can report ROOT's bits; an enum constant's empty spelling answers `""` from `GetFullTypeName` and `GetTrueTypeName`. Unnamed struct and union members inside a class are flattened into its layout; an unnamed declaration at file scope is still refused by name because it has no enclosing class to belong to.

## How reflection reads it

`TDataMember.Property()` maps non-public access to `kIsNotReacheable`, enum rows to `kIsEnum|kIsStatic`, `using` kind to `kIsUsing`, dims to `kIsArray`, and kind and flags through small tables. `TClass.GetListOfUsingDataMembers()` returns only using rows, `TListOfDataMembers` skips them, template instances substitute `_substituted_spec`, and `find_class` resolves a qualified `ns::Class` through the namespace object before the bare name. Namespace member metadata survives reopening a namespace; `GetGlobal` finds a prompt global through `global_data_member`/`DECLARED` and a pyroot attribute through the namespace dictionary.

```mermaid
flowchart LR
  A[C++ declaration] --> B[_cxx_member_meta_ / __cxx_members__]
  B --> C[TDataMember.Property]
  B --> D[TClass.GetListOfUsingDataMembers]
```
