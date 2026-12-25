A `.rootrc` line separates its name from its value with a colon, an equals sign **or nothing but
whitespace**, and `gEnv` reads the user's file from `$ROOTENV_USER_PATH` when that variable names
a directory. Both were wrong, and `roottest/root/core`'s `TEnv` and `customRootrcPath` are the
two tests that say so.

## What the tests write, and what ROOT reads back

ROOT's own `core/base/test/TEnvTests.cxx` builds its fixture with `SetValue("string",
"mystring")`, which appends a line to the file it is writing. Its `WriteFile` then prints
`string          mystring` — separator gone — and `ReadFile` reads `mystring` back. A reader
that only splits on `:` reads no name at all and every value is lost.

A separator that *is* there is consumed, not kept: `double = 99.99` is the record
`('double', '99.99')`, where keeping it gives `'= 99.99'` and every `GetValue("double", 0.0)`
answers the default.

Quotes stay part of the value: `quotedstring = "my quoted string"` reads back with its quotes,
as ROOT's own reference file prints it.

## `ROOTENV_USER_PATH`

`roottest/root/core/CMakeLists.txt` runs its macros with `ENVIRONMENT
ROOTENV_USER_PATH=.../customrootc`, and `customRootrcPath.C` demands
`gEnv->GetValue("customVal.customVal", (int)-1) == 1` from the `.rootrc` in that directory. So
the user's file is `$ROOTENV_USER_PATH/.rootrc` when the variable is set and `~/.rootrc`
otherwise — a single helper, `_user_file(name)`, answers both the named `TEnv` and `gEnv`.

## The cwd-vs-home guard was a bug

`TEnv(name)` read the local file only when the working directory was not the home directory,
which assumed the two files are the same one. ROOT reads both, always, at different levels —
`kEnvUser` then `kEnvLocal` — and a working directory that happens to be `~` is not a special
case. Reading the same path twice is the same resources at the later level, which is what
`SaveLevel` then reports.

## Where the code is

`src/xrdroot/pyroot/core/environ.py`: `_resource(line)` gives a line's `(name, value)` or
`(None, "")` for a blank or comment line; `_user_file` is the one place `ROOTENV_USER_PATH` is
read; `_rewrite` drops the records it is rewriting by the same `_resource` name, so a line
written with whitespace alone is found again.
