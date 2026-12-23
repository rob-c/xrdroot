"""Unit tests covering Wave 15 CPyCppyy runtime hooks, namespace globals, and meta reflection."""

from __future__ import annotations

from pathlib import Path

from tools.rootsuite import dictgen

import xrdroot.cppyy as cppyy
import xrdroot.pyroot as ROOT
from xrdroot.cli import build as cli_build
from xrdroot.cppyy.interop import (
    CallContext,
    CallVoidP,
    Converter,
    CPyCppyy,
    Executor,
    Parameter,
    _VoidPtr,
    apply_api_hooks,
    from_memory_hook,
)
from xrdroot.pycint.dialect import _qualify_default, _scoped_name, _templates
from xrdroot.pycint.library.build import build_dictionary
from xrdroot.pycint.library.loading import CxxNamespace, _bind_member, _GlobalVar
from xrdroot.pycxx.ctype import CType
from xrdroot.pyroot.core.interpmeta import member_attributes, note_class_attributes
from xrdroot.pyroot.core.reflection import (
    CLASS_TEMPLATE_DEFAULTS,
    CLASS_TEMPLATES,
    TClass,
    _expand_template_defaults,
    forget_dictionaries,
)


def _assert_scope_and_instance_checks(ns: object, item: object) -> None:
    """Verify scope, instance and overload checks against CPyCppyy semantics."""
    assert CPyCppyy.Scope_Check(ns.Item)  # type: ignore[attr-defined]
    assert not CPyCppyy.Scope_CheckExact(ns.Item)  # type: ignore[attr-defined]
    assert CPyCppyy.Scope_CheckExact(ns)
    assert CPyCppyy.Instance_Check(item)
    assert not CPyCppyy.Instance_CheckExact(item)
    assert CPyCppyy.Overload_Check(item.ping)  # type: ignore[attr-defined]
    assert CPyCppyy.Overload_CheckExact(item.ping)  # type: ignore[attr-defined]


def _assert_sequence_checks(ns: object, item: object) -> None:
    """Verify sequence checks across pointers, arrays, containers and mappings."""
    assert not CPyCppyy.Sequence_Check(ns.null_item)  # type: ignore[attr-defined]
    assert CPyCppyy.Sequence_Check(ns.items)  # type: ignore[attr-defined]
    assert not CPyCppyy.Sequence_Check(item)
    assert CPyCppyy.Sequence_Check(ns.SeqLike())  # type: ignore[attr-defined]
    assert CPyCppyy.Sequence_Check((1, 2))
    assert not CPyCppyy.Sequence_Check({"a": 1})
    assert CPyCppyy.Sequence_Check(cppyy.gbl.std.vector[ns.Item]())  # type: ignore[attr-defined]
    assert not CPyCppyy.Sequence_Check(cppyy.gbl.std.list[ns.Item]())  # type: ignore[attr-defined]


def test_cpycppyy_type_and_sequence_checks_match_root_semantics() -> None:
    cppyy.cppdef(
        """
        namespace Wave15Api {
            class Item { public: void ping() {} };
            Item* null_item = nullptr;
            Item items[3];
            class SeqLike { public: int operator[](int i) { return i + 1; } };
        }
        """
    )
    ns = cppyy.gbl.Wave15Api
    item = ns.Item()
    _assert_scope_and_instance_checks(ns, item)
    _assert_sequence_checks(ns, item)


def _assert_void_ptr_roundtrip(obj: object) -> None:
    """Verify void-pointer conversions round-trip live objects and handle null pointers."""
    vp = CPyCppyy.Instance_AsVoidPtr(obj)
    assert isinstance(vp, _VoidPtr) and vp.get() == 5
    assert CPyCppyy.Instance_FromVoidPtr(vp, "Wave15Ptr", True) is obj
    assert CPyCppyy.Instance_FromVoidPtr(obj, "Wave15Ptr") is obj
    assert CPyCppyy.Instance_FromVoidPtr(int(vp), "Wave15Ptr") is obj
    assert int(_VoidPtr(None)) == 0
    assert CPyCppyy.Instance_FromVoidPtr(_VoidPtr(None), "Wave15Ptr", True) is None


def _assert_base_converter_and_executor(obj: object) -> None:
    """Verify default Converter and Executor base behaviour and CallVoidP dispatch."""
    conv = Converter()
    assert not conv.SetArg(obj, Parameter())
    assert conv.FromMemory(obj) is obj
    assert not conv.ToMemory(obj, obj)

    exe = Executor()
    got = exe.Execute(lambda a: a + 1, None, CallContext((41,)))
    assert isinstance(got, _VoidPtr) and got._target == 42
    got_bound = CallVoidP(lambda s, a: s + a, 10, CallContext((5,)))
    assert got_bound._target == 15
    assert CallVoidP(lambda: 99, None, None)._target == 99


