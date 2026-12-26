A macro's `using A = ROOT::RWebDisplayArgs;` stays in the session's typedef table (`reflection.TYPEDEFS` and `interpmeta.REGISTERED_TYPEDEFS`), as it does in ROOT; a later test that translates C++ then sees `A` as a known name and can fall into the wrong branch. `tests/data/webargs.C` is the concrete leaker.

## Keep the table between tests

`tests/conftest.py`'s `_fresh_reflection_typedefs` fixture snapshots both tables before each test and restores them afterwards, resetting an untouched table to `ROOT_TYPEDEFS` or clearing it if the module was first imported during the test. Without that cleanup `test_pyroot_classedit.py` failed only when run after `test_pyroot_webwindows.py` exercised `webargs.C`.
