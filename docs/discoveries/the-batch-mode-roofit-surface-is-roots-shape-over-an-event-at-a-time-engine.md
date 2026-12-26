# The batch-mode RooFit surface is ROOT's shape laid over an event-at-a-time engine

ROOT's vectorised PDF tests do by hand what a compiled likelihood does: they call
`RooFit::Detail::compileForNormSet<RooAbsReal>(pdf, normSet)`, turn the dataset's
columns into spans with `RooFit::BatchModeDataHelpers::getDataSpans(...)`, hand each
column to a `RooFit::Evaluator` and read `Evaluator::run()` as a `std::span<const
double>`. xrdroot's engine has no batch interface, so `src/xrdroot/pyroot/roofit/batch.py`
gives the translated test that surface and evaluates one event at a time.

## A function template is a subscript on the callee

The translator spells `compileForNormSet<RooAbsReal>` as
`ROOT.RooFit.Detail.compileForNormSet['RooAbsReal'](real, normSet)`. A `@staticmethod`
is not subscriptable, so `batch._CompileForNormSet.__class_getitem__` answers the class
itself and `__new__` forwards to the engine's `Detail.compileForNormSet`; the template
argument is dropped, as the element type of a `std::span` is. `RooFit::Detail` is a
namespace object, and setting `Detail = batch.Detail` keeps `JSONNode` and `JSONTree`
the engine's own classes.

## The span must be the std host's class

`getDataSpans` answers entries with `.first` (the variable) and `.second` (a span over
the dataset's NumPy column), so `item.first.GetName()` reads like ROOT's `DataKey`.
`Evaluator.run()` must return an object with `begin()` and `end()`, because the emitted
code does `out.assign(results.begin(), results.end())`. That is `std.span` (the
`_Span` class in `pycxx/std/containers.py`), not the bare `cppstd.span.span`, which has
no iterators. `std.span['double'](...)` is accepted at runtime, but mypy rejects it
because `std.span` is typed as the class rather than a `_Template`; call
`std.span(values)` directly and the answer is the same `_Span`.

## Pointer arithmetic on a vector's element must move the address

The test builds each chunk's span from `&(outputsBatch[0]) + begin` and
`&(outputsBatch[0]) + begin + len`. `ItemRef.__add__` deliberately returns the
element's *value* for a pointer into a container (a lambda taking an element by copy
does arithmetic on the value), so the translator must emit `pointer_moved(ItemRef(...),
count)` there. It already did for a declared `std::vector<double>`; pycxx v2.11.28 also
does it when the vector came back from a lambda, whose deduced return type the
translation cannot name and whose element type is therefore unknown.

```mermaid
flowchart LR
    P["pdf + RooArgSet(x)"] --> C["Detail.compileForNormSet['RooAbsReal']"]
    C --> N["RooNormalizedPdf gauss_over_gauss_Int[x]"]
    D["RooDataSet"] -->|getDataSpans| S["map entry (first, second span)"]
    S --> E["Evaluator.setInput(name, span)"]
    N --> E
    E -->|"run(): one event at a time"| R["std.span (has begin/end)"]
    R --> V["std.vector<double>.assign(begin, end)"]
```

## Numbers

For `RooGaussian("gauss", ..., x, mu=1, sigma=1.5)` at `x = -1, 0, 2`, ROOT 6.40.04
prints `0.10934004989188158`, `0.21296533722503438`, `0.21296533722503438`; the
evaluator returns those and agrees bit for bit with the compiled model's scalar
`getVal()` at each event. `Evaluator.run()` with no column matching a variable of the
model answers an empty span, as the `if name in leaves` filter drops every column.
