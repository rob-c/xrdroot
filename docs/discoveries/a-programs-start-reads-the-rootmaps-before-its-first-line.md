# A program's start reads the rootmaps, before its first line

ROOT's interpreter initialises before `main` runs, and initialising reads every `.rootmap`
file on the library search path. A rootmap naming one class under two libraries is therefore
reported by an executable that never uses the class, before anything the program prints.

`roottest/root/core/recursive/recursivewarning` is that test: its `main` prints one line, and
the reference puts the line after

```
Warning in <TInterpreter::ReadRootmapFile>: While processing ./fakelib.rootmap, class
MyFakeClass was found to be associated to anotherfakelib.so although it is already
associated to fakelib.so
```

## Where the reading belongs

`xrdroot run` stands in for both a compiled program and `root -b -q macro.C`, and both of
ROOT's ways in initialise the interpreter first, so the reading happens there, before the
program starts - not in the translated program, and not once per library load.

Two things make the message match character for character: the file is named relative to the
search directory that produced it (`./fakelib.rootmap`, `.` being the first entry on the
path), and the *second* claim is the one warned about, the first having recorded the
association. `xrdroot root` has read the rootmaps since the interpreter came up there;
`xrdroot run` did not, so every program built by `xrdroot build executable` was silent about
a rootmap ROOT would have complained of.
