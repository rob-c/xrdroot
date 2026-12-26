# An object RVec keeps its inline storage and moves a small side

`ROOT::VecOps::RVec<T>` of a class or `std::string` has the same two storage classes as a
numeric one. A vector built in place starts inline (`isSmall()` true); once it holds more
objects than fit (`64 / sizeof(T) - 16`, read from the declared class's `_cxx_size_`), or is
constructed from a pointer and a count, it is not inline (`isSmall()` false). `clear()` on a
vector that adopted borrowed memory releases it and returns to inline storage, as
`RVecImpl::resetToSmall()` does; an owned vector clears its objects but keeps its allocated
buffer. `std::swap` of an inline side moves its elements one by one - so a type whose copy
throws aborts the swap before either vector changes - and, when the two storage classes
differ, leaves both vectors allocated, as the numeric RVec does.

The object element class pycxx hands to `RVec` is opaque and carries no size, so
`_object_capacity` resolves its `__cpp_name__` through the interpreter's declared classes to
find the layout size. `_ObjectRVec.std_swap` copies only the inline side with
`copy.deepcopy`, which is how a program's generated copy constructor runs and throws, while a
regular side keeps its own storage.
