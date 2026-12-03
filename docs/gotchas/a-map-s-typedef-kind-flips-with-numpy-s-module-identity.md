# A map's typedef kind flips with NumPy's module identity

`std::map<Long64_t,double>`'s `kinds` answer either the `Long64_t` class or the
`int64` dtype, and which one a process sees depends on whether NumPy was reloaded
before the class was built. The class arm of a branch's member lookup
(`addresses._code_of`, `objects._kind_code`) and the dtype arm answer the same
`'q'`, so every written file is the same either way - but the coverage gate, whose
tracer makes `pyroot.core.maths` reload NumPy, can only ever see the dtype arm, and
a bare `import xrdroot.cppstd.containers` process only ever the class arm.

```text
plain process                      under the coverage tracer
----------------------            --------------------------
containers imports numpy          coverage starts
map class built                   pyroot.core.maths imports numpy (RELOADED)
kinds = (Long64_t class, f8)      map class built
                                  kinds = (int64 dtype, f8)
_code_of takes the class arm      _code_of takes the dtype arm
both answer 'q'                   both answer 'q'
```

Do not delete the class arm as dead: a bare process reaches it and raises without
it, and `xrdroot run` of a macro that never pulls the pyroot import chain past the
reload is such a process. Do not pin a test to one arm either: which one runs is the
environment's, not the test's. What is safe is what both arms already do - answer
the same streamer code for the same typedef - so a file written by one reads in the
other.

The underlying nondeterminism is `TYPE_RESOLVER` (`cppstd.containers.set_type_resolver`):
`pyroot.stl` resolves `Long64_t` through the ROOT namespace, and the answer's identity
varies with NumPy's. Fixing that - making the resolver answer one shape for a numeric
typedef - is the real closure; until then these arms stay as the two environment-
dependent lines of the trees' coverage.
