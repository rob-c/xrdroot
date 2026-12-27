# A namespace's functions and a using-inherited constructor are method rows

ROOT's `TClass::GetListOfMethods()` answers for a namespace as well as a class, and `GetListForObject` materialises rows a class only inherits: `using Base::name` methods, `using Base::Base` constructors, deleted overloads and the implicit copy and move pair. xrdroot previously stored only namespace data members and a class's own methods, so these queries came back empty or with the wrong `Property()` bits.

## What the translator records

`namespace_methods_of(unit)` walks every namespace body, hoists inline and anonymous namespace functions to their parent, and copies a namespace-scope `using Single::F` onto its using scope. Each function is stored as two rows: the nine-field signature row `_cxx_methods_` reads, and a metadata row `(access, special, names, defaults, template params, variadic, constexpr)`. `loading._namespace` attaches the flattened table as `__cxx_methods__` on the namespace object; `TClass._namespace_methods` reads it and `_qualified_param` prefixes a parameter's class with the namespace ROOT prints.

The engine's `_cxx_method_meta_`, `_cxx_bases_` and `_cxx_uses_` are read by `_meta_property` and the `_using_*` helpers: the base constructor's own access widened by the inheritance path gives the inherited constructor's `Property()`; a `using` method carries `kIsUsing` and the base row's metadata. `_group_methods` appends deleted rows, using methods, using constructor copy/move rows and the materialised default constructor of a derived class whose base has no default constructor.

## Handles and globals

A `TMethod` gets a session-unique `GetDeclId()`; `gInterpreter.MethodInfo_Factory` returns the same object, `MethodInfo_Delete` is a no-op, and `CallFunc_SetFunc(callf, method)` configures a `CallFunc` from a `TMethod`. `CallFunc_IFacePtr` returns an interface whose `fGeneric(obj, nargs, args, result)` invokes the configured constructor or method, unwrapping `Cell`s only. `gROOT.GetListOfGlobals()` adds a live `TGlobal` for each `SESSION` variable and prunes one whose variable has gone. `TListOfFunctions.FindObject` also falls back to a function-template instantiation, and `TObject::SysError` is a built-in signature so its prototype matches ROOT's `(const char* method, const char* msgfmt,...) const`.

```mermaid
flowchart LR
  A[Declare C++ namespace or class] --> B[namespace_methods_of / _cxx_uses_ / _cxx_bases_]
  B --> C[__cxx_methods__ and metadata attributes]
  C --> D[TClass.GetListOfMethods and GetListForObject]
  D --> E[TMethod.Property, GetSignature, GetDeclId]
  E --> F[CallFunc_IFacePtr.fGeneric invokes it]
```
