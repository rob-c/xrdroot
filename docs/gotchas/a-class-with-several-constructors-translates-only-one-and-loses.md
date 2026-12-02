---
title: "A class with several constructors keeps only one"
kind: "gotcha"
summary: "A macro class with a defaulted and a copy constructor translates __init__ from the copy one, so a no-argument construction fails. Fix: dispatch __init__ on arity, as overloads already are."
tags: [pycxx, constructors, overloads, vo001, rvec]
created: "2026-12-02T11:51:14.222Z"
updated: "2026-12-02T11:51:14.222Z"
---
A class in a macro may declare several constructors, and the translator writes
`__init__` from only one of them: `vo001_AdoptOrOwnMemory.C`'s
`UponCopyPrinter` has a defaulted no-argument constructor, a defaulted move
constructor and a copy constructor with a body, and the class translated to
`__init__(self, arg0)` — the copy one — so `UponCopyPrinter()` in the macro
failed with "missing 1 required positional argument: 'arg0'". The method table
the translation records already lists both constructors, so the information is
there; only the emitter's choice of one body loses it.

## The shape of the fix

The fix is an `__init__` that dispatches on how many arguments it was given:
with the copy constructor's arity, the copy body runs (the printout the
tutorial is about); with none, the defaulted constructor does nothing, which is
what `= default` means. That is the same dispatching the translator already
does for an overloaded free function or method, applied to the constructors of
one class.

```text
today:   def __init__(self, arg0):   <copy body>
needed:  def __init__(self, *args):  # the arity decides the constructor
             if len(args) == 1: <copy body>
             # the defaulted constructor: nothing to do
```

## What it blocks, and what it does not

`vo001_AdoptOrOwnMemory` (.C and .py twins) fail at this line, and the same
pattern is what a class with a defaulted and a parameterised constructor needs
anywhere in the suite. Nothing else in this iteration depends on it, so it is
recorded here rather than half-built: the emitter change has to keep the
single-constructor case writing `__init__(self, x)` exactly as it does, and the
maintainability gate is the limit to split the dispatch by.

The `.C` tutorial's later steps are separately unblocked: `RVec<T>(data, size)`,
`data()` and `push_back` all run, and the addresses it prints are pairs of
`None` in this kit because a container of an empty class holds nothing to
point at — a second, smaller gap noted beside this one.
