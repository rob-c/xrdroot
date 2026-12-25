# A container's `value_type` is the argument of its instantiation

ROOT's templates name their elements through their parameter — roottest's `io/newstl` fill is
`template <typename T> void fill(const T &v) { typename T::value_type val = ...; }`, run over
`ROOT::RVec<T>`, `ROOT::RVec<T *>` and `std::vector<T>`. A translated instance has to know what
`T::value_type` is, and nothing in the macro says it: the argument of the instance does.

The ROOT dialect answers `member_types` with `_container_members` first: for `ROOT::RVec<T>` (by
its last name part, any qualification) it gives `value_type = T` and `size_type = unsigned long`.
`std::vector` and `std::string` already know their own. The order matters — the container
aliases are asked before the ntuple and DNN providers, which answer names of their own — and the
instance body is then emitted with the real element type, `val = int(v[0])` rather than a call to
a `value_type` nothing declares.

```mermaid
flowchart TD
  I["instantiation ROOT::RVec&lt;int&gt;"] --> M["member_types(name, args)"]
  M --> C["_container_members: value_type = args[0]"]
  C --> B["instance body: typename T::value_type = int"]
  M --> N["_rntuple_members / _dnn_members"]
```

A name that is not `RVec` at all, or carries no type argument, falls through to the other
providers unchanged.
