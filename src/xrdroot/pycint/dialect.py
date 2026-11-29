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
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

from ..pycxx import gtest_macros
from ..pycxx.ctype import CType
from ..pycxx.dialect import Dialect, Prelude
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
    TCpu TCuda TReference TCpuMatrix TCpuTensor TCpuBuffer TDeepNet TNet ATensor
    TGeneralLayer VGeneralLayer TDenseLayer TBatchNormLayer TConvLayer TMaxPoolLayer
    TReshapeLayer TTensorDataLoader TDataLoader TSGD TAdam TAdagrad TRMSProp TAdadelta
    allocator initializer_list basic_string binary_function unary_function char_traits"""
    .split()
)

#: ROOT's version as Cling reports it, ``ROOT_VERSION(6, 40, 4)``.
ROOT_VERSION = (6 << 16) | (40 << 8) | 4

#: The macros defined before a macro's first line, past the language's and the platform's:
#: Cling's and ROOT's own.
#: ``R__HAS_MATHMORE`` and ``R__HAS_VDT`` are RConfigure.h's for a ROOT built with MathMore
#: and VDT, as the ROOT releases (and the one tutorials are compared against) are: its macros
#: take those branches.
PREDEFINED = f"""
#define __CLING__ 1
#define R__UNIX 1
#define R__LINUX 1
#define R__USE_IMT 1
#define R__HAS_TMVACPU 1
#define R__HAS_MATHMORE 1
#define R__HAS_VDT 1
#define ROOT_VERSION_CODE {ROOT_VERSION}
#define ROOT_VERSION(a, b, c) (((a) << 16) + ((b) << 8) + (c))
#define R__LOAD_LIBRARY(x)
#define R__ADD_INCLUDE_PATH(x)
#define R__ADD_LIBRARY_PATH(x)
#define R__CLASS_VERSION(version) public: static Version_t Class_Version() {{ return version; }}
#define RootClassVersion(Class, version) \
   static auto _R__CLASS_VERSION_ = {emit.CLASS_VERSION}(Class, version);
