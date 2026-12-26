`TSystem::GetBuildNode()` answers ROOT's configure-time `uname -a` string, stored as `fBuildNode` (`core/base/src/TSystem.cxx:3968`), not an empty value or a bare architecture. `GetBuildArch()` is the separate `fBuildArch` field (`TSystem.cxx:3936`).

## What follows for the wrapper

- `xrdroot.pyroot.core.system.TSystem.GetBuildNode()` returns `" ".join(platform.uname()[:5])` - system, node, release, version, machine - which is the shape the ROOT oracle prints and the header `stressFit.cxx` tests.
- `GetBuildArch()` remains `os.uname().machine`; the two accessors are distinct fields.
