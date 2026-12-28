"""ROOT's dialect of C++: what a macro written against ROOT uses without declaring.

A ROOT macro is C++ in ROOT's dialect. Its typedefs (``Int_t``, ``Double32_t``)
are the types they stand for, a name spelled like ROOT's classes (``TH1F``,
``RooRealVar``, ``RVec``) is a type, its headers define ``ClassDef`` and
``R__LOAD_LIBRARY``, its unit tests have ``ROOT_EXPECT_ERROR``, and every name
the macro does not declare is ROOT's: ``ROOT.TH1F``, found in
:mod:`xrdroot.pyroot` through :data:`~.runtime.root.ROOT`. :data:`ROOT` says
all of that to :mod:`xrdroot.pycxx` as a :class:`~xrdroot.pycxx.dialect.Dialect`,
with the hooks of :mod:`.emit` for the patterns of ROOT's that need code.
"""

from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..pycxx import gtest_macros
from ..pycxx.ctype import CType
from ..pycxx.dialect import Dialect, Prelude, using
from ..pycxx.variables import SESSION, VARIABLES, keep_variables
from . import emit, returned
from .layouts import LAYOUTS
from .runtime import ROOT as HOST
from .runtime import __all__ as RUNTIME_NAMES
from .typedefs import TYPEDEFS

__all__ = ["ROOT", "LIBRARY", "dialect", "TYPEDEFS", "PREDEFINED", "ROOT_VERSION"]

#: ROOT's typedefs that are pointers to what a macro never sees inside - ``TXMLEngine``'s
#: handles - which a macro copies, compares and passes by reference as the pointers they are.
POINTER_TYPEDEFS = frozenset({"XMLNodePointer_t", "XMLAttrPointer_t", "XMLNsPointer_t",
                              "XMLDocPointer_t"})  # fmt: skip


#: What a ROOT class name looks like, when nothing declared it: TH1F, RooRealVar, RVec...
CLASS = re.compile(r"^(?:T[A-Z]|Roo[A-Z]|R[A-Z][a-z]|TMVA|Math[A-Z])\w*$")
#: What a ROOT typedef looks like, when nothing declared it: ``Int_t``, ``Color_t``.
TYPEDEF = re.compile(r"^[A-Z]\w*_t$")

#: The namespaces whose members named with a capital are types rather than functions.
TYPE_NAMESPACES = frozenset({"ROOT", "RooFit", "RooStats", "TMVA", "Math", "RDF", "VecOps"})

#: ROOT's templates, which begin a template argument list after them whatever else is known.
TEMPLATES = frozenset(
    """RVec TMatrixT TMatrixTSym TVectorT TMatrixTSparse TParameter TTreeReaderValue
    TElementActionT TElementPosActionT
    TTreeReaderArray RResultPtr RNode TArrayT RVecOps TNDArrayT THnT THnSparseT RHist RTensor
    TMatrixTRow TMatrixTColumn TMatrixTDiag dynamic_range_cast static_range_cast
    TIterCategory KahanSum
    TCpu TCuda TReference TCpuMatrix TCpuTensor TCpuBuffer TDeepNet TNet ATensor
    TGeneralLayer VGeneralLayer TDenseLayer TBatchNormLayer TConvLayer TMaxPoolLayer
    TReshapeLayer TTensorDataLoader TDataLoader TSGD TAdam TAdagrad TRMSProp TAdadelta
    SofieFunctor""".split()
)

#: ROOT's version as Cling reports it, ``ROOT_VERSION(6, 40, 4)``.
ROOT_VERSION = (6 << 16) | (40 << 8) | 4

#: The macros defined before a macro's first line, past the language's and the platform's:
#: Cling's and ROOT's own.
#: ``__APPLE__``, ``__arm64__`` and ``R__MACOSX`` are the platform this kit is measured on and
#: configured as - the oracle's ``root-config --features`` come from a macOS ARM64 build, and
#: a macro's ``#if !(defined(R__MACOSX) && defined(__arm64__))`` is a guard ROOT itself
#: compiles out there, as ``dataframe_vary``'s throwing-from-jitted-code test is. ``R__LINUX``
#: and ``R__UNIX`` are not defined on that platform, and a file written for both must see the
#: ones it would be compiled with.
#: ``R__HAS_MATHMORE``, ``R__HAS_VDT`` and ``R__HAS_CURL`` are RConfigure.h's for a ROOT built
#: with MathMore, VDT and curl, as the ROOT releases (and the one tutorials are compared
#: against) are: its macros take those branches, and the remote-reading data sources take
#: the curl-shaped one rather than davix's.
PREDEFINED = f"""
#define __CLING__ 1
#define __APPLE__ 1
#define __arm64__ 1
#define R__MACOSX 1
#define R__BYTESWAP 1
#define R__USE_IMT 1
#define R__HAS_TMVACPU 1
#define R__HAS_PYMVA 1
#define R__HAS_MATHMORE 1
#define R__HAS_VDT 1
#define R__HAS_CURL 1
#define ROOT_VERSION_CODE {ROOT_VERSION}
#define ROOT_VERSION(a, b, c) (((a) << 16) + ((b) << 8) + (c))
#define R__LOAD_LIBRARY(x)
#define R__ADD_INCLUDE_PATH(x)
#define R__ADD_LIBRARY_PATH(x)
#define R__CLASS_VERSION(version) public: static Version_t Class_Version() {{ return version; }}
#define RootClassVersion(Class, version) \
   static auto _R__CLASS_VERSION_ = {emit.CLASS_VERSION}(Class, version);
#define R__CLASS_INFO(name) R__CLASS_INFO_IMPL(name, virtual)
#define R__CLASS_INFO_IMPL(name, v) static TClass *Class() {{ return TClass::GetClass(#name); }} \
   static const char *Class_Name() {{ return #name; }} \
   v TClass *IsA() const {{ return TClass::GetClass(#name); }} \
   v void Streamer(TBuffer &b) {{ TClass::GetClass(#name)->Streamer(this, b); }}
#define ClassDef(name, version) R__CLASS_VERSION(version) R__CLASS_INFO(name)
#define ClassDefOverride(name, version) R__CLASS_VERSION(version) R__CLASS_INFO(name)
#define R__LOG_PRETTY_FUNCTION __PRETTY_FUNCTION__
#define R__LOG_AT {{R__LOG_PRETTY_FUNCTION, __FILE__, __LINE__}}
#define R__FAIL(msg) ROOT::RError(msg, R__LOG_AT)
#define R__FORWARD_RESULT(res) std::move(res.Forward(R__LOG_AT))
#define R__FORWARD_ERROR(res) res.ForwardError(std::move(res), R__LOG_AT)
#define ClassDefNV(name, version) R__CLASS_VERSION(version) R__CLASS_INFO_IMPL(name, )
#define ClassDefInline(name, version) R__CLASS_VERSION(version) R__CLASS_INFO(name)
#define ClassDefInlineOverride(name, version) R__CLASS_VERSION(version) R__CLASS_INFO(name)
#define ClassDefInlineNV(name, version) R__CLASS_VERSION(version) R__CLASS_INFO_IMPL(name, )
#define ClassImp(name)
#define ClassImpUnique(name, key)
#define templateClassImp(name)
#define NamespaceImp(name)
#define RootStreamer(name, func)
#define R__EXTERN extern
#define BIT(n) (1ULL << (n))
#define SETBIT(n, i) ((n) |= BIT(i))
#define CLRBIT(n, i) ((n) &= ~BIT(i))
#define TESTBIT(n, i) ((bool)(((n) & BIT(i)) != 0))
#define _R__UNIQUE_(X) X
#define R__likely(expr) (expr)
#define R__unlikely(expr) (expr)
#define R__DEPRECATED(maj, min, reason)
#define RQ_OBJECT(name) \
   private: TQObjSender fQObject; \
   public: \
   bool Connect(const char *sig, const char *cl, void *rcvr, const char *slt) \
   {{ fQObject.SetSender(this); fQObject.SetSenderClassName(name); \
      return fQObject.Connect(sig, cl, rcvr, slt); }} \
   bool Disconnect(const char *sig = nullptr, void *rcvr = nullptr, const char *slt = nullptr) \
   {{ return fQObject.Disconnect(sig, rcvr, slt); }} \
   template <typename... T> void Emit(const char *sig, const T &...args) \
   {{ fQObject.Emit(sig, args...); }} \
   private:
#define Q_OBJECT
#define R__CLING_PTRCHECK(on)
#define _QUOTE_(name) #name
#define _R_QUOTEVAL_(name) _QUOTE_(name)
"""

