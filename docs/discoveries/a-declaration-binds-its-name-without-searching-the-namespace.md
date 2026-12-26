# A declaration binds its name without searching the namespace

`gInterpreter.Declare("int answer() ...")` publishes the declared function on `xrdroot.pyroot`. Asking `getattr(pyroot, "answer", None)` whether the name is already there runs the namespace's full lookup, which tries to autoload the translator for the name being declared; with a test's fake `xrdroot.pycint.execute`, that failed importing `xrdroot.pycint.load` before the declaration was published.

## What to do

`_name_declared` reads `pyroot.__dict__` instead. A declared class is always bound and a function is bound unless that dictionary already holds the same function, so no autoload search happens for an ordinary declaration. `tests/test_pyroot_groot.py` covers publishing with an autoload provider that raises, and the fake-translator declaration test now passes on its own.
