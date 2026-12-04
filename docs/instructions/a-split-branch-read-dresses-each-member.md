# A split branch read dresses each member as the class asked for

A split branch of objects — `TBranchElement` `fID` -2 with children — is read into one
object a member at a time, and the read must *dress* what the columns carry:

- a member that is a class of its own becomes an instance of the class the session
  declares for it — not the dict the columns arrive as — the record's members filled by
  name, so ROOT's own data-model-evolution dump walks the new model's objects (`01/test3`);
- a base class named as a column of its own fills the base's members onto the object,
  exactly as the same base nested in a whole record's row is filled;
- a column prefixed with the branch's own name — `TestA.m_c` — names its member after the
  prefix.

The class the read is *into* is the class the reader asked for, by name: a pointer whose
declared type the session declares wins over the branch's own class, so a file an older
model wrote (`ClassAIns` in the file) is read into the new model's class (`ClassAIns2`)
and the members fill by name. When nothing declares the pointer's type, the branch's
class stands, as it always did.

The engine's own objects keep their old answer: a `GenVector` four-vector's leaf names its
coordinate by its last part (`fCoordinates.fZ`), which the coordinate read takes; a
dotted name whose tail is not one of the four Cartesian names still binds by the last
part, as it always did.

## What is not yet dressed

A *whole* (unsplit) branch of a declared class is read through `rebuilt`, which today
fills the class's own members and drops the base row's, and a branch class nothing
declares under a declared request becomes a dict rather than the class that was asked
for — both measured on a `Branch(name, &ptr, 32000, 1)` file, both walls of the
`_Whole` path, priced in the ledger.
