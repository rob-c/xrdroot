# A result nobody reads throws at the semicolon that destroys it

ROOT's foundation layer answers a call that may fail with `ROOT::RResult<T>` — the value, or
the `ROOT::RError` saying why there is none — and its destructor **throws** when an error was
never looked at, so `TestFailure();` alone on a line ends the statement with an exception.
xrdroot now reproduces that, the "only warn while the stack is already unwinding" rule beside
it, and the exact report text, because `core/foundation/test/testException.cxx` asserts all
three and `gtest/core/foundation/testException` is one of ROOT's own tests.
`pyroot/core/results.py` is the result; `errors.py`'s `RError`/`RException`/`RLocation` carry
the frames.

## The report is the message, then `At:`, then one line per frame

`RError::GetReport()` (`core/foundation/src/RError.cxx`) writes the message, `"\nAt:\n"`, and
then `"  <function> [<file>:<line>]\n"` for each frame with a newline after the last — no
frame at all means the message alone, bare. Frames are added as the error travels outwards, so
the innermost function is first: `testException` asserts frame 0 holds `TestSyscall(bool)` and
frame 1 `TestChain(bool)`. `RException::what()` **is** that report, and `GetStackTrace()`
answers the frames, so a caller that only reads `what()` still sees the whole chain.

## Reading the value the wrong way says so inside the error

`ThrowOnError()` and `Inspect()` both set `fIsChecked` — `RError.hxx` is explicit that this
also keeps the destructor from warning afterwards — and they append
`" (unchecked RResult access!)"` to the message before throwing. `Unwrap()` throws the error
unchanged. Because the flag is set first, a second read of the same result adds the suffix
once and not twice; a test that asserts the text twice over is asserting that.

## A destructor may not throw while the stack unwinds

`~RResultBase() noexcept(false)` throws only when `std::uncaught_exceptions() == 0`; otherwise
it makes ROOT's `Warning in <ROOT::RResultBase::~RResultBase()>: unhandled RResult exception
during stack unwinding` and returns, since an exception out of a destructor during unwinding
ends the program. Python's equivalent test is `sys.exc_info()[0] is None`, and the translated
`guards` scope writes the destruction in a `finally:` — exactly the position where a second
exception would replace the one already passing through.

## Forwarding reads the error out of the argument

`RResultBase::ForwardError` is **static** and takes the result it forwards from as its only
argument: it adds the caller's frame to *that* result's error and answers the error, so
the object it is asked on keeps whatever it held. A translated `R__FORWARD_ERROR(res)` names
one object twice — `res.ForwardError(std::move(res), loc)` — and the frame lands on it once.

```mermaid
flowchart TD
   A["a statement's result is destroyed"] --> B{"error?"}
   B -- no --> Z["nothing happens"]
   B -- yes --> C{"looked at<br/>(fIsChecked)?"}
   C -- yes --> Z
   C -- no --> D{"another exception<br/>unwinding?"}
   D -- no --> E["throw RException<br/>(the report)"]
   D -- yes --> F["Warning: unhandled RResult exception<br/>during stack unwinding"]
```

## The holder a result hands back has no type here

`auto move_inner = res.Unwrap();` has no C++ type the translation can name — `Unwrap()` is a
call of a library class — so `move_inner.reset()` is written as the plain call it is, and the
holder is pycxx's `Cell` (pycxx `v2.11.22` answers `reset`/`release` on it for that reason). A
type the program does have, `std::unique_ptr<int> p`, still goes through `reset_pointer`. The
other half is in the dialect: `guards` names `ROOT::RResult` so a local is destroyed at the
scope's end, `discarded` names `_destruct` so a temporary nobody bound is destroyed at its `;`,
and `wrapped_values` lets `return 42;` build the wrapper from the value. `ROOT.RResult` stays the
foundation class — the ntuple layer subclasses it to make the throw a Python `ValueError` too,
and does not export its own under ROOT's name, since one `ROOT::RResult` exists in C++.

Verified by `xrdroot run rootsrc-6.40/core/foundation/test/testException.cxx`, ten of ten
tests, and by `tests/test_pyroot_core_results.py`, which runs seven of those bodies end to end.
