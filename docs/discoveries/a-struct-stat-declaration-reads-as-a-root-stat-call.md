# A `struct stat` declaration reads as a `ROOT.stat` call

The translator turns C++'s `struct stat buffer;` and `stat(name, &buffer)` into `ROOT.stat()` and `ROOT.stat(name, buffer)`. A ROOT namespace `stat` that returns an empty buffer when called without a path, and zero or minus one for an existing or missing path, lets unmodified C++ tests such as `TBufferMerger` check a file's existence.

## What it needs

- `ROOT.stat()` with no path returns an object standing for the uninitialised `struct stat`.
- `ROOT.stat(path, buffer)` returns `0` when `os.stat` finds the path and `-1` when it does not.
- The buffer itself is not inspected by the test; `TBufferMerger.CreateAndDestroyWithAttachedFiles` only compares the answer with zero.