#: ``ROOT/TestSupport.hxx``'s macros, past GoogleTest's own: the check of the diagnostics a
#: statement prints, which call ``::testing::internal``'s ``ExpectDiag``.
DIAGNOSTIC_MACROS = r"""
#define ROOT_EXPECT_DIAG(level, e, where, expected, full) \
   { ::testing::internal::ExpectDiag([&]() { e; }, level, where, expected, full, \
      __FILE__, __LINE__); }
#define ROOT_EXPECT_NODIAG(e) \
   { ::testing::internal::ExpectNoDiag([&]() { e; }, __FILE__, __LINE__); }
"""


#: The levels of ROOT's diagnostics that ``ROOT_EXPECT_<level>`` checks for, as ROOT names them.
DIAGNOSTICS = {"ERROR": "kError", "WARNING": "kWarning", "INFO": "kInfo", "SYSERROR": "kSysError"}


def _diagnostics() -> list[str]:
    """``ROOT_EXPECT_ERROR`` and kin, each also ``_PARTIAL``: the message need only be in it."""
    lines = []
    for word, level in DIAGNOSTICS.items():
        for suffix, full in (("", "true"), ("_PARTIAL", "false")):
            body = f"ROOT_EXPECT_DIAG({level}, e, where, expected, {full})"
            lines.append(f"#define ROOT_EXPECT_{word}{suffix}(e, where, expected) {body}")
    return lines


#: What including ``gtest/gtest.h`` or ``ROOT/TestSupport.hxx`` defines in a ROOT unit test:
#: GoogleTest's macros, and ``ROOT_EXPECT_ERROR`` and its kin, since every one may use them.
TESTS = Prelude(
    gtest_macros.PRELUDE + DIAGNOSTIC_MACROS + "\n".join(_diagnostics()) + "\n",
    "TEST",
    gtest_macros.REFUSED,
    "<gtest>",
)

#: The headers whose including defines those.
TEST_HEADERS = ("gtest/gtest.h", "gmock/gmock.h", "ROOT/TestSupport.hxx", "ROOTUnitTestSupport.h")

#: Headers of the libraries whose programs are not macros ROOT runs, and what each is.
OUT_OF_SCOPE = (
    (re.compile(r"^(?:Q[A-Z]\w*|Qt\w+/.*)$"), "a Qt widget program, which builds against Qt"),
    (re.compile(r"^(?:sycl/.*|CL/sycl\.hpp)$"), "a SYCL program, which runs on a device queue"),
    (
        re.compile(
            r"^TR(?:Interface|Object|FunctionExport|FunctionImport|DataFrame|Internal\w*)\.h$"
        ),
        "a program in R, which runs where an R interpreter is installed",
    ),
    (re.compile(r"^(?:TMPIFile|mpi)\.h$"), "an MPI program, whose ranks mpirun starts"),
)

