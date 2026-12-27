ROOT's `dataframe_interface.cxx` `Describe` test checks three things that looked separate: a
tree in no file reads `(in-memory)` and lists every friend, a `Define` whose body is
`ROOT::RVec<float>({...})` is a column of that registered type, and `Description::Print`
reaches a redirected `std::cout`.

## What the layer has to do

- `RDataFrame(tree)` wraps the internal tree or chain in a plain pyrdf `Table`, whose
  `root_description()` prints `in file <file>` even for an in-memory tree. `attach_description`
  replaces it with `RTTreeDS::DescribeDataset`'s words: `Dataframe from TTree NAME
  (in-memory)` or `in file PATH`; a chain says `in file` for one part and `in files` with one
  indented path per part otherwise.
- Friends are `with friend` (singular) or `with friends`, followed by `  NAME (ALIAS) PATH`.
  A chain friend with several parts gets one indented `TREE PATH` line per part; an
  in-memory friend has no path and ends its line. Trees hold friends in `_xrd._friends`
  and chains in `_xrd._beside`, while a PyROOT chain wrapper keeps them on `_friends`; a
  `_FriendSource` therefore formats `self.friends` through `_friend_table`.
- A jitted `auto` function has no `__cxx_returns__` and an empty probe tells the engine
  nothing of its values. `_constructed_type` reads the template call's `targs` - mapping
  bare `RVec` and `ROOT::RVec` to `ROOT::VecOps::RVec` - and spells them with `type_text`
  and `short_type`.
- `RDFDescription.Print` used the engine's Python `print`, invisible to a macro's
  `std::cout.rdbuf` capture. It now writes through `cppstd.streams.cout` inside
  `unflushed()`, as `operator<<` does.

```mermaid
flowchart LR
  Frame["ROOT.RDataFrame(tree)"] --> Table["pyrdf Table"]
  Table --> Attach["attach_description -> _tree_description"]
  Attach --> Friends["_xrd._friends / _xrd._beside"]
  Frame --> Define["Define('v', template call)"]
  Define --> Type["jitted._constructed_type"]
  Frame --> Print["Describe().Print()"]
  Print --> Cout["cppstd.streams.cout"]
```