def test_cpycppyy_void_ptr_and_base_converter_executor_defaults() -> None:
    cppyy.cppdef("class Wave15Ptr { public: int x = 5; int get() { return x; } };")
    obj = cppyy.gbl.Wave15Ptr()
    _assert_void_ptr_roundtrip(obj)
    _assert_base_converter_and_executor(obj)


class _Wave15HookConverter(Converter):
    """Test converter recording FromMemory and SetArg invocations on Wave15Hook."""

    def SetArg(self, pyobject: object, para: Parameter, ctxt: object = None) -> bool:
        del ctxt
        vp = CPyCppyy.Instance_AsVoidPtr(pyobject)
        vp.markArg()
        para.fValue.fVoidp = vp
        para.fTypeCode = ord("V")
        return True

    def FromMemory(self, address: object) -> object:
        address.markFrom()  # type: ignore[attr-defined]
        return CPyCppyy.Instance_FromVoidPtr(address, "Wave15Hook")


class _Wave15HookExecutor(Executor):
    """Test executor recording Execute invocations on Wave15Hook* returns."""

    def Execute(self, meth: object, obj: object, ctxt: CallContext) -> object:
        res = CPyCppyy.CallVoidP(meth, obj, ctxt)
        res.markExec()
        return CPyCppyy.Instance_FromVoidPtr(res, "Wave15Hook", True)


def _assert_wave15_hooks_active() -> None:
    """Verify registered Wave15Hook converters and executors intercept calls and bypasses."""
    a = cppyy.gbl.gWave15A
    assert a.flags() == 1
    cppyy.gbl.wave15_take(a)
    assert a.flags() == 3
    made = cppyy.gbl.wave15_make()
    assert made.flags() == 4
    assert from_memory_hook(42) == 42
    assert from_memory_hook(int) is int
    assert apply_api_hooks(cppyy.gbl.wave15_noop) is cppyy.gbl.wave15_noop
    assert apply_api_hooks(int) is int


def _assert_wave15_plain_and_named_hooks() -> None:
    """Verify fallback converter behaviour, extra arguments and direct __cpp_name__ lookup."""
    assert CPyCppyy.RegisterConverter("PlainArg", lambda _d: Converter())
    fn = lambda x, y=0, z=0: (x, y, z)  # noqa: E731
    fn.__cpp_signature__ = type("Sig", (), {"prototype": "PlainArg, int"})()  # type: ignore[attr-defined]
    assert apply_api_hooks(fn)("hi", 2, 3) == ("hi", 2, 3)
    Named = type("Named", (), {"__cpp_name__": "Wave15Hook", "markFrom": lambda self: None})
    assert from_memory_hook(Named()) is not None


def _unregister_wave15_hooks() -> None:
    """Unregister all Wave15 test hooks and confirm duplicate unregistration returns False."""
    assert CPyCppyy.UnregisterConverter("Wave15Hook")
    assert CPyCppyy.UnregisterConverter("Wave15Hook&")
    assert CPyCppyy.UnregisterConverter("PlainArg")
    assert not CPyCppyy.UnregisterConverter("Wave15Hook")
    assert CPyCppyy.UnregisterExecutor("Wave15Hook*")
    assert not CPyCppyy.UnregisterExecutor("Wave15Hook*")


def test_cpycppyy_custom_converter_and_executor_dispatch_and_unregister() -> None:
    cppyy.cppdef(
        """
        class Wave15Hook {
            int fFlags = 0;
        public:
            void markFrom() { fFlags |= 1; }
            void markArg() { fFlags |= 2; }
            void markExec() { fFlags |= 4; }
            int flags() { return fFlags; }
        };
        Wave15Hook gWave15A, gWave15B;
        void wave15_take(Wave15Hook&) {}
        void wave15_noop() {}
        Wave15Hook* wave15_make() { return new Wave15Hook(); }
        """
    )
    assert CPyCppyy.RegisterConverter("Wave15Hook", lambda _d: _Wave15HookConverter())
    assert CPyCppyy.RegisterConverter("Wave15Hook&", lambda _d: _Wave15HookConverter())
    assert CPyCppyy.RegisterExecutor("Wave15Hook*", lambda _d: _Wave15HookExecutor())
    try:
        _assert_wave15_hooks_active()
        _assert_wave15_plain_and_named_hooks()
    finally:
        _unregister_wave15_hooks()

    b = cppyy.gbl.gWave15B
    assert b.flags() == 0
    assert from_memory_hook(b) is b
    assert apply_api_hooks(cppyy.gbl.wave15_make) is cppyy.gbl.wave15_make