#: ROOT methods that write through references, by name and number of arguments: which ones.
OUT_PARAMETERS: dict[tuple[str, int], tuple[int, ...]] = {
    # ``RNTupleSerializer``'s deserialisers hand their numbers back through the reference a
    # macro's variable is, as ``DeserializeInt32(buffer, value)`` does, and a string through
    # the one ``DeserializeString(buffer, size, s)`` fills.
    ("DeserializeInt16", 2): (1,),
    ("DeserializeUInt16", 2): (1,),
    ("DeserializeInt32", 2): (1,),
    ("DeserializeUInt32", 2): (1,),
    ("DeserializeInt64", 2): (1,),
    ("DeserializeUInt64", 2): (1,),
    ("DeserializeString", 3): (2,),
    ("DeserializeColumnType", 2): (1,),
    ("DeserializeFieldStructure", 2): (1,),
    ("DeserializeExtraTypeInfoId", 2): (1,),
    ("DeserializeFrameHeader", 3): (2,),
    ("DeserializeFrameHeader", 4): (2, 3),
    ("DeserializeFeatureFlags", 3): (2,),
    ("DeserializeEnvelope", 4): (3,),
    ("SerializeEnvelopePostscript", 3): (2,),
    # ``RRawFile::Readln(std::string &line)`` fills the cell a macro's string declared.
    ("Readln", 1): (0,),
    ("Rannor", 2): (0, 1),
    ("Sphere", 4): (0, 1, 2),
    ("Circle", 3): (0, 1),
    ("GetRandom2", 2): (0, 1),
    ("GetRandom2", 3): (0, 1),
    ("GetColorByName", 2): (1,),
    # ``NeedsMetaNameAsAlias(name, alias)`` writes the alias a type name must keep through
    # the ``std::string&`` it is given - which is how ``ntuple_type_name`` reads it.
    ("NeedsMetaNameAsAlias", 2): (1,),
    ("GetPosition", 2): (0, 1),
    ("GetRandom3", 3): (0, 1, 2),
    ("GetRandom3", 4): (0, 1, 2),
    ("ComputeRange", 4): (0, 1, 2, 3),
    # ``THLimitsFinder::OptimizeLimits(nbins, newbins, xmin, xmax, isInteger)`` writes
    # its bin count and range back through the three references a macro hands it.
    ("OptimizeLimits", 5): (1, 2, 3),
    ("GetPoint", 3): (1, 2),
    ("GetPoint", 4): (1, 2, 3),
    # ``TSpline::GetKnot(i, x, y)`` and ``GetCoeff(i, x, y, b, c, d)``, with two more for a
    # quintic: a macro marks the best point of a scan by the knot of its spline.
    ("GetKnot", 3): (1, 2),
    # ``TMatrixTBase::Randomize(alpha, beta, seed)`` and ``TVectorT::Randomize`` write the
    # Park-Miller seed back through their last argument.
    ("Randomize", 3): (2,),
    ("GetCoeff", 6): (1, 2, 3, 4, 5),
    ("GetCoeff", 8): (1, 2, 3, 4, 5, 6, 7),
    ("GetPointComplex", 3): (1, 2),
    ("GetPointComplex", 4): (2, 3),
    ("GetResult", 3): (1, 2),
    ("GetRange", 2): (0, 1),
    ("GetRange", 4): (0, 1, 2, 3),
    ("GetRange", 6): (0, 1, 2, 3, 4, 5),
    ("GetParLimits", 3): (1, 2),
    ("GetParameter", 3): (1, 2),
    ("GetParameter", 6): (1, 2, 3, 4, 5),
    ("GetBinXYZ", 4): (1, 2, 3),
    # A rotation's or a motion's numbers, each into a variable: ``e.GetComponents(a, b, c)``.
    # Two are an axis and the angle about it, or the beginning and the end of an array.
    ("GetComponents", 2): (1,),
    **{("GetComponents", count): tuple(range(count)) for count in (1, 3, 4, 9, 12, 16)},
    ("GetAngle", 1): (0,),
    ("GetObject", 2): (1,),
    ("Execute", 1): (0,),
    # ``ranluxpp``'s ``to_ranlux(lcg, ranlux, unsigned &c)`` fills the carry the macro hands
    # it, which is how ``to_lcg(ranlux, c, lcg)`` names the state a residue came from.
    ("to_ranlux", 3): (2,),
    # ``TBufferJSON::FromJSON(T*& obj, json)`` fills the pointer the macro hands it, so the
    # local is a cell - which is what makes ``arr2`` hold the array the JSON described.
    ("FromJSON", 2): (0,),
    # ``ROOT::TMetaUtils::GetCppName(name, text)`` fills the string the macro hands it, which is
    # how ROOT's own unit test reads the name back.
    ("GetCppName", 2): (0,),
    ("GetInterpreterTypeName", 2): (1,),
    # ``RGeomDescription::SearchVisibles(find, hjson, json)`` and ``ProduceDrawingFor(id,
    # json)`` write the messages a page is sent into the strings they are handed.
    ("SearchVisibles", 3): (1, 2),
    ("ProduceDrawingFor", 2): (1,),
    ("ProduceDrawingFor", 3): (1,),
    # What the event display's calorimeters, digits and placements answer by reference.
    ("ScanMinMaxValues", 2): (0, 1),
    ("GetEtaLimits", 2): (0, 1),
    ("GetRnrFrame", 2): (0, 1),
    ("GetPhiLimits", 2): (0, 1),
    ("Unscale", 3): (0, 1, 2),
    ("GetScale", 3): (0, 1, 2),
    ("GetPos", 3): (0, 1, 2),
    ("ProjectPoint", 4): (0, 1, 2),
    ("ProjectPoint", 5): (0, 1, 2),
    ("GetInterpreterTypeName", 3): (1,),
    # ``TSocket::Recv(TMessage *&mess)`` and ``Recv(char *mess, Int_t max)`` fill what they are
    # handed - the message, or the characters of a string message - as
    # ``TSocket::GetOption(id, int &val)`` fills the number it was asked for. Without these the
    # cell hserv.C reads is empty and the macro's ``strcmp`` would compare nothing.
    ("Recv", 1): (0,),
    ("Recv", 2): (0, 1),
    ("Recv", 3): (0, 2),
    ("ReadString", 2): (0,),
    ("ReadInt", 1): (0,),
    ("ReadLong64", 1): (0,),
    ("GetOption", 2): (1,),
    # ``SMatrix::Inverse(int &ifail)`` sets ``ifail`` to 0 where the inversion worked and to 1
    # where it did not (``Math/SMatrix.h``), so the macro's own local is a cell - and a macro
    # that never reads it is no worse off, since the matrix is handed back either way.
    ("Inverse", 1): (0,),
    ("InverseFast", 1): (0,),
    # ``TDecompBase::DiagProd(diag, tol, Double_t &d1, Double_t &d2)`` writes the product of the
    # diagonal's mantissa and its power of two into the macro's own two locals, which is what
    # ``gtest/math/matrix/testMatrixTDecomp.cxx`` hands it - through a subclass of its own, so
    # the qualifier the macro writes is the base class's.
    ("DiagProd", 4): (2, 3),
    ("DecodeNameCycle", 3): (2,),
    # ``TClassEdit::GetStdArrayProperties(name, buf, maxi, ndim)`` fills the three the macro
    # hands it: the values' type, the five maximum indices and how many of them there are
    # (``roottest/root/io/stdarray/namesAnalysis``). The array is mutable where it is; the
    # string and the number need the cell.
    ("GetStdArrayProperties", 4): (1, 3),
    ("GetNormalizedName", 2): (0,),
    # ``TClassEdit::TSplitType::ShortType(std::string &answer, int mode)`` writes the shortened
    # spelling through its first argument, which is a ``std::string`` a macro declared - so that
    # local is a cell. ROOT also has a value form, ``TClassEdit::ShortType(name, mode)``, whose
    # first argument is the name to shorten; that form's argument is read, not written, so the
    # cell it may arrive in is unwrapped by ``TClassEdit.ShortType`` itself.
    ("ShortType", 2): (0,),
    ("DecodeNameCycle", 4): (2,),
    ("HLS2RGB", 6): (3, 4, 5),
    ("RGB2HLS", 6): (3, 4, 5),
    ("HSV2RGB", 6): (3, 4, 5),
    ("RGB2HSV", 6): (3, 4, 5),
    ("GetRGB", 3): (0, 1, 2),
    ("DecayShift", 3): (0, 1, 2),
    ("GetCoeff", 3): (1, 2),  # a decay channel's, a chain's
    ("GetHLS", 3): (0, 1, 2),
    ("AbsPixeltoXY", 4): (2, 3),
    ("GetPadPar", 4): (0, 1, 2, 3),
    ("GetZoomPosition", 4): (0, 1, 2, 3),
    ("GetMinimumAndMaximum", 2): (0, 1),
    ("mnstat", 6): (0, 1, 2, 3, 4, 5),
    ("GetStats", 4): (0, 1, 2, 3),
    # Minuit's: ``TVirtualFitter::GetStats(amin, edm, errdef, nvpar, nparx)`` and ``TMinuit``'s
    # commands, which hand back an error flag, a parameter or its errors through references.
    ("GetStats", 5): (0, 1, 2, 3, 4),
    ("GetErrors", 5): (1, 2, 3, 4),
    ("mnexcm", 4): (3,),
    ("mncomd", 2): (1,),
    ("mnparm", 7): (6,),
    ("mnpout", 7): (1, 2, 3, 4, 5, 6),
    ("mnerrs", 5): (1, 2, 3, 4),
    ("GetMinosError", 3): (1, 2),
    ("GetSigma", 2): (0, 1),
    ("GetSigmaX", 2): (0, 1),
    ("GetSigmaY", 2): (0, 1),
    ("GetRo", 2): (0, 1),
    ("GetBackgroundParameters", 6): (0, 1, 2, 3, 4, 5),
    ("GetTailParameters", 6): (0, 1, 2, 3, 4, 5),
    ("GetTailParameters", 16): tuple(range(16)),
    ("GetAngles", 3): (0, 1, 2),
    ("ShiftToNext", 1): (0,),
    ("GetEntryAndTree", 2): (1,),
    # ``TLeaf::GetLeafCounter(countval)`` answers the leaf counting this one's values and
    # tells the macro's own local how many values an entry holds - ``arr[64]/d[0,100,32]``
    # says 64 and no leaf counts it - which is what gtest/tree/tree/testTTreeTruncatedDatatypes
    # reads back.
    ("GetLeafCounter", 1): (0,),
    ("ShiftToNext", 2): (0,),
    ("GetAngles", 6): (0, 1, 2, 3, 4, 5),
    ("Det", 2): (0, 1),
    ("Determinant", 2): (0, 1),
    ("Solve", 2): (1,),
    # ``TFoam`` reports through references: ``GetIntegMC(MCresult, MCerror)``,
    # ``Finalize(IntNorm, Errel)`` and ``GetWtParams(eps, AveWt, WtMax, Sigma)`` are how
    # ``foam_demo.C`` and ``foam_kanwa.C`` read what a generation amounted to, and the
    # one-reference forms of ``GetMCwt`` and ``GetPrimary`` are the header's own.
    ("GetIntegMC", 2): (0, 1),
    ("GetIntNorm", 2): (0, 1),
    ("Finalize", 2): (0, 1),
    ("GetWtParams", 4): (1, 2, 3),
    ("GetMCwt", 1): (0,),
    ("GetPrimary", 1): (0,),
    # ``TRolke``'s limits, and the count each is for: ``tr.GetLimits(low, high)``.
    ("GetLimits", 2): (0, 1),
    ("GetSensitivity", 2): (0, 1),
    ("GetSensitivity", 3): (0, 1),
    ("GetLimitsQuantile", 3): (0, 1, 2),
    ("GetLimitsQuantile", 4): (0, 1, 2),
    ("GetLimitsML", 3): (0, 1, 2),
    ("GetCriticalNumber", 1): (0,),
    ("GetCriticalNumber", 2): (0,),
    # ``LikelihoodInterval``'s ends: ``interval->FindLimits(s, lower, upper)``.
    ("FindLimits", 3): (1, 2),
    # ``DistSampler::SampleBin(prob, value, error)``, its error by address, and the
    # ``GetDomain(xmin, xmax)`` of UNU.RAN's distributions.
    ("SampleBin", 2): (1,),
    ("SampleBin", 3): (1,),
    ("GetDomain", 2): (0, 1),
}


