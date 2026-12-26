# ROOT's lock guard macros are namespace functions

ROOT's `R__LOCKGUARD(mutex)`, `R__READ_LOCKGUARD(mutex)` and `R__WRITE_LOCKGUARD(mutex)` macros are written as bare statements, which the translator reads as calls to undeclared names. `ROOT` supplies them as callables that lock the mutex on construction and unlock it when the returned guard is dropped, with `gGlobalMutex` sharing the collections' reentrant lock.

## What it needs

- `ROOT.R__LOCKGUARD(mutex)` takes `Lock()`, `R__READ_LOCKGUARD` takes `ReadLock()` and `R__WRITE_LOCKGUARD` takes `WriteLock()` on `mutex`, then calls `UnLock()` when its guard is destroyed.
- `ROOT.gGlobalMutex` is that same mutex object, so a bare `ASSERT_TRUE(gGlobalMutex)` holds and the lock macros have a non-null handle.
- `gInterpreter.Calc` strings that spell these macros or call `ROOT::gCoreMutex->ReadLock()` reach the same namespace names.
