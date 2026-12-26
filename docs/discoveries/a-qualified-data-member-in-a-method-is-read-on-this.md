In a non-static member function, C++ lets a non-static data member be named through its class; GoogleTest's typed tests spell it `TestFixture::m1`, and it is the current object's member, not a class attribute. The translator emits `self.m1` for that qualified name when the named class is the method's class or one of its bases.

## What the translator does

`TestFixture` is a typedef of the fixture template's instance, so substituting it turns `TestFixture::m1` into `testMatrix__TMatrixF::m1`. Qualified names were resolved only against static members, constants and methods; an unresolved one fell back to the host attribute `ROOT.testMatrix__TMatrixF.m1`, which failed with `type object ... has no attribute 'm1'`. Now a qualified data member whose owner is in the current class's lineage resolves to a field symbol, which uses `self`, and the member is found through the owner's own bases too. A static member function and a class unrelated to the current method still do not resolve a field on `self`.

This fixes the ten `testMatrix/0` and `testMatrix/1` typed-test failures of ROOT's `testMatrixT.cxx`; the engine test `test_a_typed_test_reads_a_fixture_field_through_its_alias` pins it.