#: TMath's functions that return an integer; the rest of TMath returns a double - but for
#: those overloaded on their arguments, which return what they are given.
TMATH_INTEGERS = frozenset(
    "Nint FloorNint CeilNint BinarySearch LocMin LocMax Even Odd Permute".split()
)
TMATH_OVERLOADED = frozenset("Abs Sign Min Max Hypot".split())

#: What ROOT's decompositions give back by value - matrices and vectors, which ``auto x =
#: y`` then copies, as C++ copies them - by class and method.
RETURNED = {
    ("RNTupleView", "operator()"): "T",
    **{("TDecompQRH", name): "TMatrixD" for name in ("GetOrthogonalMatrix", "GetQ", "GetR")},
    **{("TDecompQRH", name): "TVectorD" for name in ("GetUp", "GetW")},
    **{("TDecompSVD", name): "TMatrixD" for name in ("GetU", "GetV", "Invert")},
    ("TDecompSVD", "GetSig"): "TVectorD",
    **{("TDecompLU", name): "TMatrixD" for name in ("GetLU", "Invert")},
    ("TDecompChol", "GetU"): "TMatrixD",
    **{
        (kind, "str"): "std::string"
        for kind in ("HijackMessageStream", "RooHelpers::HijackMessageStream")
    },
    **{(kind, "Invert"): "TMatrixDSym" for kind in ("TDecompChol", "TDecompBK")},
    **{("RNTupleWriter", name): "RNTupleWriter" for name in ("Recreate", "Append")},
    **{("RNTupleParallelWriter", name): "RNTupleParallelWriter" for name in ("Recreate", "Append")},
    #: A fill context is a ``shared_ptr`` in ROOT; here the context is the object itself, as
    #: every smart pointer's object is, so giving the pointer up is giving the context up -
    #: which is what flushes what it gathered, in the order its holder was let go.
    **{
        (kind, "CreateFillContext"): "RNTupleFillContext"
        for kind in ("RNTupleWriter", "RNTupleParallelWriter")
    },
    ("RField", "CreateObject"): "RFieldObject",
    **{
        (kind, name): "ROOT::Internal::RPageRef"
        for kind in ("RPagePool", "ROOT::Internal::RPagePool")
        for name in ("GetPage", "RegisterPage")
    },
    **{("RFile", name): "RFile" for name in ("Open", "Update", "Recreate")},
    #: Where a base class's part of an object starts, in bytes - so ``((char*)obj) + offset`` is
    #: the base's address, which is how roottest's ``datamodelevolution`` generator walks a
    #: class's bases. Without the type the sum reads as a string concatenation.
    ("TClass", "GetBaseClassOffset"): "Int_t",
    ("TChain", "GetCurrentFile"): "TFile*",
    ("TTree", "GetCurrentFile"): "TFile*",
    ("TChain", "GetFile"): "TFile*",
    #: The lookups that answer a pointer to an object, which a macro compares with ``0`` or with
    #: ``nullptr`` as pointers - ``one->GetBranch("run2") != 0`` - and where two of them are the
    #: same object or not. Without the pointer type, ``!= 0`` is Python's against ``None``, which
    #: says a tree without the branch has it.
    **{
        (kind, name): "TBranch*"
        for kind in ("TTree", "TChain")
        for name in ("GetBranch", "FindBranch", "GetBranchLoop")
    },
    **{
        (kind, name): "TTreeIndex*"
        for kind in ("TTree", "TChain")
        for name in ("GetTreeIndex", "GetTreeIndexObject")
    },
    ("TTree", "GetFriend"): "TFriendElement*",
    ("TTree", "GetFriendElement"): "TFriendElement*",
    ("TFriendElement", "GetTree"): "TTree*",
    ("TFriendElement", "GetFile"): "TFile*",
    ("TChain", "GetTree"): "TTree*",
    #: The same for a member of a class a macro declares: ``*(int *)(((char *)obj) +
    #: member->GetOffset()) = v`` is how roottest's ``datamodelevolution`` fills one, and a sum of
    #: no known type reads as a string concatenation there too.
    ("TDataMember", "GetOffset"): "Int_t",
    #: A member's own type, which a filler switches on: ``member->GetDataType()->GetType()``, and
    #: ``GetDataType`` is null for a member that is no basic type.
    ("TDataMember", "GetDataType"): "TDataType*",
    ("TDataMember", "GetTrueTypeName"): "char*",
    #: A graph's points and bars are pointers into storage the graph owns, so a program hands one
    #: to an algorithm: ``std::is_sorted(graph.GetX(), graph.GetX() + n)`` is a range of the
    #: points, and every kind of bar the family has answers with its own array.
    **{
        (kind, name): "Double_t*"
        for kind in (
            "TGraph",
            "TGraphErrors",
            "TGraphAsymmErrors",
            "TGraphBentErrors",
            "TGraphMultiErrors",
        )
        for name in (
            "GetX",
            "GetY",
            "GetEX",
            "GetEY",
            "GetEXlow",
            "GetEXhigh",
            "GetEYlow",
            "GetEYhigh",
            "GetEXlowd",
            "GetEXhighd",
            "GetEYlowd",
            "GetEYhighd",
        )
    },
}

