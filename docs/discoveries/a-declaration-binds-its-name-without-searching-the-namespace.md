# A declaration binds its name without searching the namespace

`gInterpreter.Declare("int answer() ...")` publishes the declared function on `xrdroot.pyroot`. Asking `getattr(pyroot, "answer", None)` whether the name is already there runs the namespace's full lookup, which tries to autoload the translator for the name being declared; with a test's fake `xrdroot.pycint.execute`, that failed importing `xrdroot.pycint.load` before the declaration was published.

## What to do

`_name_declared` now asks only the namespace's own dictionary, a macro's variables and the session's `DECLARED` table. A declared class is always bound; a function is bound only when those places do not already answer its name with that exact object, so `__getattr__` keeps returning the live overload set as later lines declare more overloads. `tests/test_pyroot_groot.py` covers publishing with an autoload provider that raises and hiding a macro variable, and `tests/test_pycint_session_functions.py` keeps the overload-set tests passing.
