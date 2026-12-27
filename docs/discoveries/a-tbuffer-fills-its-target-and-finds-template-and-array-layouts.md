A translated `TBuffer >> target` reaches its target through a reference, not as a bit shift. PyCXX only treated `>>` as an extraction when the left operand's type name contained `stream`, so `buf >> p` on a `TBuffer` called the runtime's shift operator and discarded the object the buffer made; `p` stayed null. A dialect now names its extracting classes in `extracting_classes`, and the extractor's optional `extract_for(ctype, current)` hook lets xrdroot's `TBuffer` fill a cell and answer the new value.

```mermaid
flowchart LR
    S["buf >> p"] --> E["emit: extracting_classes"]
    E --> X["istreams.extracted"]
    X --> H["TBuffer.extract_for: _Slot + __rshift__"]
```

## Reading template tags and ROOT arrays back

A `TBuffer` tag spells a template instance the way C++ does, `MyPairTemplate<int, int>`, while the declared catalogue keys it without the comma's space, `MyPairTemplate<int,int>`. `interp._description` now re-canonicalises a missed name through `class_name(parse_type(name))`. `TArrayI` and its siblings stream as a count and values with a `TArray` base that has no file streamer info, so `rdobjects.reader_for` sends those classes to `interp._embedded` instead of walking the absent base record.

## What checks it

`roottest/root/io/newClassDef/current` replays `Run.C` with the `ClingWorkAroundMissingDynamicScope` defines and exits zero, and the buffer round-trip tests in `tests/test_pyroot_reflection.py` cover both a comma-spaced template instance and a `TArrayI`.
