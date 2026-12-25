A translated C++ program's `Info`, `Warning`, `Error` and `SysError` are ROOT's messages, not a
write to standard error: they go to whatever handler `SetErrorHandler` put in place, and the
default one drops those under `gErrorIgnoreLevel`. A test that checks the diagnostics of a
statement therefore sees a macro's messages only if the runtime hands them to the handler.

## Where the two paths diverged

`xrdroot.pycint.runtime.adapters` had its own private `_message()`, which wrote
`f"{level}{where}: {text}"` straight to `sys.stderr`. Two consequences:

- `gTestLastMsg`, a handler installed by `gtest/core/base/TErrorTests.cxx`, stayed empty, so
  `EXPECT_STREQ(longMessage, gTestLastMsg)` failed for `TError.LongMessage`.
- A macro that raises `gErrorIgnoreLevel` still printed, and one that installs a handler still
  printed past it — neither is what ROOT does.

`adapters._message` now calls `xrdroot.pyroot.core.messages.message`, so a translated message is
the same object a script's is: the handler is consulted, `PYROOT_SCRIPT`'s `RuntimeWarning`
substitution applies, and `Fatal` aborts through `DefaultErrorHandler`

## What `SysError` adds, and what it must not add twice

ROOT appends why the call failed: `SysError("TFile::TFile", "file X can not be opened")` prints
`file X can not be opened No such file or directory` — a space, no punctuation. That shape is
ROOT's `ErrorHandler` in `core/foundation/src/TError.cxx`, which makes room for the reason with
`strlen(sysHandler()) + 1` and writes it with `snprintf(buf + nWritten, …, " %s", sysHandler())`;
the system-message handler is `strerror(errno)`. `messages.SysError` reads
`pycxx.std.cerrno.c_errno.value` — the variable a translated `errno = 42` sets through
`emit_names`' `"errno": "c_errno.value"` — and appends `os.strerror(...)` the same way.

With no system-message handler installed, ROOT's fallback is the number in parentheses —
`snprintf(…, " (errno: %d)", errno)` — which is why the reason itself carries none. The number is
appended while `TROOT` is being destroyed, because ROOT installs its minimal handler in the
destructor and the C library's own state is not trusted then: `message (errno: 42)`.
`messages.MINIMAL_ERROR_HANDLER` is that flag, `TROOT._destruct` sets it (`delete(gROOT)` reaches
it), and `ROOT.Internal.gROOTLocal` is `gROOT`.

Internal callers that already spell the reason themselves must use `message("SysError", …)`, not
`SysError()`, or the reason appears twice — `TSystem::TempFileName` did, and
`tests/test_pyroot_session.py` caught it. ROOT's own C++ never pre-renders it.

```mermaid
flowchart LR
    M["translated SysError()"] --> A["pycint.runtime.adapters.SysError"]
    A --> S["pyroot.core.messages.SysError"]
    S -->|"appends a space and os.strerror, or ' (errno: N)'"| MSG["messages.message"]
    I["translated Info/Warning/Error/Fatal"] --> A2["adapters._message"] --> MSG
    MSG --> H{"GetErrorHandler()"}
    H -->|"a program's"| C["the handler's own function"]
    H -->|"DefaultErrorHandler"| D["gErrorIgnoreLevel, then stderr, then abort"]
```
