"""``ROOT``: where a translated macro finds ROOT's names - ``ROOT.TH1F``, ``ROOT.gRandom``.

Every name a macro uses that it did not declare itself is ROOT's, and the
translation spells it ``ROOT.<name>``. ``ROOT`` is the ROOT dialect's host, a
:class:`~xrdroot.pycxx.runtime.namespace.HostNamespace` that looks the name
up in :mod:`xrdroot.pyroot` the first time it is wanted - so a translation
can be imported, read and kept without pyroot loading - or in whatever
namespace :meth:`~xrdroot.pycxx.runtime.namespace.HostNamespace.bind` was
handed, which is how a test runs a macro against a small fake ROOT of its
own. ``ROOT.std`` is the standard library's containers, from
:mod:`xrdroot.pyroot.stl`, and ``ROOT.TestSupport`` is ROOT's unit tests'
check of the diagnostics a test prints.
"""

from __future__ import annotations

import importlib
import sys
from functools import partial
from typing import Any

from ...errors import UnsupportedFeatureError
from ...pycxx.runtime.namespace import DECLARED, HostNamespace, refused_by
from ...pycxx.variables import SESSION, VARIABLES
from ..typedefs import TYPEDEFS

__all__ = ["RootProxy", "ROOT", "DECLARED", "DEFAULT", "USED", "variable_address"]

#: ROOT's namespaces answer a name they have not got by naming the part of ROOT that is
#: missing (``ROOT::Experimental`` says so by name), which is an answer about that namespace
#: alone: a program that says ``using namespace ROOT::Experimental`` still finds
#: ``testing`` and ``TestSupport``, which the runtime provides, past it.
refused_by(UnsupportedFeatureError)

#: The module ROOT's names come from when nothing else was bound.
DEFAULT = "xrdroot.pyroot"
#: Namespaces whose names a macro uses unqualified - every RooFit tutorial says
#: ``using namespace RooFit``, TMVA's say ``using namespace TMVA``, dataframe ones
#: ``using namespace ROOT::RDF`` - looked in when
#: ROOT itself has no such name. A macro without the ``using`` would not have
#: compiled, so looking there is never wrong. ``RooStats::HistFactory``'s functions
#: are called unqualified by argument-dependent lookup - ``MakeModelAndMeasurementFast(meas)``
#: of a ``HistFactory::Measurement`` - which finds them there too. ``ROOT::Math``'s
#: vectors come last of all: ``using namespace ROOT::Math`` and then ``XYZTVector``.
USED = ("RooFit", "RooStats", "RooStats.HistFactory", "TMVA", "TMVA.DNN",
        "TMVA.Experimental", "RDF", "VecOps", "Math")  # VecOps late: RooFit's Range is not
# VecOps' Range; TMVA.DNN before TMVA.Experimental: a DNN test says ``using namespace TMVA::DNN``


def _pyroot() -> Any:
    """:mod:`xrdroot.pyroot`, imported the first time a name is wanted - and only then."""
    loaded = sys.modules.get(DEFAULT)  # every name a macro uses comes this way: no import
    return loaded if loaded is not None else importlib.import_module(DEFAULT)


def _std() -> Any:
    """``ROOT.std``: the standard library, as pyroot registers ROOT's types with it."""
    return importlib.import_module(f"{DEFAULT}.stl").std


def _test_support() -> Any:
    """``ROOT::TestSupport``, which ROOT's unit tests are written against."""
    from .diags import TestSupport

    return TestSupport


#: The ``::testing::Test`` members a test asks unqualified about the test being run.
#: A test body says ``HasFailure()`` and reads the fixture's inherited static;
#: inside a lambda or a local class of one there is no ``self`` to read it from,
#: and the translation reaches it as ``ROOT.HasFailure`` - so it is provided here.
GTEST_STATE = ("HasFailure", "HasFatalFailure", "HasNonfatalFailure", "IsSkipped")


def _gtest_state(name: str) -> Any:
    """One of :data:`GTEST_STATE`, GoogleTest's own answer for the running test."""
    from ...pycxx.runtime.gtest.fixtures import Test

    return getattr(Test, name)


