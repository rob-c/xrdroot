# pyrntuple

RNTuple — ROOT 7's columnar successor to the `TTree` — read and written in
pure Python, with nothing but NumPy and the standard library under it.

**Reading.** `pyrntuple.open(path)` reads an RNTuple from a local ROOT file:
the header describing the schema, the page list saying where every page went,
the footer pointing at it, compressed pages of column values in clusters of
entries, each page sealed with its XXH3. Columns come out as NumPy arrays —
or as pandas, Awkward Array, Arrow, Polars or PyTorch tensors, each imported
only when asked for. The reading half of a ROOT file's envelope comes along
(the header, the top directory's keys, the anchor), which is all finding an
RNTuple costs; the rest of the ROOT format and every remote transport belong
to the wider library this package was cut from.

```python
>>> ntuple = pyrntuple.open("ntpl001_staff.root")      # doctest: +SKIP
>>> ntuple["Age"].array()[:3]                          # doctest: +SKIP
array([49., 29., 44.], dtype=float32)
```

**Writing.** `pyrntuple.writer` writes an RNTuple the way ROOT lays out its
own: a page of values per column per cluster, each page compressed with the
file's algorithm and followed by its checksum; then, on close, the header
describing the schema, the page list, the footer and the `ROOT::RNTuple`
anchor. Fields are declared once with `RecordSpec`, `CollectionSpec` and
`LowPrecisionSpec`, entries are filled, and clusters flush as they fill. A
float can be stored in fewer bits than it holds — an IEEE half, the top bits
of its own pattern, or a count of steps between two values. The writer takes
the sink a host file layer provides and asks it two things: where a payload
went, and which algorithm and level the file compresses with. A compressor is
installed by that caller (`use_compression`); a bare writer writes uncompressed
pages, which need none.

The `Jagged` class the wider library's trees and formulas share lives here,
and so do the streamer-free format rules: anything whose layout is beyond
doubt is written, and anything else — variants, collections of strings — is
refused by name, on the principle the writer keeps: a file ROOT misreads is
worse than an error message.

## Dependencies

NumPy (>= 1.22). Nothing else.

## Install

```bash
pip install -e .          # from this checkout, with the tests
pytest                    # no ROOT needed
```

GPL-3.0-or-later.
