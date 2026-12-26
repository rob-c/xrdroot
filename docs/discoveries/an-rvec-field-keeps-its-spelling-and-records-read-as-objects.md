An RNTuple field made as `ROOT::RVecI` must keep `ROOT::VecOps::RVec<std::int32_t>` in the file descriptor, not `std::vector<std::int32_t>`, and an RDataFrame over an RNTuple must hand records and collections of them to callables as their declared classes at every nesting depth.

## What carries the spelling

`pyroot/ntuple/fields.py`'s leaf spec returns a `CollectionSpec(kind.cxx, kind.dtype)` for an RVec of numbers; a bare type string is written as a `std::vector` field. `RNTupleDS` keeps ROOT's type names: `_as_rvec` recurses so nested projected columns are `ROOT::VecOps::RVec<ROOT::VecOps::RVec<T>>`, and `readers._element` replaces `ROOT::VecOps::RVec<` with `std::vector<` before matching a requested column type against the on-disk one.

## How records become objects

`pyroot/rdf/ntuplesource.py` walks a sequence at any depth in `_needs_objects`/`_converted_value`/`_values_as`, constructing declared-class objects with `_object` and leaving a non-`Mapping` value alone in `fields._record_value`. Converting every non-sequence column is wrong: a scalar column that stays a NumPy array or integer must not be wrapped as Python objects, or a string expression cannot compute with it.