class RootProxy(HostNamespace):
    """ROOT's namespace, looked up late: :mod:`xrdroot.pyroot`, or whatever is bound.

    It is plain C++'s host, configured: pyroot is the namespace, :data:`USED`
    are the namespaces a macro says ``using`` for, ``TestSupport`` and the
    GoogleTest state its unit tests read are provided beside GoogleTest, and
    ``std`` is pyroot's.
    """

    def __init__(self) -> None:
        # ROOT's typedefs called like functions, ``Long64_t(x)``, are casts.
        casts = {name: _cast(target) for name, target in TYPEDEFS.items()}
        state = {name: partial(_gtest_state, name) for name in GTEST_STATE}
        #: ``gCling`` is ROOT's interpreter handle, for the two lookups the unit tests make
        #: through it; pyroot's own proxy still keeps ``gCling`` null, as its unit test asserts.
        #: ``TApplication``, ``TRint`` and ``gApplication`` are not here: pyroot's namespace
        #: answers all three itself - the host's one session class and its one application - and
        #: it is looked in before anything provided.
        provided = {**casts, **state, "TestSupport": _test_support, "gCling": _g_cling}
        super().__init__(_pyroot, USED, provided, _std)

    def _looked_in(self, namespace: Any, name: str) -> tuple[Any, BaseException | None]:
        """A name found through a used namespace, including one the runtime provides beside
        pyroot - ``using namespace ROOT::TestSupport`` reaches ``CheckDiagsRAII`` there."""
        found, refused = super()._looked_in(namespace, name)
        if found is not None:
            return found, refused
        for used in self._namespaces:
            provider = self._provided.get(used)
            if provider is None:
                continue
            try:
                member = getattr(provider(), name)
            except (AttributeError, UnsupportedFeatureError):
                continue
            if member is not None:
                return member, refused
        return None, refused

    def __getattr__(self, name: str) -> Any:
        if name == "gCling" and self.in_session():
            return _g_cling()
        return super().__getattr__(name)

    def in_session(self) -> bool:
        """Are names looked up in the session's own ROOT, and not in one a test has bound?"""
        return not self._bound or self._bound[-1] is sys.modules.get(DEFAULT)

    def looked_in(self) -> tuple[str, ...]:
        """The namespaces a program has said ``using`` for, in the order they are looked in."""
        return tuple(self._namespaces)

    def restore_lookins(self, namespaces: tuple[str, ...]) -> None:
        """Put the looked-in namespaces back as they were: a program's ``using namespace``
        directives are its own, as a C++ translation unit's are, and what it runs them for
        over - ROOT does not have the next macro look its names up through the last one's."""
        if self._namespaces != namespaces:
            object.__setattr__(self, "_namespaces", tuple(namespaces))
            self._resolved.clear()

    def __setattr__(self, name: str, value: Any) -> None:
        """``n = 2`` of a macro's own variable, which pyroot hands out where it has none of the
        name itself, or of one of ROOT's."""
        held = VARIABLES.get(name)
        if held is None or not self.in_session() or name in vars(self.namespace()):
            super().__setattr__(name, value)
        else:
            held.write(value)


#: The Python a value of each kind of C++ arithmetic type is, by the type's name.
CASTS: dict[str, Any] = {"float": float, "double": float, "long double": float, "bool": bool}


class _Cling:
    """``gCling``: the interpreter handle ROOT's own unit tests call, with the two lookups
    they make through it - a class-info descriptor and a function the class scope names."""

    def ClassInfo_Factory(self, name: Any = "") -> Any:
        from ...pyroot.core.troot import gInterpreter

        return gInterpreter.ClassInfo_Factory(name)

    def GetFunction(self, cl: Any, name: Any) -> Any:
        """A function in the class scope; this kit does not resolve templates here, so null."""
        del cl, name
        return None


def _g_cling() -> _Cling:
    """``gCling``: an interpreter-like handle, distinct from pyroot's ``gCling`` which stays
    null for the test that asserts ROOT's pointer is empty before an interpreter starts."""
    return _Cling()


def _cast(target: str) -> Any:
    """The conversion ``Int_t(x)`` makes: to ``int``, ``float`` or ``bool``."""
    return lambda: CASTS.get(target, int)


ROOT = RootProxy()


def variable_address(name: str, value: Any) -> Any:
    """``&n`` of a line run by itself: where the number or pointer ``n`` of an earlier line or
    macro is kept - or ``value``, which is what the name means, for an object or a name of
    ROOT's: an object stands for its own address."""
    ours = name in vars(ROOT.namespace())
    held = (SESSION if ours else VARIABLES).get(name)
    return held if held is not None and held.ctype and ROOT.in_session() else value
