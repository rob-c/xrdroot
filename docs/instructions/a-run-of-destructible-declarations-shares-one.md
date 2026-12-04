# A run of destructible declarations shares one guard

The translator's scope-end guard is per *scope*, not per declaration: when several
destructible locals sit in a row — `std::ofstream o01("a"); std::ofstream o02("b"); …` —
C++ runs all their destructors at the same scope end, in reverse construction order, so
one `try:`/`finally:` holding all the `._destruct()` calls in reverse order is the meaning.
ROOT's own `roottest/root/io/datamodelevolution/01/test2.cxx` declares twenty-six log
streams in a row, and one guard per declaration nests past `CO_MAXBLOCKS` — the Python
compiler refuses the translation with `too many statically nested blocks` before a line
runs.

`pycxx.emit_stmt.statements()` merges a *run* of declarations: `_declares()` says whether
a statement declares a destructible, and a run of them shares the guard the first would
have had alone. A declaration that is *not* destructible ends the run, because the
statements between the destructible ones may read the earlier locals — the guard's
`finally:` must not move a destructor ahead of a statement that uses the object.

## The failbit the streams share

An `std::ofstream` on a path it cannot open sets failbit, and every `<<` is a no-op —
never an exception. The streams module's `open()` catches the `OSError`, points at an
`_Unopened` sink, and writes discard quietly; the same is true of a default-constructed
stream. ROOT's own tests open twenty-six streams into `../logs/01/`, a build-tree
directory the harness may or may not have made, and rely on the silence either way.
