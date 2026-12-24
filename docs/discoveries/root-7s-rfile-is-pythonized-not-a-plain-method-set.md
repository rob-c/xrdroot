ROOT 7's `RFile` is a C++ class whose Python face is a *pythonization*: `Put` takes two forms, `ListKeys` takes three booleans, and every refusal comes back as `ROOT::RException`. xrdroot had each of them as a plain Python method with C++'s signatures, so ROOT's own `io/io/test/rfile.py` (the rootsuite test `pyunittest/io/io/rfile_py`) failed four of its six cases while the reading and writing underneath was right.

## The pythonization, exactly

ROOT's `bindings/pyroot/pythonizations/python/ROOT/_pythonization/_rfile.py` at v6-40-04 is short enough to quote the three parts that matter:

```python
def _ListKeys(rfile, basePath="", listObjects = True, listDirs = False, listRecursive = True):
    flags = (listObjects * RFile.kListObjects) | (listDirs * RFile.kListDirs) \
            | (listRecursive * RFile.kListRecursive)
    return rfile._OriginalListKeys(basePath, flags)

class _RFile_Put:
    def __call__(self, name, obj):
        if isinstance(obj, str):
            className = "std::string"
        elif not hasattr(type(obj), '__cpp_name__'):
            raise TypeError(f"type {type(obj)} is not supported by ROOT I/O")
        else:
            className = type(obj).__cpp_name__
        self._rfile.Put[className](name, obj)

    def __getitem__(self, template_arg):
        return self._rfile._OriginalPut[template_arg]
```

`ListKeys` therefore does **not** take a flags integer positionally, and `Put` is an object with `__call__` and `__getitem__`, not a method — `RFile.Put["std::vector<int>"]("bar", [2, 3])` is a real call ROOT's test makes, and a plain method answers `TypeError: 'method' object is not subscriptable`.

## What that means for the port

| ROOT's test expects | xrdroot now does |
|---|---|
| `ListKeys("", listDirs=True, listObjects=False)` | the three booleans build the flags, defaulting to objects-and-recursive |
| `Put("foo", 2)` | `TypeError: type <class 'int'> is not supported by ROOT I/O` |
| `Put["std::vector<int>"]("bar", [2, 3])` | `WriteObjectAny(obj, "std::vector<int>", name)` |
| `Put("str", "foobar")` then `Get("str") == b"foobar"` | a `std::string` key reads back as `pycxx.std.containers.string`, which compares with `bytes` |
| `assertRaises(ROOT.RException)` around `Put` on a read-only file | `RFileError` inherits `RException` (moved to `xrdroot/errors.py`, ntuple's face re-exports it) |

Two of these touch an engine: `std::string.__eq__` accepting `bytes` is `pycxx` (v2.11.5), because cppyy converts the bytes to a `std::string` before comparing and a script that writes a string and reads it back compares the two.

## Why `RException` had to move

`RException` and `RError` lived in `pyroot/ntuple/model.py`, so `ROOT.RException` was the ntuple module's class and a refusal from `RFile` was not one of them. They are ROOT's own C++ exception surface, not an ntuple detail; `xrdroot/errors.py` is where every other ROOT-facing exception base lives, and `ntuple.model` now imports both, keeping its `__all__` and every call site unchanged.

## Checking it

`io/io/test/rfile.py` from the checkout runs as-is against the namespace, and is the thing to rerun:

```bash
cd /tmp/rfiletest && cp <rootsrc>/io/io/test/rfile.py . && \
  PYTHONPATH=<xrdroot>/src:<xrdroot>/src/xrdroot/cli/spawned \
  <xrdroot>/.venv/bin/python -m pytest rfile.py -q
```

Six cases pass. Adding a `RFile` pythonization detail later means asking whether it is in `_rfile.py` before designing it: the C++ signature in `RFile.hxx` and the Python face the tests use are two different things.