#define R__CLASS_INFO(name) static TClass *Class() {{ return TClass::GetClass(#name); }} \
   static const char *Class_Name() {{ return #name; }} \
   virtual TClass *IsA() const {{ return TClass::GetClass(#name); }} \
   virtual void Streamer(TBuffer &b) {{ TClass::GetClass(#name)->Streamer(this, b); }}
#define ClassDef(name, version) R__CLASS_VERSION(version) R__CLASS_INFO(name)
#define ClassDefOverride(name, version) R__CLASS_VERSION(version) R__CLASS_INFO(name)
#define ClassDefNV(name, version) R__CLASS_VERSION(version) R__CLASS_INFO(name)
#define ClassDefInline(name, version) R__CLASS_VERSION(version) R__CLASS_INFO(name)
#define ClassDefInlineOverride(name, version) R__CLASS_VERSION(version) R__CLASS_INFO(name)
#define ClassDefInlineNV(name, version) R__CLASS_VERSION(version) R__CLASS_INFO(name)
#define ClassImp(name)
#define ClassImpUnique(name, key)
#define templateClassImp(name)
#define NamespaceImp(name)
#define R__EXTERN extern
#define BIT(n) (1ULL << (n))
#define SETBIT(n, i) ((n) |= BIT(i))
#define CLRBIT(n, i) ((n) &= ~BIT(i))
#define TESTBIT(n, i) ((bool)(((n) & BIT(i)) != 0))
#define _R__UNIQUE_(X) X
#define R__DEPRECATED(maj, min, reason)
#define RQ_OBJECT(name)
#define Q_OBJECT
#define R__CLING_PTRCHECK(on)
#define _QUOTE_(name) #name
"""

#: ``ROOT/TestSupport.hxx``'s macros, past GoogleTest's own: the check of the diagnostics a
#: statement prints, which call ``::testing::internal``'s ``ExpectDiag``.
DIAGNOSTIC_MACROS = r"""
#define ROOT_EXPECT_DIAG(level, e, where, expected, full) \
   ::testing::internal::ExpectDiag([&]() { e; }, level, where, expected, full, __FILE__, __LINE__)
#define ROOT_EXPECT_NODIAG(e) ::testing::internal::ExpectNoDiag([&]() { e; }, __FILE__, __LINE__)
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
)

#: ROOT methods that write through references, by name and number of arguments: which ones.
OUT_PARAMETERS: dict[tuple[str, int], tuple[int, ...]] = {
    ("Rannor", 2): (0, 1),
    ("Sphere", 4): (0, 1, 2),
    ("Circle", 3): (0, 1),
    ("GetRandom2", 2): (0, 1),
    ("GetRandom2", 3): (0, 1),
    ("GetRandom3", 3): (0, 1, 2),
    ("GetRandom3", 4): (0, 1, 2),
    ("GetPoint", 3): (1, 2),
    ("GetPoint", 4): (1, 2, 3),
    ("GetRange", 2): (0, 1),
    ("GetRange", 4): (0, 1, 2, 3),
    ("GetRange", 6): (0, 1, 2, 3, 4, 5),
    ("GetParLimits", 3): (1, 2),
    ("GetParameter", 3): (1, 2),
    ("GetBinXYZ", 4): (1, 2, 3),
    ("GetObject", 2): (1,),
    # ``ranluxpp``'s ``to_ranlux(lcg, ranlux, unsigned &c)`` fills the carry the macro hands
    # it, which is how ``to_lcg(ranlux, c, lcg)`` names the state a residue came from.
    ("to_ranlux", 3): (2,),
    # ``TBufferJSON::FromJSON(T*& obj, json)`` fills the pointer the macro hands it, so the
    # local is a cell - which is what makes ``arr2`` hold the array the JSON described.
    ("FromJSON", 2): (0,),
    # ``ROOT::TMetaUtils::GetCppName(name, text)`` fills the string the macro hands it, which is
    # how ROOT's own unit test reads the name back.
    ("GetCppName", 2): (0,),
    ("DecodeNameCycle", 3): (2,),
    ("DecodeNameCycle", 4): (2,),
    ("HLS2RGB", 6): (3, 4, 5),
    ("RGB2HLS", 6): (3, 4, 5),
    ("HSV2RGB", 6): (3, 4, 5),
    ("RGB2HSV", 6): (3, 4, 5),
    ("GetRGB", 3): (0, 1, 2),
    ("GetHLS", 3): (0, 1, 2),
    ("AbsPixeltoXY", 4): (2, 3),
    ("GetPadPar", 4): (0, 1, 2, 3),
    ("GetMinimumAndMaximum", 2): (0, 1),
    ("mnstat", 6): (0, 1, 2, 3, 4, 5),
    ("GetStats", 4): (0, 1, 2, 3),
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
    ("ShiftToNext", 2): (0,),
    ("GetAngles", 6): (0, 1, 2, 3, 4, 5),
    ("Det", 2): (0, 1),
    ("Determinant", 2): (0, 1),
    ("Solve", 2): (1,),
}


#: TMath's functions that return an integer; the rest of TMath returns a double - but for
#: those overloaded on their arguments, which return what they are given.
TMATH_INTEGERS = frozenset(
    "Nint FloorNint CeilNint BinarySearch LocMin LocMax Even Odd Permute".split()
)
TMATH_OVERLOADED = frozenset("Abs Sign Min Max Hypot".split())

#: What ROOT's decompositions give back by value - matrices and vectors, which ``auto x =
#: y`` then copies, as C++ copies them - by class and method.
#: ROOT's globals and the C++ types they are: ``gROOT`` is a ``TROOT *``, so what it gives
#: back - ``ProcessLine``'s ``long``, ``GetVersion``'s text - is typed as ROOT types it.
GLOBALS = {
    "gROOT": "TROOT*",
    "gApplication": "TApplication*",
    "gDirectory": "TDirectory*",
    "gEnv": "TEnv*",
    "gGeoManager": "TGeoManager*",
    "gInterpreter": "TInterpreter*",
    "gPad": "TVirtualPad*",
    "gRandom": "TRandom*",
    "gStyle": "TStyle*",
    "gSystem": "TSystem*",
    "gVirtualX": "TVirtualX*",
}

#: How cling spells a ``std::string`` - the class it is an alias of, written out. A *value* of
#: that type is printed with it, where a named one is printed ``std::string &``.
BASIC_STRING = "std::basic_string<char, std::char_traits<char>, std::allocator<char> >"

RETURNED = {
    #: The ``std::string`` members that answer the string itself, or a pointer into it: the
    #: members returning ``*this`` hand back a reference, a ``substr`` a value, and ``c_str``
    #: and ``data`` a ``const value_type *``, each spelled as cling prints it.
    **{
        ("std::string", name): BASIC_STRING + " &"
        for name in ("append", "assign", "insert", "erase", "replace")
    },
    ("std::string", "substr"): BASIC_STRING,
    #: ``<regex>``'s two classes: a match's sizes are ``size_t``, its group's text a
    #: ``std::string``, and the searches answer a ``bool`` with the replacement a string.
    **{
        ("smatch", name): "std::string"
        for name in ("str",)
    },
    **{
        ("smatch", name): "unsigned long"
        for name in ("size", "length")
    },
    ("smatch", "operator[]"): "sub_match",
    ("smatch", "position"): "long",
    ("smatch", "prefix"): "sub_match",
    ("smatch", "suffix"): "sub_match",
    ("smatch", "ready"): "bool",
    ("smatch", "empty"): "bool",
    ("sub_match", "str"): "std::string",
    ("sub_match", "length"): "unsigned long",
    ("sub_match", "position"): "long",
    ("sub_match", "compare"): "int",
    ("regex", "mark_count"): "unsigned long",
    ("variant", "index"): "unsigned long",
    ("variant", "valueless_by_exception"): "bool",
    #: ``TString``'s changing members answer ``TString &``: ROOT declares ``ReplaceAll`` that
    #: way, so a line holding one is headed with the reference it is.
    **{
        ("TString", name): "TString &"
        for name in ("ReplaceAll", "Replace", "Insert", "Prepend", "Append", "Remove")
    },
    #: ``TString``'s members that change the string and answer nothing: a line holding one
    #: prints nothing at all, as cling prints nothing for a call of type ``void``.
    **{
        ("TString", name): "void"
        for name in ("ToLower", "ToUpper", "Strip", "Chop", "Resize", "Clear")
    },
    #: The ``std::string`` members that change the string and answer nothing: a line holding
    #: one prints nothing at all, as cling prints nothing for a call of type ``void``.
    **{
        ("std::string", name): "void"
        for name in ("clear", "push_back", "pop_back", "resize", "reserve", "swap",
                     "shrink_to_fit")
    },
    #: The ``std::string`` members that answer a ``size_type`` - which on this platform is an
    #: ``unsigned long``: ``size()``, ``length()``, ``find()`` and the other searches.
    **{
        ("std::string", name): "unsigned long"
        for name in ("size", "length", "capacity", "max_size", "find", "rfind",
                     "find_first_of", "find_last_of", "find_first_not_of",
                     "find_last_not_of")
    },
    **{
        ("std::string", name): f"const {BASIC_STRING}::value_type *"
        for name in ("c_str", "data")
    },
    #: ``gROOT->ProcessLine(line)`` answers ``long``: the value of the line's last expression
    #: or declaration, as cling's ``ProcessLine`` casts it - and a prompt echoes it as one.
    **{("TROOT", "ProcessLine"): "long", ("TROOT", "ProcessLineFast"): "long"},
    #: ``TTree``'s counting members answer a ``Long64_t``, which cling prints ``long long``:
    #: ``GetEntries``, what ``Draw`` selected, and the tree a ``LoadTree`` moved to.
    **{
        ("TTree", name): "long long"
        for name in ("GetEntries", "GetEntriesFast", "GetEntriesFriend", "Draw",
                     "GetSelectedRows", "LoadTree")
    },
    #: ``TRandom``'s counting draws answer ROOT's own integers, each written out as cling prints
    #: it: ``Integer`` a ``UInt_t``, ``Poisson`` a ``ULong64_t`` and ``Binomial`` an ``Int_t``.
    **{
        (kind, name): spelled
        for kind in ("TRandom", "TRandom3")
        for name, spelled in (
            ("Integer", "unsigned int"),
            ("Poisson", "unsigned long long"),
            ("Binomial", "int"),
            ("PoissonD", "double"),
        )
    },
    **{("TDecompQRH", name): "TMatrixD" for name in ("GetOrthogonalMatrix", "GetQ", "GetR")},
    **{("TDecompQRH", name): "TVectorD" for name in ("GetUp", "GetW")},
    **{("TDecompSVD", name): "TMatrixD" for name in ("GetU", "GetV", "Invert")},
    ("TDecompSVD", "GetSig"): "TVectorD",
    **{("TDecompLU", name): "TMatrixD" for name in ("GetLU", "Invert")},
    ("TDecompChol", "GetU"): "TMatrixD",
    **{(kind, "str"): "std::string" for kind in ("HijackMessageStream",
                                                  "RooHelpers::HijackMessageStream")},
    **{(kind, "Invert"): "TMatrixDSym" for kind in ("TDecompChol", "TDecompBK")},
    **{("RNTupleWriter", name): "RNTupleWriter" for name in ("Recreate", "Append")},
    #: Where a base class's part of an object starts, in bytes - so ``((char*)obj) + offset`` is
    #: the base's address, which is how roottest's ``datamodelevolution`` generator walks a
    #: class's bases. Without the type the sum reads as a string concatenation.
    ("TClass", "GetBaseClassOffset"): "Int_t",
    #: The same for a member of a class a macro declares: ``*(int *)(((char *)obj) +
    #: member->GetOffset()) = v`` is how roottest's ``datamodelevolution`` fills one, and a sum of
    #: no known type reads as a string concatenation there too.
    ("TDataMember", "GetOffset"): "Int_t",
    #: A member's own type, which a filler switches on: ``member->GetDataType()->GetType()``, and
    #: ``GetDataType`` is null for a member that is no basic type.
    ("TDataMember", "GetDataType"): "TDataType*",
    ("TDataMember", "GetTrueTypeName"): "const char*",
    #: A graph's points and bars are pointers into storage the graph owns, so a program hands one
    #: to an algorithm: ``std::is_sorted(graph.GetX(), graph.GetX() + n)`` is a range of the
    #: points, and every kind of bar the family has answers with its own array.
    **{(kind, name): "Double_t*"
       for kind in ("TGraph", "TGraphErrors", "TGraphAsymmErrors", "TGraphBentErrors",
                    "TGraphMultiErrors")
       for name in ("GetX", "GetY", "GetEX", "GetEY", "GetEXlow", "GetEXhigh", "GetEYlow",
                    "GetEYhigh", "GetEXlowd", "GetEXhighd", "GetEYlowd", "GetEYhighd")},
}

#: ROOT's getters, whose call leaves the object as it was: a loop bound using them is fixed.
READ_ONLY = frozenset(
    """GetN GetNbinsX GetNbinsY GetNbinsZ GetEntries GetEntriesFast GetSize GetLast GetNpar
    GetNdim GetNrows GetNcols GetNoElements GetXmin GetXmax GetBinContent GetNumberOfPoints
    GetListOfKeys numEntries getSize GetNumberOfBins GetNofBins""".split()
)

#: What a view of part of a matrix is called after: ``TMatrixDRow``, ``TMatrixTDiag<double>``.
VIEWS = ("Row", "Column", "Diag", "Sub", "Flat", "Row_const", "Column_const", "Diag_const")

#: ROOT's classes a variable of is set by ``=`` in place: a matrix's view, which ``view =
#: value`` writes through, and those whose ``operator=`` takes a number or a label rather than
#: making the object anew - ``RooRealVar x(...); x = 3;`` (rf402) - and a ``TRef``, whose
#: ``operator=`` writes into the reference, so the action numbered in its bits survives
#: ``fReference = obj`` (roottest/root/io/references/actions).
ASSIGNED = re.compile(
    rf"^(?:TRef|TMatrix.*(?:{'|'.join(VIEWS)})|TMatrix[DFS](?:Sym)?|RooRealVar|RooCategory)$",
    re.S,
)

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


def _deep_net_members(args: list[CType]) -> dict[str, CType]:
    """``TDeepNet<Architecture_t, Layer_t>``'s aliases: its architecture's, and its layers'."""
    architecture = args[0] if args and isinstance(args[0], CType) else CType("TCpu")
    layer = args[1] if len(args) > 1 else CType("VGeneralLayer", args=[architecture])
    return {
        **(_dnn_members(architecture.name, list(architecture.args)) or {}),
        "Architecture_t": architecture,
        "Layer_t": layer,
    }


#: ROOT's matrices, whose ``m = 1.0`` sets every element: ``operator=(const TElement &)``.
NUMBER_FILLED = frozenset({"TMatrixT", "TMatrixTSym", "TMatrixTSparse", "TMatrixD", "TMatrixF"})

#: ``ROOT::RVecF`` and its kind: ``RVec``s whose element type their name gives.
TYPED_VECTORS = frozenset(
    f"RVec{kind}" for kind in ("B", "C", "D", "F", "I", "L", "LL", "U", "UL", "ULL")
)

#: ROOT's numeric aliases identify the same RVec specializations as their template spellings.
VECTOR_ALIASES = {"RVecC": "char", "RVecD": "double", "RVecF": "float", "RVecI": "int",
                  "RVecL": "long", "RVecLL": "long long", "RVecU": "unsigned int",
                  "RVecUL": "unsigned long", "RVecULL": "unsigned long long"}  # fmt: skip


@contextmanager
def _session() -> Iterator[None]:
    """A macro runs as cling runs it: compiled RooFit code streams a null pointer as ``0``."""
    from ..roofit.printing import NULL_POINTER

    before, NULL_POINTER[0] = NULL_POINTER[0], "0"
    try:
        yield
    finally:
        NULL_POINTER[0] = before


def _loaded(module: dict[str, Any], made: Any) -> None:
    """A macro's names from a header a loaded library was built from are the library's."""
    from .library.loading import rebind

    rebind(module, made)


def _parsed(unit: Any) -> list[dict[str, Any]]:
    """The enumerations a program declares, as the interpreter knows them once it has read it.

    ROOT's interpreter declares an enumeration as it parses the declaration, so a line
    looking one up - ``TEnum::GetEnum("a::b::en")`` - finds it whether or not the line that
    declares it has run yet. The notes are stored with the translation, so that a run from
    the cache - which parses nothing - tells the interpreter the same as the run that
    translated it.
    """
    from .library.translate import enums_of

    return [note.as_stored() for note in enums_of(unit)]


def _noted(notes: Any) -> None:
    """Note the enumerations a translation declared, which a cached one declared earlier.

    The title of an enumeration a line or a macro declares is empty, where a dictionary's is
    the name of the namespace that declares it.
    """
    from ..pyroot.core.troot import note_enum
    from .library.translate import EnumNote

    for stored in notes or ():
        note = EnumNote.of_stored(stored)
        note_enum(note.qualified, note.items, "", note.underlying, note.scoped)


def _data(obj: str, args: list[str]) -> str:
    """``s.Data()`` of a string: the string, which is what a ``TString``'s holds."""
    return obj


#: ROOT's dialect of C++.
ROOT = Dialect(
    name="root",
    translator="xrdroot.pycint",
    typedefs=TYPEDEFS,
    pointer_typedefs=POINTER_TYPEDEFS,
    class_pattern=CLASS,
    typedef_pattern=TYPEDEF,
    type_namespaces=TYPE_NAMESPACES,
    templates=TEMPLATES,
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
    functions={"R__ASSERT": "cassert"},
    member_pattern=re.compile(r"^f[A-Z]\w*$"),
    member_types=_dnn_members,
    calls={"Format": emit.formatted, emit.CLASS_VERSION: emit.class_version},
    call_classes=frozenset({"TString"}),
    member_statement=emit.changing,
    out_parameters=OUT_PARAMETERS,
    returns={"Form": CType("char", pointer=1)},
    numeric_namespaces={"TMath": (TMATH_INTEGERS, TMATH_OVERLOADED)},
    method_returns=RETURNED,
    globals=GLOBALS,
    field_makers=frozenset({"MakeField"}),
    read_only=READ_ONLY,
    layouts=LAYOUTS,
    string_classes=frozenset({"TString"}),
    buffer_methods=frozenset({"Branch", "SetBranchAddress", "DecodeNameCycle"}),
    #: ``memset`` and ``memcpy`` are the translator's own calls (see ``emit_calls._memory``):
    #: a buffer the dialect marked would be handed over as a ``CharBuffer``, not as the array
    #: or the text the write belongs to.
    buffer_functions=frozenset(),
    string_methods={"Data": _data},
    guards=frozenset({"TFile", "TMemFile", "FileRaii", "ROOT::TestSupport::FileRaii",
                     "TIter", "RNTupleWriter",
                     "TServerSocket",
                     "ofstream", "std::ofstream"}),  # TIter deletes the iterator it holds
    value_readers=frozenset({"TTreeReaderValue"}),
    array_readers=frozenset({"TTreeReaderArray"}),
    held_results=frozenset({"RResultPtr", "RDF::RResultPtr", "ROOT::RDF::RResultPtr"}),
    assigned_pattern=ASSIGNED,
    number_filled=NUMBER_FILLED,
    containers=frozenset({"RVec", *TYPED_VECTORS}),
    typed_containers=TYPED_VECTORS,
    vector="RVec",
    vector_aliases=VECTOR_ALIASES,
    vector_bool="ROOT::RVecB",
    vector_namespaces=frozenset({"ROOT", "ROOT::VecOps", "VecOps"}),
    vector_spellings=frozenset({"RVec", "ROOT::RVec", "ROOT::VecOps::RVec"}),
    counted_loop=emit.counted_loop,
    range_loop=emit.range_loop,
    spelling=returned.spelling,
    shown=returned.shown,
    status=returned.status,
    session=_session,
    loaded=_loaded,
    parsed=_parsed,
    noted=_noted,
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