#: GenVector's coordinate reads answer a double, whichever coordinate system the vector
#: holds: a template body asks ``v.x()`` and ``v.r()`` as numbers.
VECTOR_READS = frozenset(
    """x y z X Y Z r R rho Rho phi Phi theta Theta eta Eta mag Mag mag2 Mag2 perp Perp
    perp2 Perp2 E e t P p Px Py Pz M Mt Et Pt M2 P2 Et2 Mt2 Rapidity""".split()
)  # fmt: skip
for _vector in (
    "ROOT::Math::DisplacementVector3D",
    "ROOT::Math::PositionVector3D",
    "ROOT::Math::LorentzVector",
    "DisplacementVector3D",
    "PositionVector3D",
    "LorentzVector",
    "XYZVector",
    "XYZPoint",
    "XYZVectorF",
    "XYZPointF",
    "Polar3DVector",
    "RhoEtaPhiVector",
    "RhoZPhiVector",
    "Polar3DPoint",
    "RhoEtaPhiPoint",
    "RhoZPhiPoint",
    "PxPyPzEVector",
    "PxPyPzMVector",
    "PtEtaPhiEVector",
    "PtEtaPhiMVector",
    "XYZTVector",
):
    for _read in VECTOR_READS:
        RETURNED[_vector, _read] = "double"

#: GenVector's rotations, boosts and motions multiply a vector into a vector of the
#: vector's own class; the result of ``r * v`` is the right operand's type.
ROTATING_CLASSES = frozenset(
    """Rotation3D RotationX RotationY RotationZ RotationZYX EulerAngles AxisAngle Quaternion
    LorentzRotation Boost BoostX BoostY BoostZ Transform3D Translation3D""".split()
)  # fmt: skip
RIGHT_RESULT_OPERATORS = frozenset(
    (name, "*")
    for name in [*ROTATING_CLASSES, *(f"ROOT::Math::{one}" for one in ROTATING_CLASSES)]
)

#: What a tensor's ``GetData`` points to, by every name a program may use for its class.
for _tensor in ("RTensor", "Experimental::RTensor", "TMVA::Experimental::RTensor"):
    RETURNED[_tensor, "GetData"] = "T*"

#: What a random generator's draws are: a ``Double_t`` for the continuous distributions and an
#: ``UInt_t`` for the counting ones, as ROOT declares them. A loop that weighs a draw -
#: ``1 + rnd.Rndm() * 1000.`` - is then a typed multiply-add, one C library call on a number
#: already a double, rather than the same question asked of the operands at every turn.
TRANDOM_DRAWS = frozenset({"TRandom", "TRandom1", "TRandom2", "TRandom3", "TRandomCol",
                           "TRandomGen"})  # fmt: skip
for _generator in TRANDOM_DRAWS:
    for _draw in ("Rndm", "Gaus", "GausBM", "Landau", "BreitWigner", "Exp", "Uniform"):
        RETURNED[_generator, _draw] = "double"
    for _count in ("Integer", "Poisson", "PoissonD", "Binomial"):
        RETURNED[_generator, _count] = "unsigned int"

#: The tables of the graph SOFIE's code is handed, so that one's ``GetData() + n`` is a place in
#: it, by every name a program may use for its class.
DATA_MEMBERS = {
    (f"{_scope}GNN_Data", _member): f"RTensor<{_kind}>"
    for _scope in ("", "SOFIE::", "Experimental::SOFIE::", "TMVA::Experimental::SOFIE::")
    for _member, _kind in (
        ("node_data", "float"),
        ("edge_data", "float"),
        ("global_data", "float"),
        ("edge_index", "int"),
    )
}
#: ``RDatasetSpec::REntryRange``: what the ends of a global range are. ROOT's own test texts
#: join a ``Long64_t`` to a ``std::string``, which C++ has no operator for - the translation
#: writes it in decimal, as it does every ``std::string + n`` (:func:`_decimal`).
DATA_MEMBERS.update(
    {
        (scope + "RDatasetSpec::REntryRange", member): "long long"
        for scope in ("", "ROOT::RDF::Experimental::")
        for member in ("fBegin", "fEnd")
    }
)

#: ROOT's methods that answer a ``const char *`` in every class that has one.
TEXT_METHODS = frozenset(
    """c_str Data GetName GetTitle GetOption GetDrawOption ClassName GetClassName GetField
    GetFieldName GetFieldTypeName GetTypeName GetFullTypeName GetTrueTypeName GetBinLabel
    GetTimeFormat""".split()
)

#: ROOT's getters, whose call leaves the object as it was: a loop bound using them is fixed.
READ_ONLY = frozenset(
    """GetN GetNbinsX GetNbinsY GetNbinsZ GetEntries GetEntriesFast GetSize GetLast GetNpar
    GetNdim GetNrows GetNcols GetNoElements GetXmin GetXmax GetBinContent GetNumberOfPoints
    GetListOfKeys numEntries getSize GetNumberOfBins GetNofBins""".split()
)

#: The methods that read another entry into the variables ``SetBranchAddress`` was given, or
#: ``TTree::Branch``: ``n`` of ``for (int i = 0; i < n; ++i) tree->GetEntry(i)`` may be one.
REFILLING = frozenset(
    """GetEntry GetEvent GetEntryWithIndex Next SetEntry SetLocalEntry Draw Scan
    Process""".split()
)
#: What such a method changes by itself, being made with the reader it is read by.
REFILLED = frozenset({"TTreeReaderValue", "TTreeReaderArray"})

#: What a view of part of a matrix is called after: ``TMatrixDRow``, ``TMatrixTDiag<double>``.
VIEWS = ("Row", "Column", "Diag", "Sub", "Flat", "Row_const", "Column_const", "Diag_const")

#: ROOT's classes a variable of is set by ``=`` in place: a matrix's view, which ``view =
#: value`` writes through, and those whose ``operator=`` takes a number or a label rather than
#: making the object anew - ``RooRealVar x(...); x = 3;`` (rf402) - and a ``TRef``, whose
#: ``operator=`` writes into the reference, so the action numbered in its bits survives
#: ``fReference = obj`` (roottest/root/io/references/actions). So is a rotation, a boost or a
#: motion of GenVector, whose ``operator=`` converts: ``EulerAngles e; e = Rotation3D(a);`` is
#: the angles of that rotation.
ASSIGNED = re.compile(
    rf"^(?:TRef|TMatrix.*(?:{'|'.join(VIEWS)})|TMatrix[DFS](?:Sym)?|RooRealVar|RooStringVar|RooCategory"
    r"|optional|variant"
    r"|Rotation(?:3D|X|Y|Z|ZYX)|EulerAngles|AxisAngle|Quaternion|LorentzRotation|Boost[XYZ]?"
    r"|(?:Transform|Translation|Plane)3D)$",
    re.S,
)


def _genvector_members(name: str, args: list[Any]) -> dict[str, Any] | None:
    """GenVector's ``Scalar`` and ``CoordinateType``, from the coordinate system it holds."""
    if name.rsplit("::", 1)[-1] not in (
        "DisplacementVector3D", "PositionVector3D", "LorentzVector",
    ):
        return None
    if not args or not isinstance(args[0], CType):
        return None
    coordinate = args[0]
    if not coordinate.args or not isinstance(coordinate.args[0], CType):
        return None
    return {"CoordinateType": coordinate, "Scalar": coordinate.args[0]}


