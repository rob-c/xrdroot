A `typedef` whose declarator is followed by `(` names a **function type**, not a
variable: the parameters belong to the type. `friend X operator< <T>(…)` has two `<`s,
and the second one opens the template arguments. Both were refused as a declaration
that had lost its `;`, and ROOT's own headers are written both ways.

## What the translator saw

`pycxx` read a typedef's declarator with `declarator()`, which reads a name and hands
the rest back. For

```cpp
class BaseInfoBase {
  typedef const BaseInfoBase* init_func_t();
};
```

that left `(`, and the `;` check refused with `';' was expected, and '(' is there
instead`. It is the type of a function returning `const BaseInfoBase *`, so
`init_func_t *f` is a function pointer and `f()` is the call. `_typedef_declarator()`
now reads a trailing parameter list as the function type it is, through the same
`_function_signature()` a bare type id already used.

The other shape is a `friend` inside a class template:

```cpp
friend bool operator< <T>(const Box<T>& a, const Box<T>& b);   // arguments written
friend vec2 operator + <> (const vec2& a, const vec2& b);      // the class's own
```

The first `<` ends the operator's name - `operator<` - and what follows is its
template arguments. `declared_name()` returned the operator's name with the `<` still
at the cursor, so the parameter list was never reached. It now reads them through
`_named_template_arguments(name)`, which is also what a plain name uses for
`template <> void f<int>(int)`. An **empty** `<>` is passed over and claimed by
nobody: a `friend` may name a template this parse never saw, and telling `[]` from
"no arguments" is the difference between specialising and re-declaring.

## Where it shows

`roottest/cling/dict/runalgebra` went FAIL to PASS on this alone; `staticinit/ROOT-7775`
and `parsing/runoperatorLessThanTemplate` now parse past the line and stop on what is
next (a class defined in an included header, and a template's parameter naming a
template declared further down the file).

```mermaid
flowchart LR
    A["typedef R name(args)"] --> B["read as the function type R(args)"]
    C["friend bool operator< &lt;T&gt;(...)"] --> D["operator_name gives operator<"]
    D --> E["template arguments read next"]
    F["friend V operator + &lt;&gt; (...)"] --> G["empty list passed over"]
```
