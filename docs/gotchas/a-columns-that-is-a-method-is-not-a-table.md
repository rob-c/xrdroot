A `columns` that is a method is not a table. The writer decided "is this a table?" by asking for a `column_names` or `columns` attribute, and a `RooDataSet` answers with a bound method — so writing one iterated a method and died, some distance from the line that asked. Ask whether the answer is callable, and only then read it as names.

## Where it bites

`d.Write()` in `rf402_datahandling.C` walked into `writer._table`, whose body is
`{str(name): np.asarray(obj[name]) for name in names}`; `names` was `RooDataSet.columns`,
a method, so the iteration raised `TypeError: 'method' object is not iterable` with a
traceback that names the writer, not the caller.

## What a dataset persists as

RooFit streams a `RooDataSet` through its own streamer, which this kit does not have.
`RooAbsData::Write` therefore hands the current directory a mapping of observable name to
values, and `TDirectoryFile::WriteTObject` writes a mapping as the tree of its columns.
The data survives a round trip (read back by column, four events of `x`/`y` intact); the
key's class is `TTree`, not `RooDataSet`, so the tutorial is DIFF on the `ls()` line — the
honest limit until RooFit's streamers land.

## The general rule

`getattr(obj, "columns", None)` answers for a dict-like table and for any class with a
`columns()` method; `callable(names)` tells them apart. The same test would catch
`column_names` on a class that computes it.