#: The member aliases of TMVA's DNN classes, each the C++ type it stands for as a function of
#: the arguments of the template instance the class is - ``TCpu<double>::Matrix_t`` is a
#: ``TCpuMatrix<double>``. TMVA's DNN tests name them without including the headers that
#: declare them, so what they stand for is here as data.
def _dnn_members(name: str, args: list[CType]) -> dict[str, CType] | None:
    """The aliases of the DNN class ``name``, an instance of ``args``."""
    if name in ("TDeepNet", "TNet"):
        return _deep_net_members(args)
    kind = args[0] if args and isinstance(args[0], CType) else CType("double")
    matrix, tensor = CType("TCpuMatrix", args=[kind]), CType("TCpuTensor", args=[kind])
    if name in ("TCpu", "TCuda", "TReference"):
        return {
            "Scalar_t": kind,
            "Matrix_t": matrix,
            "Tensor_t": tensor,
            "HostBuffer_t": CType("TCpuBuffer", args=[kind]),
            "DeviceBuffer_t": CType("TCpuBuffer", args=[kind]),
        }
    if name in ("TCpuMatrix", "TCpuTensor"):
        return {"Scalar_t": kind, "Matrix_t": matrix, "Tensor_t": tensor}
    return None


#: ``ROOT::Internal::RByteSwap<N>::value_type``: the ``N``-byte unsigned integer a page of that
#: width is read as before it is swapped. ``Byteswap.hxx`` has one for each of these widths and
#: no other, and ``RColumnElement.hxx`` names it through the template's own parameter to read a
#: page's bytes as the words they are.
SWAPPED_WORDS = {1: "unsigned char", 2: "unsigned short", 4: "unsigned int",
                 8: "unsigned long long"}  # fmt: skip


def _container_members(name: str, args: list[CType]) -> dict[str, CType] | None:
    """The aliases ``ROOT::RVec<T>`` declares: its ``value_type`` is ``T``, and its
    ``size_type`` is a ``size_t`` as every container's is.

    A template written over a container names its elements through the parameter -
    ``typename T::value_type val`` of ROOT's ``newstl`` fill - and the argument of the
    instantiation is the only thing that says what the element is.
    """
    if name.rsplit("::", 1)[-1] != "RVec" or not args or not isinstance(args[0], CType):
        return None
    return {"value_type": args[0], "size_type": CType("unsigned long")}


def _rntuple_members(name: str, args: list[CType]) -> dict[str, CType] | None:
    """The aliases of RNTuple's page-level classes, each the C++ type it stands for as a
    function of the arguments of the template instance the class is."""
    if name.rsplit("::", 1)[-1] != "RByteSwap":
        return None
    width = _written_number(args[0]) if args else None
    word = SWAPPED_WORDS.get(width) if width is not None else None
    return {"value_type": CType(word)} if word is not None else None


def _written_number(argument: Any) -> int | None:
    """The number a template argument already stands for - ``RByteSwap<4>``'s - or ``None``
    where it is a value parameter of the template the name is written in, which is not a width
    the translator can pick a type for until the instantiation gives it one."""
    value = getattr(argument, "value", argument)
    return value if isinstance(value, int) else None


def _deep_net_members(args: list[CType]) -> dict[str, CType]:
    """``TDeepNet<Architecture_t, Layer_t>``'s aliases: its architecture's, and its layers'."""
    architecture = args[0] if args and isinstance(args[0], CType) else CType("TCpu")
    layer = args[1] if len(args) > 1 else CType("VGeneralLayer", args=[architecture])
    return {
        **(_dnn_members(architecture.name, list(architecture.args)) or {}),
        "Architecture_t": architecture,
        "Layer_t": layer,
    }


def _has_header(header: str) -> bool:
    """``__has_include("TUnuran.h")``: ROOT has a class's header where it was built with the
    class, which here is where the namespace has one."""
    from .. import pyroot

    return hasattr(pyroot, Path(header).stem)


#: ROOT's matrices and vectors, whose ``m = 1.0`` sets every element: ``operator=(Element)``.
NUMBER_FILLED = frozenset(
    {"TMatrixT", "TMatrixTSym", "TMatrixTSparse", "TVectorT"}
    | {f"{name}{kind}" for name in ("TMatrix", "TVector") for kind in "DF"}
    | {f"TMatrix{kind}Sym" for kind in "DF"}
)

#: ``ROOT::RVecF`` and its kind: ``RVec``s whose element type their name gives.
TYPED_VECTORS = frozenset(
    f"RVec{kind}" for kind in ("B", "C", "D", "F", "I", "L", "LL", "U", "UL", "ULL")
)

#: ROOT's numeric aliases identify the same RVec specializations as their template spellings.
VECTOR_ALIASES = {"RVecC": "char", "RVecD": "double", "RVecF": "float", "RVecI": "int",
                  "RVecL": "long", "RVecLL": "long long", "RVecU": "unsigned int",
                  "RVecUL": "unsigned long", "RVecULL": "unsigned long long"}  # fmt: skip


def _loaded(module: dict[str, Any], made: Any) -> None:
    """A macro's names from a header a loaded library was built from are the library's; its own
    variables are there for the lines run later. Text of no file's is no macro: what it
    declares, given to ``ProcessLine`` or to ``Declare``, is the session's."""
    from .library.loading import autoload_header, rebind

    for header in getattr(made, "included", ()):
        autoload_header(header)
    rebind(module, made)
    if HOST.in_session():
        declared = (made.notes or {}).get("variables", {})
        keep_variables(module, declared, SESSION if made.file.startswith("<") else VARIABLES)


def _parsed(unit: Any) -> dict[str, Any]:
    """The enumerations and the variables a program declares, as the interpreter knows them
    once it has read it.

    ROOT's interpreter declares an enumeration as it parses the declaration, so a line
    looking one up - ``TEnum::GetEnum("a::b::en")`` - finds it whether or not the line that
    declares it has run yet. The notes are stored with the translation, so that a run from
    the cache - which parses nothing - tells the interpreter the same as the run that
    translated it.
    """
    from .library.translate import enums_of, variables_of
    from .metaselection import selections

    enums = [note.as_stored() for note in enums_of(unit)]
    rules = selections(unit.decls)
    templates = _templates(unit.decls)
    if templates:
        _precision_members(unit.decls, {note["template"] for note in templates})
    return {
        "enums": enums,
        "variables": variables_of(unit),
        "templates": templates,
        "rules": rules,
    }


def _precision_members(decls: list[Any], templates: set[str]) -> None:
    """Keep ROOT's storage typedefs when a class template is instantiated by a member."""
    from ..pycxx.nodes import ClassDecl, DeclStmt

    for decl in decls:
        if isinstance(decl, ClassDecl):
            for group in decl.members:
                if isinstance(group, DeclStmt):
                    _precision_types(group.decls, templates)


def _precision_types(fields: list[Any], templates: set[str]) -> None:
    from ..pycxx.typeids import spelled

    for field in fields:
        kind = field.ctype
        if (
            kind.name in templates
            and all(isinstance(arg, CType) for arg in kind.args)
            and any(getattr(arg, "written", "") in ("Double32_t", "Float16_t") for arg in kind.args)
        ):
            names = [arg.written or spelled(arg, {}) or arg.name for arg in kind.args]
            kind.written = f"{kind.name}<{', '.join(names)}>"