def test_namespace_global_var_descriptor_exposes_class_proxy_and_live_writes() -> None:
    cppyy.cppdef(
        """
        namespace Wave15Globals {
            int counter = 11;
            int read_counter() { return counter; }
        }
        """
    )
    ns = cppyy.gbl.Wave15Globals
    assert ns.counter == 11
    proxy = ns.__class__.__dict__["counter"]
    assert isinstance(proxy, _GlobalVar)
    ns.counter = 29
    assert proxy.__get__(proxy, None) == 29
    assert ns.read_counter() == 29

    # Exercise fallback lookup & missing key path in _bind_member directly, plus ROOT namespace.
    dummy = type("DummyNS", (CxxNamespace,), {})("DummyNS", "DummyNS")
    fallback = {"k": 7}
    _bind_member(dummy, "k", "k", {}, fallback)
    assert dummy.k == 7
    _bind_member(dummy, "missing", "missing", {}, fallback)
    assert not hasattr(dummy, "missing")
    cppyy.cppdef("namespace TMath { int w15_tmath_probe() { return 5; } }")
    assert ROOT.TMath.w15_tmath_probe() == 5


def test_xml_linkdef_dict_source_and_qualified_member_attributes(tmp_path: Path) -> None:
    hdr = tmp_path / "Wave15Classy.h"
    hdr.write_text("namespace w15 { class Box { int x_; int y_; }; }\n", encoding="utf-8")
    sel = tmp_path / "Wave15Sel.xml"
    sel.write_text(
        '<rootdict><class name="w15::Box" ClassVersion="42">'
        '<field name="x_" transient="true"/></class></rootdict>\n',
        encoding="utf-8",
    )
    dict_cxx = tmp_path / "libWave15BoxDict.cxx"
    build_dictionary(
        "Wave15Box",
        [hdr],
        linkdef=sel,
        out=tmp_path,
        dict_source=dict_cxx,
    )
    assert 'class __attribute__((annotate("$clingAutoload$Wave15Classy.h")))  w15::Box;' in (
        dict_cxx.read_text(encoding="utf-8")
    )
    assert ROOT.gSystem.Load(str(tmp_path / "libWave15Box")) >= 0
    cl = TClass.GetClass("w15::Box")
    assert cl is not None and cl.GetClassVersion() == 42
    assert not cl.GetDataMember("x_").IsPersistent()
    assert cl.GetDataMember("y_").IsPersistent()

    # Qualified member attribute registration via note_class_attributes.
    note_class_attributes({"__member__:a::b::C:m": {"transient": "true"}})
    amap = member_attributes("a::b::C", "m")
    assert amap is not None and amap.GetPropertyAsString("transient") == "true"

    # CLI & dictgen --dict-source wiring.
    words = dictgen.dictionary_words(
        "rootcling",
        ["-f", "libD.cxx", "-rmf", "libD.rootmap", "-rml", "libD.so", "A.h", "ALinkDef.h"],
    )
    assert "--dict-source" in words and "libD.cxx" in words
    parser = cli_build.argparse.ArgumentParser()
    subs = parser.add_subparsers(dest="command")
    cli_build.add_parser(subs)
    parsed = parser.parse_args(
        ["build", "dictionary", "--name", "D", "--dict-source", str(dict_cxx), str(hdr)]
    )
    assert parsed.dict_source == dict_cxx


def _assert_template_default_edges() -> None:
    """Verify edge branches of template-default qualification and expansion helpers."""
    assert _scoped_name("Foo", ("ns",), {"Foo"}) == "ns::Foo"
    assert _scoped_name("Other", ("ns",), {"Foo"}) == "Other"
    assert _qualify_default(None, (), set()) is None
    assert _qualify_default(CType(""), (), set()) is None
    assert _qualify_default(CType("A", written="A<>"), (), set()) == "A<>"
    assert _templates([]) == []
    CLASS_TEMPLATES["w15_edge::NoDef"] = (["T"], [])
    CLASS_TEMPLATE_DEFAULTS["w15_edge::NoDef"] = [None]
    assert _expand_template_defaults("w15_edge::NoDef<>") == "w15_edge::NoDef<>"
    assert _expand_template_defaults("w15_edge::NoDef<int>", depth=8) == "w15_edge::NoDef<int>"


def test_template_default_arguments_expand_recursively_in_tclass_getclass() -> None:
    forget_dictionaries()
    ROOT.gInterpreter.ProcessLine(
        """
        namespace w15_gnu {
            template<typename T> class pool {};
            template<template<typename> class P> struct policy {};
            template<typename Q = policy<pool> > class alloc {};
        }
        namespace w15_app {
            template<typename A = w15_gnu::alloc<> > struct Vec {};
        }
        """
    )
    cl = TClass.GetClass("w15_app::Vec<>")
    assert cl is not None
    assert "w15_gnu::pool" in cl.GetName()
    assert "w15_gnu::alloc<w15_gnu::policy<w15_gnu::pool>" in cl.GetName()
    _assert_template_default_edges()
    forget_dictionaries()
