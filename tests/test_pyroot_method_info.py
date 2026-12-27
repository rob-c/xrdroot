"""ROOT 6.40's method and namespace reflection over declared C++ classes.

The cases mirror TClingMethodInfoTests: namespace function lists, overload groups with
using and deleted declarations, function-template instantiation, declaration ids and the
call-function interface.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest

import xrdroot.pyroot as ROOT
from pyrootsupport import expect, fresh
from xrdroot.pycint.interactive import lines
from xrdroot.pycxx.runtime import array
from xrdroot.pycxx.runtime.cells import Cell
from xrdroot.pycxx.runtime.namespace import DECLARED
from xrdroot.pycxx.variables import SESSION, VARIABLES
from xrdroot.pyroot.core import reflection

NAMESPACES = r"""
namespace NSX {
namespace Empty {}
namespace Single { int F(); }
namespace UsingSingle { using Single::F; }
namespace InlineWrap {
  inline namespace Inl {
    void A();
    inline namespace Deep { void B(); }
    namespace Named { void C(); }
    namespace { int Anon(int); }
  }
  namespace { int Anon(); }
}
namespace Split {}
namespace Split { int One(); }
namespace Split { int Two(int); }
namespace Split { int Two(); }
namespace Split { int Three(); }
namespace Defaults {
  int WithDefault(int x = 1);
  template <class T = int, class... Ts> T Generic(T v = 0);
  int Variadic(const char *s, ...);
}
}
"""

CLASSES = r"""
namespace MI {
struct Base {
 protected:
   int protectedVar;
   void protectedFunc();
   void protectedFunc(float);
 public:
   int func();
   int publicVar;
   void publicFunc();
   void publicFunc(int);
   Base(int);
};
struct Derived : public Base {
 private:
   using Base::publicFunc;
 protected:
   using Base::func;
 public:
   Derived() = delete;
   Derived(float);
   using Base::Base;
   using Base::protectedVar;
   using Base::publicVar;
   using Base::protectedFunc;
};
struct Rederived : public Derived { using Derived::protectedFunc; };
struct Anon {
   union { int a; float b; };
   struct { int var; };
   enum { kOne = 1 };
 protected:
   int Deleted() = delete;
};
struct NeedsArg { NeedsArg(int); };
struct Child : NeedsArg {};
struct PlainBase {};
struct Defaulted { Defaulted(int = 0); };
struct DerivedDefault : Defaulted {};
struct NoMove { NoMove(const NoMove&) {} };
struct DerivedNoMove : NoMove {};
struct NoMove2 { NoMove2& operator=(const NoMove2&); };
struct DerivedNoMove2 : NoMove2 {};
struct MoveBase { MoveBase(MoveBase&&); };
struct CopyBase { CopyBase(const CopyBase&); CopyBase(int); };
struct CopyChild : public CopyBase { using CopyBase::CopyBase; };
struct DelBase { DelBase(const DelBase&) = delete; DelBase(int); };
struct DelChild : public DelBase { using DelBase::DelBase; };
}
"""

TEMPLATES = r"""
struct TemplateFun {
  template <class T> TemplateFun(int, T);
  template <class T> int NonCtor(float, T);
};
namespace MIX {
class TypeArg;
template <class T> class TemplateArg;
template <class OUTER> struct MyMethods {
  template <class X> int Na();
  template <class X> int Nb(X);
  template <class X> int Nc();
  template <class X = OUTER, class... ARGS, class Y> int Nd();
  template <class X = int> int Ya();
  template <class...> int Yb();
  template <int X = 12> int Yc();
  template <typename X = TypeArg> int Yd1();
  template <template <class T> class X = TemplateArg> int Yd2();
  template <class X = OUTER> int Ye();
  template <class X = OUTER> int Yf();
  template <class X = OUTER, class... ARGS> int Yg();
  template <class X = OUTER, class... ARGS, class Y = int> int Yh();
};
}
"""

CALL = r"""
class MICall {
 public:
  MICall(int v) { value = v; }
  int Add(int n) { return value + n; }
  int value;
};
"""


@pytest.fixture(autouse=True)
def _fresh(tmp_path) -> Iterator[None]:
    declared = dict(DECLARED)
    unit = lines.session_unit()
    types = dict(unit.types)
    namespace = dict(unit.namespace)
    session = dict(SESSION)
    variables = dict(VARIABLES)
    templates = dict(reflection.CLASS_TEMPLATES)
    decl_ids = dict(reflection._DECL_METHODS)
    decl_counter = reflection._DECL_ID
    yield from fresh(tmp_path)
    DECLARED.clear()
    DECLARED.update(declared)
    unit.types.clear()
    unit.types.update(types)
    unit.namespace.clear()
    unit.namespace.update(namespace)
    SESSION.clear()
    SESSION.update(session)
    VARIABLES.clear()
    VARIABLES.update(variables)
    reflection.CLASS_TEMPLATES.clear()
    reflection.CLASS_TEMPLATES.update(templates)
    reflection._DECL_METHODS.clear()
    reflection._DECL_METHODS.update(decl_ids)
    reflection._DECL_ID = decl_counter


def test_a_namespace_tclass_lists_its_functions_hoisted_and_used() -> None:
    assert ROOT.gInterpreter.Declare(NAMESPACES)
    empty = ROOT.TClass.GetClass("NSX::Empty").GetListOfMethods()
    single = ROOT.TClass.GetClass("NSX::Single").GetListOfMethods()
    used = ROOT.TClass.GetClass("NSX::UsingSingle").GetListOfMethods()
    wrap = ROOT.TClass.GetClass("NSX::InlineWrap").GetListOfMethods()
    split = ROOT.TClass.GetClass("NSX::Split").GetListOfMethods()
    defaults = ROOT.TClass.GetClass("NSX::Defaults").GetListOfMethods()
    expect(
        (empty.GetSize(), 0),
        (empty.FindObject("Missing"), None),
        (single.GetSize(), 1),
        (single.FindObject("F").GetPrototype(), "int NSX::Single::F()"),
        (used.GetSize(), 1),
        (used.FindObject("F").GetPrototype(), "int NSX::UsingSingle::F()"),
        (wrap.GetSize(), 4),
        (wrap.GetListForObject("Anon").GetSize(), 2),
        (wrap.GetListForObject("Missing"), None),
        (split.GetSize(), 4),
        (defaults.FindObject("WithDefault").GetSignature(), "(int x = 1)"),
        (defaults.FindObject("WithDefault").GetNargsOpt(), 1),
        (defaults.FindObject("Generic").GetSignature(), "(T v = 0)"),
        (defaults.FindObject("Variadic").GetSignature(), "(const char* s,...)"),
    )
    named = ROOT.TClass.GetClass("NSX::InlineWrap::Inl::Named").GetListOfMethods()
    expect((named.GetSize(), 1), (named.FindObject("C").GetPrototype(),
                                 "void NSX::InlineWrap::Inl::Named::C()"))


def test_a_tclass_without_a_namespace_object_has_no_namespace_functions() -> None:
    assert reflection._namespace_methods("Missing::Name") is None


def test_a_declared_classs_method_groups_materialise_using_and_deleted_rows() -> None:
    assert ROOT.gInterpreter.Declare(CLASSES)
    base = ROOT.TClass.GetClass("MI::Base").GetListOfMethods()
    derived = ROOT.TClass.GetClass("MI::Derived").GetListOfMethods()
    rederived = ROOT.TClass.GetClass("MI::Rederived").GetListOfMethods()
    anon = ROOT.TClass.GetClass("MI::Anon").GetListOfMethods()
    child = ROOT.TClass.GetClass("MI::Child").GetListOfMethods()
    expect(
        (base.GetSize(), 11),
        (base.GetListForObject("protectedFunc").GetSize(), 2),
        (derived.GetSize(), 12),
        (derived.GetListForObject("publicFunc").GetSize(), 2),
        (derived.GetListForObject("Derived").GetSize(), 7),
        (derived.GetListForObject("Missing"), None),
        (rederived.GetSize(), 7),
        (rederived.GetListForObject("protectedFunc").GetSize(), 2),
        (anon.GetSize(), 6),
        (anon.GetListForObject("Deleted").GetSize(), 1),
        (child.GetListForObject("Child").GetSize(), 3),
    )
    group = derived.GetListForObject("Derived")
    expect(
        ([m.GetSignature() for m in group],
         ["(float)", "(const MI::Derived&)", "(MI::Derived&&)", "(int)",
          "()", "(const MI::Base&)", "(MI::Base&&)"]),
        (group.At(3).Property(),
         reflection.kIsUsing | reflection.kIsCompiled | reflection.kIsPublic
         | reflection.kIsFundamental),
    )


def test_an_instantiated_template_lists_only_methods_with_defaults() -> None:
    assert ROOT.gInterpreter.Declare(TEMPLATES)
    methods = ROOT.TClass.GetClass("MIX::MyMethods<int>").GetListOfMethods()
    names = sorted(m.GetName() for m in methods)
    expect(
        (names, sorted(["Ya<int>", "Yc<12>", "Yd1<MIX::TypeArg>",
                        "Yd2<MIX::TemplateArg>", "Ye<int>", "Yf<int>"])),
        (methods.FindObject("Na"), None),
        (methods.FindObject("Nd"), None),
        (methods.FindObject("Ya").GetName(), "Ya<int>"),
        (methods.FindObject("Yb").GetName(), "Yb"),
        (methods.FindObject("Yg").GetName(), "Yg<int>"),
        (methods.FindObject("Yh").GetName(), "Yh<int, int>"),
        (methods.GetListForObject("Ya").GetSize(), 1),
        (methods.GetListForObject("Na"), None),
        (reflection._template_parts("int"), None),
        (reflection._template_parts("Missing<int>"), None),
        (reflection._template_parts("TemplateFun<int>"), None),
        (reflection._template_parts("MIX::MyMethods<int>")[1], {"OUTER": "int"}),
    )


def test_template_defaults_and_parameter_matching_helpers() -> None:
    expect(
        (reflection._template_default("OUTER", {"OUTER": "int"}, ""), "int"),
        (reflection._template_default("int", {}, "MIX"), "int"),
        (reflection._template_default("TypeArg", {}, ""), "TypeArg"),
        (reflection._template_default("TypeArg", {}, "MIX"), "MIX::TypeArg"),
        (reflection._template_default("12", {}, "MIX"), "12"),
        (reflection._method_template_args(None, {}, ""), ([], False)),
        (reflection._method_template_args(("public", None, (), (), (), False, False),
                                          {}, ""), ([], False)),
        (reflection._method_template_args(
            ("public", None, (), (), (("X", None, False),), False, False), {}, "MIX"),
         (None, False)),
        (reflection._method_template_args(
            ("public", None, (), (), (("X", "int", False), ("P", None, True)),
             False, False), {}, "MIX"), (["int"], True)),
    )


def test_qualified_params_and_template_prototype_matching_helpers() -> None:
    assert ROOT.gInterpreter.Declare(CLASSES)
    expect(
        (reflection._qualified_param("const Base&", "MI::Derived"), "const MI::Base&"),
        (reflection._qualified_param("const MI::Base&", "MI::Derived"), "const MI::Base&"),
        (reflection._qualified_param("int", "MI::Derived"), "int"),
        (reflection._qualified_param("Unknown&", "MI::Derived"), "Unknown&"),
        (reflection._qualified_param("int", "Top"), "int"),
        (reflection._qualified_param("", "MI::Derived"), ""),
    )
    meta = ("public", None, (), (), (("T", None, False),), False, False)
    row = ("F", "int", ("T", "const char*"), False, False, False, False, True, "function")
    expect(
        (reflection._template_given(row, meta, ("int", "constchar*"), 0), True),
        (reflection._template_given(row, meta, ("int",), 0), False),
        (reflection._template_given(row, meta, ("int", "float"), 0), False),
    )


def test_a_classs_function_template_is_found_by_prototype() -> None:
    assert ROOT.gInterpreter.Declare(TEMPLATES)
    cls = ROOT.TClass.GetClass("TemplateFun")
    ctor = cls.GetMethodWithPrototype("TemplateFun", "int, int")
    non_ctor = cls.GetMethodWithPrototype("NonCtor", "float, int")
    expect(
        (ctor.GetPrototype(), "TemplateFun TemplateFun::TemplateFun(int, T)"),
        (ctor.ExtraProperty() & reflection.kIsTemplateSpec, reflection.kIsTemplateSpec),
        (non_ctor.GetPrototype(), "int TemplateFun::NonCtor(float, T)"),
        (cls.GetMethodWithPrototype("TemplateFun", "int"), None),
        (cls.GetMethodWithPrototype("TemplateFun", "int, int", True), None),
        (cls.GetMethodWithPrototype("Missing", "int, int"), None),
    )


def test_tobject_syserror_has_its_prototype_and_a_declaration_id() -> None:
    methods = ROOT.TClass.GetClass("TObject").GetListOfMethods()
    meth = methods.FindObject("SysError")
    expect(
        (meth.GetPrototype(),
         "void TObject::SysError(const char* method, const char* msgfmt,...) const"),
        (meth.GetDeclId() > 0, True),
        (ROOT.gInterpreter.MethodInfo_Factory(meth.GetDeclId()) is meth, True),
        (ROOT.gInterpreter.MethodInfo_Factory(-1), None),
        (reflection.TMethod("bare").GetDeclId() != meth.GetDeclId(), True),
    )
    ROOT.gInterpreter.MethodInfo_Delete(meth)


def test_a_declared_session_variable_is_a_live_global_in_get_list_of_globals() -> None:
    name = "mi_live_session_global"
    assert ROOT.gInterpreter.Declare(f"int {name} = 0;")
    listed = ROOT.gROOT.GetListOfGlobals()
    found = listed.FindObject(name)
    expect(
        (found is not None, True),
        (found.GetAddress() is SESSION[name], True),
        (found.GetTypeName(), "int"),
        (ROOT.gROOT.GetListOfGlobals().FindObject(name) is found, True),
    )
    SESSION.pop(name, None)
    assert ROOT.gROOT.GetListOfGlobals().FindObject(name) is None


def test_the_callfunc_interface_invokes_a_constructor_and_a_method() -> None:
    assert ROOT.gInterpreter.Declare(CALL)
    cls = ROOT.TClass.GetClass("MICall")
    methods = cls.GetListOfMethods()
    ctor = methods.FindObject("MICall")
    cf = ROOT.gInterpreter.CallFunc_Factory()
    ROOT.gInterpreter.CallFunc_SetFunc(cf, ctor)
    face = ROOT.gInterpreter.CallFunc_IFacePtr(cf)
    buf = array("void*", 8)
    buf[0] = Cell(10)
    out = Cell(None)
    expect((ROOT.gInterpreter.CallFunc_IsValid(cf), True),
           (face.fGeneric is not None, True),
           (face._constructs(None), False),
           (face.fGeneric(0, 1, buf, out), None))
    made = out.value
    expect((type(made) is cls._class(), True), (made.value, 10))
    add = methods.FindObject("Add")
    cf2 = ROOT.gInterpreter.CallFunc_Factory()
    ROOT.gInterpreter.CallFunc_SetFunc(cf2, add)
    face2 = ROOT.gInterpreter.CallFunc_IFacePtr(cf2)
    result = Cell(None)
    expect((face2.fGeneric(made, 1, [5], result), 15), (result.value, 15))
    empty = ROOT.gInterpreter.CallFunc_IFacePtr(ROOT.gInterpreter.CallFunc_Factory())
    expect((empty.fGeneric(0, 0, [], None), None),)


def test_a_callfunc_whose_method_has_no_owner_returns_nothing() -> None:
    from types import SimpleNamespace

    cf = ROOT.gInterpreter.CallFunc_Factory()
    cf._method = SimpleNamespace(_owner=None, _signature=None, GetName=lambda: "X")
    face = ROOT.gInterpreter.CallFunc_IFacePtr(cf)
    assert face.fGeneric(None, 0, [], None) is None


def test_return_type_bits_strip_const_pointer_reference_and_arrays() -> None:
    bits = reflection
    expect(
        (reflection._method_return_bits(""), 0),
        (reflection._method_return_bits("const "), 0),
        (reflection._method_return_bits("const *"), bits.kIsConstant | bits.kIsPointer),
        (reflection._method_return_bits("const int"),
         bits.kIsConstant | bits.kIsFundamental),
        (reflection._method_return_bits("int*const"),
         bits.kIsPointer | bits.kIsConstPointer | bits.kIsConstant | bits.kIsFundamental),
        (reflection._method_return_bits("int*"), bits.kIsPointer | bits.kIsFundamental),
        (reflection._method_return_bits("int&"), bits.kIsReference | bits.kIsFundamental),
        (reflection._method_return_bits("int[3]"), bits.kIsArray | bits.kIsFundamental),
        (reflection._method_return_bits("int]"), 0),
        (reflection._method_return_bits("Foo"), 0),
        (reflection._method_return_bits("Foo*"), bits.kIsPointer),
    )


def test_method_property_bits_cover_access_using_and_all_flags() -> None:
    bits = reflection
    plain = ("f", "int", (), False, False, False, False, False, "function")
    meta = ("private", None, (), (), (), False, False)
    expect(
        (reflection._meta_property(plain, meta, False, ""),
         bits.kIsCompiled | bits.kIsPrivate | bits.kIsNotReacheable | bits.kIsFundamental),
        (reflection._meta_property(plain, ("protected", None, (), (), (), False, False), False, ""),
         bits.kIsCompiled | bits.kIsProtected | bits.kIsNotReacheable | bits.kIsFundamental),
        (reflection._meta_property(plain, ("public", None, (), (), (), False, True),
                                   True, "protected"),
         bits.kIsCompiled | bits.kIsPublic | bits.kIsUsing | bits.kIsNotReacheable
         | bits.kIsConstexpr | bits.kIsFundamental),
    )
    every = ("f", "void", (), True, True, False, True, False, "function")
    expect(
        (reflection._meta_property(every, ("public", "0", (), (), (), False, False), False, ""),
         bits.kIsCompiled | bits.kIsPublic | bits.kIsStatic | bits.kIsConstMethod
         | bits.kIsVirtual | bits.kIsPureVirtual | bits.kIsFundamental),
        (reflection._meta_property(("X", "int", (), False, False, True, False, False, "destructor"),
                                   ("public", None, (), (), (), False, False), False, ""),
         bits.kIsCompiled | bits.kIsPublic | bits.kIsFundamental),
    )


def test_copy_like_and_special_member_predicates_cover_their_shapes() -> None:
    assert ROOT.gInterpreter.Declare(CLASSES)
    box = "Box"
    copy = ("Box", "Box", ("const Box&",), False, False, False, False, False, "constructor")
    two = ("Box", "Box", ("const Box&", "int"), False, False, False, False, False, "constructor")
    expect(
        (reflection._is_copy_like(box, copy, None), True),
        (reflection._is_copy_like(box, two,
                                  ("public", None, (), (None, "1"), (), False, False)), True),
        (reflection._is_copy_like(box, two,
                                  ("public", None, (), (None, None), (), False, False)), False),
        (reflection._is_copy_like(box, two, None), False),
        (reflection._is_copy_like(box, ("Box", "Box", ("int",), False, False, False, False,
                                       False, "constructor"), None), False),
        (reflection._is_copy_like(box, ("Box", "Box", (), False, False, False, False, False,
                                       "constructor"), None), False),
        (reflection._is_copy_like(box, ("Box", "int", (), False, False, False, False, False,
                                       "function"), None), False),
        (reflection._is_copy_like(box, (copy[0], copy[1], copy[2], copy[3], copy[4], copy[5],
                                        copy[6], True, copy[8]), None), False),
        (reflection._row_defaults(copy, None), (None,)),
        (reflection._ctor_takes_no_arguments(
            ("Box", "Box", (), False, False, False, False, True, "constructor"), None), False),
        (reflection._class_has_default(reflection._declared("MI::PlainBase")), True),
        (reflection._class_has_default(reflection._declared("MI::Defaulted")), True),
        (reflection._class_has_default(reflection._declared("MI::NeedsArg")), False),
        (reflection._class_has_default(reflection._declared("MI::DerivedNoMove")), False),
        (reflection._class_has_default(reflection._declared("MI::DerivedDefault")), True),
        (reflection._class_allows_moves(reflection._declared("MI::NoMove")), True),
        (reflection._class_allows_moves(reflection._declared("MI::MoveBase")), True),
        (reflection._class_allows_moves(reflection._declared("MI::NoMove2")), False),
        (reflection._base_specials(reflection._declared("MI::DerivedDefault")), (True, True)),
        (reflection._base_specials(reflection._declared("MI::DerivedNoMove")), (False, True)),
        (reflection._base_specials(reflection._declared("MI::DerivedNoMove2")), (True, False)),
        (reflection._find_declared("Missing::Name"), None),
    )


def test_using_row_helpers_cover_unmatched_and_cyclic_entries() -> None:
    assert ROOT.gInterpreter.Declare(CLASSES)
    class MissingBases:
        _cxx_bases_ = ()
        _cxx_uses_ = ((("No", "f"), "public"),)

    class MissingCtors:
        _cxx_bases_ = ()
        _cxx_uses_ = ((("No", "No"), "public"),)

    class UnresolvedBase:
        _cxx_bases_ = (("int", "public"),)
        _cxx_uses_ = ((("int", "int"), "public"),)

    class Empty:
        _cxx_methods_ = ()
        _cxx_uses_ = ()

    class Cyclic:
        _cxx_methods_ = ()
        _cxx_uses_ = ((("No", "f"), "public"),)
        _cxx_bases_ = (("Other", "public"),)

    expect(
        (reflection._meta_access(None, "public"), None),
        (reflection._meta_access(("public", None, (), (), (), False, False), "private")[0],
         "private"),
        (reflection._using_target_rows(None, "f", set()), []),
        (reflection._using_method_rows(MissingBases), []),
        (reflection._using_constructor_rows(MissingCtors), []),
        (reflection._using_constructor_rows(UnresolvedBase), []),
        (reflection._group_using_constructors(None, MissingCtors, MissingCtors.__name__), []),
        (reflection._group_using_constructors(None, UnresolvedBase,
                                              UnresolvedBase.__name__), []),
        (reflection._match_base(Empty, ("Missing",)), None),
    )
    seen: set[tuple[int, str]] = set()
    assert reflection._using_target_rows(Empty, "f", seen) == []
    assert reflection._using_target_rows(Empty, "f", seen) == []
    assert reflection._using_target_rows(Cyclic, "f", set()) == []
    copy_child = reflection._declared("MI::CopyChild")
    del_child = reflection._declared("MI::DelChild")
    expect((len(reflection._using_constructor_rows(copy_child)), 1),
           (len(reflection._using_constructor_rows(del_child)), 1))


def test_a_using_constructor_row_without_metadata_is_skipped(monkeypatch) -> None:
    from types import SimpleNamespace

    signature = ("Base", "Base", ("const Base&",), False, False, False, False, False, "constructor")
    method = SimpleNamespace(_signature=signature, _meta=None, GetName=lambda: "Base")
    fake = SimpleNamespace(_methods=lambda: [method])

    class FakeChild:
        _cxx_bases_ = (("Base", "public"),)
        _cxx_uses_ = ((("Base", "Base"), "public"),)

    monkeypatch.setattr(reflection.TClass, "GetClass", staticmethod(lambda name: fake))
    assert reflection._group_using_constructors(None, FakeChild, "FakeChild") == []


def test_template_and_ownerless_lookup_paths_return_nothing() -> None:
    class Mixed:
        _cxx_methods_ = (
            ("plain", "int", (), False, False, False, False, False, "function"),
            ("tm", "int", (), False, False, False, False, True, "function"),
        )
        _cxx_method_meta_ = (
            ("public", None, (), (), (), False, False),
            ("public", None, (), (), (("X", "int", False),), False, False),
        )

    made = reflection._instantiated_methods(None, Mixed, {}, "")
    expect(
        ([m.GetName() for m in made], ["tm<int>"]),
        (ROOT.TClass("Bogus").GetListOfMethods().GetListForObject("x"), None),
        (reflection.TListOfFunctions().FindObject("x"), None),
    )
    assert ROOT.gInterpreter.Declare(TEMPLATES)
    assert ROOT.TClass.GetClass("TemplateFun").GetListOfMethods().FindObject("Missing") is None


def test_a_callfunc_static_method_is_invoked_through_the_class() -> None:
    source = r"""
    class MICallStatic {
     public:
      static int Twice(int n) { return n * 2; }
    };
    """
    assert ROOT.gInterpreter.Declare(source)
    methods = ROOT.TClass.GetClass("MICallStatic").GetListOfMethods()
    cf = ROOT.gInterpreter.CallFunc_Factory()
    ROOT.gInterpreter.CallFunc_SetFunc(cf, methods.FindObject("Twice"))
    face = ROOT.gInterpreter.CallFunc_IFacePtr(cf)
    buf = array("void*", 8)
    buf[0] = Cell(5)
    result = Cell(None)
    expect((face.fGeneric(None, 1, buf, result), 10), (result.value, 10))