def _scoped_name(name: str, scope: tuple[str, ...], local: set[str]) -> str:
    """Qualify ``name`` with ``scope`` when it names a sibling template in that namespace."""
    if scope and "::" not in name and name in local:
        return f"{'::'.join(scope)}::{name}"
    return name


def _qualify_default(ctype: Any, scope: tuple[str, ...], local: set[str]) -> str | None:
    """Spell a default template argument with its enclosing namespace qualified."""
    if ctype is None:
        return None
    from ..pycxx.typeids import spelled

    name = getattr(ctype, "name", "")
    if not name:
        return spelled(ctype, {}) or None
    qualified = _scoped_name(name, scope, local)
    args = getattr(ctype, "args", ())
    if args:
        inner = ",".join(_qualify_default(arg, scope, local) or str(arg) for arg in args)
        return f"{qualified}<{inner}>"
    return f"{qualified}<>" if getattr(ctype, "written", "").endswith("<>") else qualified


def _template_note(decl: Any, scope: tuple[str, ...], local: set[str]) -> dict[str, Any]:
    """Build the manifest note for one primary class template declaration."""
    from ..pycxx.typeids import spelled

    bases = [spelled(base.ctype, {}) or base.ctype.name for base in decl.bases]
    name = "::".join((*(scope or decl.namespace), decl.name))
    defaults = [_qualify_default(d, scope, local) for d in getattr(decl, "defaults", ())]
    note: dict[str, Any] = {"template": name, "parameters": decl.template, "bases": bases}
    if any(defaults):
        note["defaults"] = defaults
    return note


