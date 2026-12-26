Xrdroot's file sources and RNTuple readers must not leave a file handle inside a reference cycle: Python's cyclic collector finalises unreachable objects in allocation order, so a raw `BufferedReader`/`FileIO` allocated before the `Source` that owns it can be finalised first, emitting `unclosed file` before `Source.__del__` has a chance to close it. The same ordering hides in an RNTuple field that stores its owning tuple, and in an RNTuple writer that creates a file before checking whether its options are valid.

## Allocate the source before its handle

`Source.opening(opener, name, reopen)` allocates an empty `Source`, then calls `opener()` and stores the handle. `open_root` and `friends.basket_source` use it instead of calling `Reopener` first and passing the finished handle to `Source(...)`. A dropped object then closes its handle by refcount; when a caller's exception traceback or cycle forces cyclic collection, allocation order puts the source's `__del__` before the handle's finaliser. `tests/test_pyroot_files.py::test_a_source_in_a_cycle_closes_before_its_handle_finalises` builds such a cycle and asserts no `ResourceWarning` reaches `sys.unraisablehook`.

## A field keeps only what it reads

`pyrootfile.rntuple.reader.RField` stored its owning `RNTuple`, while `RNTuple.fields` stored the field, making every read tuple a cycle that kept its source open until cyclic collection. Since pyrootfile 2.6.4 the field stores the `Store` and entry count it needs directly; dropping the tuple releases it at once and the field still answers `len` and `array`. `tests/test_rntuple_reader.py::test_a_field_does_not_keep_its_ntuple_in_a_cycle` pins it.

## Check before creating, and own what was created

`RNTupleWriter` (`_Sink.__init__`) now validates the model's emulated fields and page sizes before `_directory` creates a file, so a refused `Recreate` leaves no file on disk. `RNTupleFileWriter.Recreate` marks the container it made (`_owns_out`) and `_destruct` closes that container's handle, matching ROOT's `~RNTupleFileWriter` closing `fFile`.

```mermaid
graph LR
  Frame --> Source
  Source -- "handle allocated after" --> Handle
  RNTuple --> RField
  RField -. "keeps Store, not RNTuple" .-> Store
```
