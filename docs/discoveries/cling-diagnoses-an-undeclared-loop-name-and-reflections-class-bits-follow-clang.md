# Cling diagnoses an undeclared loop name, and reflection's class bits follow clang

`gInterpreter->ProcessLine("for(i=0; i < 0;);")` reports cling's
`error: use of undeclared identifier 'i'` at the second `i`, returns zero and
continues; xrdroot's prompt path must do the same rather than raise.  A bare
`name = rhs` at the prompt whose name nothing knows is still auto-injected as
`auto name = rhs`, warning once, and a declaration that fails leaves no
variable and answers zero.  `TClass::GetClass` answers a handle for a namespace
whose `ClassInfo` has property `kIsNamespace` and class property zero, and
`ClassProperty()` answers clang's `EClassProperty` bits, zero for a union.

## What to do

`pycint.interactive.lines.run_line` checks names on the prompt path, emits
`Error in <cling>` for cling's one-point diagnostics and returns zero; keep
`Diagnostic.undeclared` for that decision.  `Unit._injected` scopes
auto-injection to one bare assignment piece.  Reflection computes the class
bits from translated `_cxx_methods_`/`_cxx_layout_` rows, and
`TInterpreter.GetDataMember(nullptr, name)` asks the session unit through the
`interpreter.global_data_member` plugin.
