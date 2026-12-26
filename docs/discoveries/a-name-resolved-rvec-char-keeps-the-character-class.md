# A name-resolved `RVec<char>` keeps the character class

pycxx's `_Template._general` marks a class built for a `char` spelling with `chars = True`
so `data()` shows its elements as text. `stl.TEMPLATES` used to answer `RVec` names through a
plain `_Template` builder, which canonicalised `'char'` to the `int8` dtype before delegating
to `rvec.RVec`; that handed back the *number* class from `rvec`'s cache, and the `_general`
step then set `chars = True` on that shared class. Every later `RVec[np.dtype('int8')]` in the
same process was text too, so `vector.data()[index].item()` failed with
`AttributeError: 'str' object has no attribute 'item'` in `tests/test_vector_scalar_item.py`
after `tests/test_pyroot_rvec_memory.py` had resolved a character name.

`RVec` and its aliases now use `_RVecTemplate`, whose `__getitem__` forwards the original
spelling to `rvec.RVec`; the character class and the numeric one stay distinct no matter which
name was resolved first.

```mermaid
flowchart LR
  N["stl class_for('ROOT::VecOps::RVec&lt;char&gt;')"] --> W["old _Template builder"]
  W -->|"'char' canonicalised to int8"| R["rvec.RVec cache"]
  R -->|"numeric class"| C["set .chars = True on shared class"]
  C --> E["later RVec[int8].data() is str"]
  N --> T["_RVecTemplate.__getitem__"]
  T -->|"original spelling 'char'"| K["rvec.RVec char-keyed class"]
  K --> S["numeric class untouched"]
```