def _templates(declarations: list[Any], scope: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """Keep base spellings and default parameters before PyCXX instantiates templates."""
    from ..pycxx.nodes import ClassDecl, Namespace

    local = {d.name for d in declarations if isinstance(d, ClassDecl)}
    notes: list[dict[str, Any]] = []
    for decl in declarations:
        if isinstance(decl, Namespace):
            next_scope = (*scope, decl.name) if decl.name else scope
            notes.extend(_templates(decl.body, next_scope))
        elif isinstance(decl, ClassDecl) and decl.template and decl.specialises is None:
            notes.append(_template_note(decl, scope, local))
    return notes


def _noted(notes: Any) -> None:
    """Note the enumerations a translation declared, which a cached one declared earlier.

    The title of an enumeration a line or a macro declares is empty, where a dictionary's is
    the name of the namespace that declares it.
    """
    from ..pyroot.core.reflection import CLASS_TEMPLATE_DEFAULTS, CLASS_TEMPLATES, SELECTIONS
    from ..pyroot.core.troot import note_enum
    from .library.translate import EnumNote

    found = notes or {}
    for stored in found.get("rules", ()):
        SELECTIONS[stored["name"]] = stored["keep"], stored["defaults"]
    for stored in found.get("templates", ()):
        CLASS_TEMPLATES[stored["template"]] = stored["parameters"], stored["bases"]
        if "defaults" in stored:
            CLASS_TEMPLATE_DEFAULTS[stored["template"]] = stored["defaults"]
    for stored in found.get("enums", ()):
        note = EnumNote.of_stored(stored)
        note_enum(note.qualified, note.items, "", note.underlying, note.scoped)


def _data(obj: str, args: list[str]) -> str:
    """``s.Data()`` of a string: the string, which is what a ``TString``'s holds."""
    return obj


#: ROOT's constants that a macro includes rather than declares, and whose number it needs:
#: ``inline constexpr`` variables of a header that an angle include brings and a translation
#: does not read. ``kTestFutureColumnType`` is ``static_cast<ENTupleColumnType>(
#: numeric_limits<underlying_type_t<ENTupleColumnType>>::max() - 1)`` - an enumerator no
#: ROOT class assigns, a value beyond every real column type.
LIBRARY_CONSTANTS: dict[str, int] = {
    "ROOT::Internal::kTestFutureColumnType": 2**31 - 2,
}


def _discarded(ctype: str) -> str | None:
    """The method that ends a temporary of ``ctype``, for a class whose value does something
    at the ``;`` that destroys it: a result nobody read throws over the error it carries."""
    return "_destruct" if ctype == "ROOT::RResult" else None


def _library_constant(name: str) -> int | None:
    """The number ROOT gives a constant a macro never sees declared: an enumerator of an
    enumeration ROOT's headers define and a macro includes by angle bracket, which a
    translation does not read - ``ROOT::ENTupleColumnType::kUnknown``, the number ROOT's
    ``RColumnElement<bool>`` specialisation is keyed by.

    The runtime names those enumerations, so their items' numbers are the ones C++ would
    give and the translation's keys agree with the objects it runs against.
    """
    if name in LIBRARY_CONSTANTS:
        return LIBRARY_CONSTANTS[name]
    parts = name.split("::")
    if len(parts) < 2:
        return None
    try:
        owner = getattr(HOST, parts[-2])
        value = getattr(owner, parts[-1])
    except AttributeError:
        return None
    return value if isinstance(value, int) else None


#: ROOT's dialect of C++.
def _session() -> Any:
    """The ROOT dialect active for a translated program's run, not only for its writing.

    An overload's candidates are ranked when the program runs, and a string class's
    fit to a ``const char *`` parameter is the dialect's own promise - ``TString`` converts
    as C++ converts it - so the dialect a program was translated in stays the one its
    calls are dispatched in, past the translation that would otherwise end with it.
    """
    return using(ROOT)


ROOT = Dialect(
    name="root",
    translator="xrdroot.pycint",
    typedefs=TYPEDEFS,
    pointer_typedefs=POINTER_TYPEDEFS,
    class_pattern=CLASS,
    typedef_pattern=TYPEDEF,
    type_namespaces=TYPE_NAMESPACES,
    templates=TEMPLATES,
    has_header=_has_header,
    literal_suffixes=frozenset({"_normal", "_px", "_user"}),
    predefined=PREDEFINED,
    preludes=dict.fromkeys(TEST_HEADERS, TESTS),
    out_of_scope=OUT_OF_SCOPE,
    host="ROOT",
    host_namespace="ROOT",
    runtime="xrdroot.pycint.runtime",
    runtime_names=frozenset(RUNTIME_NAMES),
    host_object=HOST,
    constants={"kTRUE": "True", "kFALSE": "False", "kNPOS": "npos"},
    library_constant=_library_constant,
    functions={
        "R__ASSERT": "cassert",
        # The C library's <cstdlib> pair, whose unqualified spellings the ROOT
        # host answers in std: the division helper the runtime itself keeps is
        # not what a program's ``div(17, 5)`` asks for.
        "labs": "ROOT.std.labs",
        "llabs": "ROOT.std.llabs",
        "div": "ROOT.std.div",
        "ldiv": "ROOT.std.ldiv",
        "lldiv": "ROOT.std.lldiv",
    },
    # SOFIE's code calls it on a vector of the namespace's own structures.
    associated={
        "OrganizeMemory": "TMVA::Experimental::SOFIE::OrganizeMemory",
        "RColumnElementBase": "ROOT::Internal::RColumnElementBase",
        "RColumnElement": "ROOT::Internal::RColumnElement",
        "RPageSink": "ROOT::Internal::RPageSink",
        "RPageSource": "ROOT::Internal::RPageSource",
        "RByteSwap": "ROOT::Internal::RByteSwap",
    },
    member_pattern=re.compile(r"^f[A-Z]\w*$"),
    # ``TObject``'s, which say whose message it is - ``Info in <MySelector::Begin>`` - where
    # the functions of the same names in ``TError.h`` say what they are given.
    member_functions=frozenset({"Info", "Warning", "Error"}),
    member_types=lambda name, args: _container_members(name, args)
    or _rntuple_members(name, args)
    or _dnn_members(name, args)
    or _genvector_members(name, args),
    # ``std::string_view(p, n)`` and ``std::string(p, n)`` are the ``n`` characters at a
    # pointer - a page of bytes read back as text - which the runtime's ``text_of`` takes.
    calls={
        "Format": emit.formatted,
        emit.CLASS_VERSION: emit.class_version,
        "string": emit.text_from_pointer,
        "string_view": emit.text_from_pointer,
        "basic_string": emit.text_from_pointer,
        **dict.fromkeys(emit.KINEMATIC_CALLS, emit.kinematic),
    },
    call_classes=frozenset({"TString"}),
    # ``gInterpreter->ToString(typeName, obj)`` prints a value, which the runtime does.
    member_calls={"ToString": emit.value_printed},
    member_statement=emit.changing,
    out_parameters=OUT_PARAMETERS,
    returns={"Form": CType("char", pointer=1)},
    common_type_calls={
        "DeltaPhi": "auto",
        "DeltaR2": "auto",
        "DeltaR": "auto",
        "InvariantMass": "scalar",
        "InvariantMasses": "vector",
        "InvariantMasses_PxPyPzM": "vector",
    },
    numeric_namespaces={"TMath": (TMATH_INTEGERS, TMATH_OVERLOADED)},
    method_returns=RETURNED,
    right_result_operators=RIGHT_RESULT_OPERATORS,
    template_results={"Take": "RResultPtr<std::vector<T>>", "GetView": "RNTupleView<T>"},
    data_members=DATA_MEMBERS,
    addresses=frozenset({"Calc", "Macro", "ProcessLine", "ProcessLineFast", "ProcessLineSync"}),
    text_methods=TEXT_METHODS,
    field_makers=frozenset({"MakeField"}),
    read_only=READ_ONLY,
    refilling=REFILLING,
    refilled=REFILLED,
    layouts=LAYOUTS,
    extracting_classes=frozenset({"TBuffer", "TBufferFile"}),
    string_classes=frozenset({"TString"}),
    # ``TCut`` is a selection written as text, and C++ builds one from a character array with
    # its own constructor wherever one is wanted - ``TestAddAndSubtract(tree, "x > 1", ...)``.
    # Nothing here infers a class from a ``str``, so the parameter would arrive as the text
    # itself and ``c1 || c2`` would be Python's ``|`` on two strings.
    text_built=frozenset({"TCut"}),
    buffer_methods=frozenset(
        # ``Recv``, ``RecvRaw`` and ``ReadString`` write into the ``char`` array a macro hands
        # them, which is memory to fill rather than text: ``char str[32]`` is a buffer here.
        # ``getline`` is the stream's own writer into one, which the engine's runtime fills.
        {
            "Branch",
            "SetBranchAddress",
            "DecodeNameCycle",
            "Recv",
            "RecvRaw",
            "ReadAt",
            "ReadString",
            "ReadV",
            "getline",
        }
    ),
    buffer_functions=frozenset({"begin", "memset", "memcpy", "copy"}),
    string_methods={"Data": _data},
    guards=frozenset(
        {
            "TFile",
            "TDirectory",
            "TMemFile",
            "FileRaii",
            "ROOT::TestSupport::FileRaii",
            "TH1F",
            "TH1D",
            "TH1I",
            "TH1S",
            "TH1C",
            "TH1L",
            "TH2F",
            "TH2D",
            "TH2I",
            "TH2S",
            "TH2C",
            "TH2L",
            "TH3F",
            "TH3D",
            "TH3I",
            "TH3S",
            "TH3C",
            "TH3L",
            "TProfile",
            "TProfile2D",
            "TProfile3D",
            "TIter",
            "RNTupleWriter",
            "RFieldObject",
            "RRawFile",
            "RRawFileCurl",
            "RRawFileDavix",
            "RRawFileNetXNG",
            "RRawFileUnix",
            "ROOT::Internal::RRawFile",
            "ROOT::Internal::RRawFileCurl",
            "ROOT::Internal::RRawFileDavix",
            "ROOT::Internal::RRawFileNetXNG",
            "ROOT::Internal::RRawFileUnix",
            "ROOT::RResult",  # which throws over an error nobody read as its scope ends
            "RFile",
            "RPageSourceFile",
            "RPageSinkFile",
            "ROOT::Internal::RPageRef",
            "RNTupleParallelWriter",
            "RNTupleFillContext",
            "RNTupleView",
            "RNTupleViewBase",  # whose scope's end lets a field go
            "TServerSocket",
            "TTaskGroup",
            "TThread",
            "ROOT::Experimental::TTaskGroup",
            "TList",
            "THashList",
            "TObjArray",  # which delete what they own
            "ofstream",
            "std::ofstream",
        }
    ),  # TIter deletes the iterator it holds
    value_readers=frozenset(
        {"TTreeReaderValue", "TTreeReaderValueFast", "ROOT::Experimental::TTreeReaderValueFast"}
    ),
    array_readers=frozenset({"TTreeReaderArray"}),
    held_results=frozenset(
        {"RResultPtr", "RDF::RResultPtr", "ROOT::RDF::RResultPtr", "RFieldObject"}
    ),
    assigned_pattern=ASSIGNED,
    new_wrapper="heap_object",
    number_filled=NUMBER_FILLED,
    wrapped_values=re.compile(r"^ROOT::RResult$"),
    discarded=_discarded,
    containers=frozenset({"RVec", *TYPED_VECTORS}),
    typed_containers=TYPED_VECTORS,
    logical_objects=frozenset({"TCut"}),
    vector="RVec",
    vector_swap="std_swap",
    vector_aliases=VECTOR_ALIASES,
    vector_bool="ROOT::RVecB",
    vector_namespaces=frozenset({"ROOT", "ROOT::VecOps", "VecOps"}),
    vector_spellings=frozenset({"RVec", "ROOT::RVec", "ROOT::VecOps::RVec"}),
    undeclared_address=emit.undeclared_address,
    counted_loop=emit.counted_loop,
    range_loop=emit.range_loop,
    while_loop=emit.while_loop,
    do_loop=emit.do_loop,
    spelling=returned.spelling,
    shown=returned.shown,
    status=returned.status,
    loaded=_loaded,
    parsed=_parsed,
    noted=_noted,
    session=_session,
    sources=(Path(__file__).parent,),
)


#: ROOT's dialect as the compiler ACLiC builds a library with sees it: ``__CLING__``, which
#: only Cling and the rootcling that builds a dictionary define, is not defined there, so a
#: header's ``#ifndef __CLING__`` blocks - ``RootClassVersion(MyClass,3)`` - are compiled in
#: and its ``#ifdef __CLING__`` ones are left out, as ROOT leaves them.
LIBRARY = replace(ROOT, name="root-library", predefined=PREDEFINED + "#undef __CLING__\n")


def dialect() -> Any:
    """:data:`ROOT`, for a caller below this package that reaches it through a provider."""
    return ROOT
