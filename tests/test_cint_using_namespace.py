"""A macro's unqualified RooFit names: ``using namespace RooFit`` makes ``Save`` RooFit's."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from xrdroot.pycint.runtime.root import RootProxy


def test_a_name_root_lacks_is_looked_for_in_the_namespaces_a_macro_uses() -> None:
    """``Save`` is not ROOT's own, but ``RooFit``'s - found there, as the compiler finds it."""
    save = object()
    proxy = RootProxy()
    with proxy.bind(SimpleNamespace(RooFit=SimpleNamespace(Save=save), TH1F=int)):
        assert (proxy.Save, proxy.TH1F) == (save, int)


def test_a_name_no_used_namespace_has_either_is_refused_as_root_refuses_it() -> None:
    """The refusal is the namespace's own, not one made up here."""
    proxy = RootProxy()
    with proxy.bind(SimpleNamespace(RooFit=SimpleNamespace())), pytest.raises(AttributeError):
        proxy.Nowhere  # noqa: B018


def test_a_class_found_in_a_used_namespace_is_remembered_but_an_object_or_a_declaration_is_not(
    monkeypatch,
) -> None:
    """``XYZVector(x, y, z)`` in a loop looks the class up once; what may change is looked up
    each time: an object (``RooFit.Save`` here stands for one), or a class a macro declared."""
    from xrdroot.pycint.runtime import root

    math, roofit = SimpleNamespace(XYZVector=int), SimpleNamespace(Save=object())
    proxy = RootProxy()
    monkeypatch.setitem(root.DECLARED, "Declared", int)
    with proxy.bind(SimpleNamespace(Math=math, RooFit=roofit)):
        assert proxy.XYZVector is int and proxy.Declared is int
        first = proxy.Save
        math.XYZVector, roofit.Save = float, object()
        monkeypatch.setitem(root.DECLARED, "Declared", float)
        assert proxy.XYZVector is int  # remembered
        assert proxy.Save is not first and proxy.Declared is float  # looked up again


def test_gcling_answers_the_class_info_lookup_the_lingering_tests_make() -> None:
    """ROOT's translated tests reach ``gCling->ClassInfo_Factory`` and ``GetFunction`` on the
    pycint host; the bound namespace's own ``gCling``, when a test binds one, still wins."""
    from xrdroot.pycint.runtime.root import _Cling, _g_cling

    proxy = RootProxy()
    assert isinstance(proxy.gCling, _Cling)
    info = proxy.gCling.ClassInfo_Factory("TNamed")
    assert info.GetName() == "TNamed"
    assert proxy.gCling.GetFunction(info, "RDataFrameTake<float>") is None
    assert _g_cling() is not proxy.gCling
    with proxy.bind(SimpleNamespace(gCling="bound")):
        assert proxy.gCling == "bound"


def test_using_namespace_test_support_reaches_the_diagnostics_guard() -> None:
    from xrdroot.pycint.runtime.diags import TestSupport

    proxy = RootProxy()
    proxy.use("TestSupport")
    with proxy.bind(SimpleNamespace()):
        assert proxy.CheckDiagsRAII is TestSupport.CheckDiagsRAII
        with pytest.raises(AttributeError):
            proxy.NotInTestSupport  # noqa: B018


def test_a_provider_that_answers_nothing_lets_the_lookup_continue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    proxy = RootProxy()
    proxy.use("TestSupport")
    monkeypatch.setitem(proxy._provided, "TestSupport", lambda: SimpleNamespace(blank=None))
    assert proxy._looked_in(SimpleNamespace(), "blank") == (None, None)
