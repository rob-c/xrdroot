# CallFunc wrappers are generated text and a void CallFunc_ExecInt answers zero

ROOT's TClingCallFunc tests ask the interpreter for the C++ wrapper source it would generate for a CallFunc (`CallFunc_GetWrapperCode`) and execute calls through handles (`CallFunc_ExecInt`, `CallFunc_ExecWithReturn`, `ExecuteWithArgsAndReturn`). xrdroot generates a simplified `extern "C"` wrapper and answers the same handle methods rather than storing a compiled wrapper.

## What the handle must answer

`CallFunc_GetWrapperCode` returns a `str` subclass with `npos = -1`, because the translated test reads `wrapper.npos` for ROOT's `std::string::npos`. `CallFunc_ExecInt` answers `0` for a `void` function and unwraps a `Cell` result through `.value`. A `CallFunc` keeps the prototype string so execution can bind raw pointer arguments to the declared class (`_declared_types`, `_bind_argument`). `ExecuteWithArgsAndReturn` invokes the named method on the address and writes the result through `_write_out`.

## Names and methods reflection must supply

`_find_global` falls back from a template spelling such as `Func<int>` to its base `Func`. `TClass._methods()` fabricates `std::string`'s `find` overload, including the `"string"` spelling ROOT normalises `"std::string"` to, and `TClass.GetListOfMethodOverloads` returns every matching `TMethod`.

```mermaid
flowchart LR
  A[CallFunc prototype and target] --> B[_wrapper_shape]
  B --> C[extern C wrapper text]
  D[TClass method list] --> E[GetListOfMethodOverloads]
  E --> F[ExecuteWithArgsAndReturn]
```
