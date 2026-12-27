# ROOT 7 graphics classes carry their C++ layout on the Python class

A C++ reflection query can name a ROOT 7 graphics class even though xrdroot compiles no
dictionary for it. `TClass::GetClass("ROOT::Experimental::RBox")` finds the Python
`rcanvas.RBox`: `declared.find_class` asks `pyroot.rcanvas` for a `ROOT::Experimental::`
name, and `RBox` carries the layout ROOT 6.40's header declares (`fP1` at 208, `fP2` at
256, `border` at 304 and `fill` at 608 on LP64).

## How a ROOT 7 class becomes reflectable

- Give the Python class `__cpp_name__`, `_cxx_layout_` and `_cxx_offsets_`.
- `declared_class` then accepts it, so `TListOfDataMembers` lists its fields and
  `TClass::GetDataMember("border")` builds a `TDataMember`.
- `TDataMember.GetOffsetCint` answers the offset the layout walk computed; ROOT code that
  still asks CINT for a member offset sees the member's place in the object.
