"""Branches of the objects of ROOT's own classes: ``TTree::Branch("p", &vector3)``.

ROOT asks one question of the class, whether it has a ``Streamer`` of its own
(``TClass::HasCustomStreamerMember``). One that has - a ``TVector3``, a
``TGraph``, a ``TList`` - is never split: each entry is the object as its
streamer writes it, which at split level 0 a ``TBranchObject`` keeps behind
the name of its class and above that a ``TBranchElement`` keeps alone. One
that has none - a ``TNamed``, a ``TCut``, a ``TRotation`` - is streamed by its
description, so it is split into a branch per member, and at split level 0
written as those members with no length or version round them.

What an object writes as is what its key in a file holds, so any class this
writer puts in a file it puts in a branch.
"""

from __future__ import annotations

from typing import Any

from ...errors import UnsupportedFeatureError
from ...wbranch import Spec, Whole
from ...wdeclared import Catalogue
from ...wdobjects import Instance, write_value
from ...winfo import INFOS
from ...wobjects import named
from ...writer import WBuffer
from ..core.messages import message
from .objects import RECORD_HEAD, Kind, MacroSplit, WholeKind

__all__ = ["root_kind"]

#: The classes with a ``Streamer`` of their own, as ROOT 6.40.04's dictionaries answer
#: ``TClass::HasCustomStreamerMember``. A template's arguments have no space between them.
STREAMS_ITSELF = frozenset(
    """
    TArrayC TArrayD TArrayF TArrayI TArrayL TArrayL64 TArrayS TAttAxis TAttPad TAxis TBox
    TBranch TBranchElement TBranchObject TCTUB TCanvas TClonesArray TCollection TDatime
    TEllipse TEntryList TEventList TF1 TF2 TF3 TFormula TGaxis TGeoArb8 TGeoManager
    TGeoPatternCylPhi TGeoPcon TGeoTessellated TGeoVolume TGeoVoxelFinder TGeometry TGraph
    TGraph2D TGraph2DAsymmErrors TGraph2DErrors TGraphAsymmErrors TGraphErrors TH1 TH2 TH2C
    TH2D TH2F TH2S TH3 TH3C TH3D TH3F TH3S THashList TLeaf TLeafObject TLine TList
    TLorentzVector TMap TMarker TMarker3DBox TMatrixT<double> TMatrixT<float>
    TMatrixTBase<double> TMatrixTBase<float> TMatrixTSparse<double> TMatrixTSym<double>
    TMatrixTSym<float> TNode TNtuple TNtupleD TObjArray TObject TPCON TPad TParticle TPave
    TPaveStats TPaveText TPolyLine TPolyLine3D TPolyMarker TPolyMarker3D TProfile TProfile2D
    TRandom3 TRef TRefArray TRefTable TRotMatrix TSPHE TSeqCollection TShape TSpline TSpline3
    TSpline5 TString TTUBE TText TTree TVector2 TVector3 TVectorT<double> TVectorT<float>
    TVirtualPad
    """.split()
)
#: Those of them that are no ``TObject``, which no ``TBranchObject`` is made for at level 0.
NO_TOBJECT = frozenset(
    """
    TArrayC TArrayD TArrayF TArrayI TArrayL TArrayL64 TArrayS TAttAxis TAttPad TDatime TString
    """.split()
)
#: The histograms streamed by description that stand on one that is not - a ``TH1F`` on its
#: ``TH1`` - and so are no more split than it is.
KEPT_WHOLE = ("TH1C", "TH1D", "TH1F", "TH1I", "TH1S", "TH2I", "TH3I")
#: The classes no key here is written of, whose getters give every member ROOT's description
#: names: each was held to ROOT's own bytes. One whose getters do not would be written wrong.
BY_GETTERS = ("TAxis", "TCut", "TVector2")
#: The split level ``Branch`` takes unless told: one ROOT lowers without a word.
DEFAULT_SPLIT = 99


def _payload_of(obj: Any) -> tuple[str, bytes, tuple[str, ...]]:
    """The class ``obj`` writes as, its bytes, and the classes those need described: as its
    key in a file does, or - one of :data:`BY_GETTERS` - as a member of another object does."""
    from ...writer import _payload
    from ..core.declared import current_writer
    from ..core.records import recorded

    try:
        return _payload(recorded(obj, current_writer()))
    except UnsupportedFeatureError:
        classname = str(obj.ClassName())
        if classname not in BY_GETTERS:
            raise
    buf, catalogue = WBuffer(), Catalogue({})
    write_value(buf, classname, _instance(obj).members, catalogue)
    return classname, bytes(buf.data), tuple(catalogue.used)


class RootWhole(WholeKind):
    """An object of one of ROOT's classes, each entry what its key in a file would hold."""

    def __init__(self, classname: str, used: tuple[str, ...], split: int) -> None:
        self._classname, self._used = classname, used
        self._own = classname in STREAMS_ITSELF
        #: A ``TBranchObject``, whose entries name their class: ROOT's choice at split level 0
        #: for a ``TObject`` that streams itself, and below that for any class.
        self._names = split < (1 if self._own and classname not in NO_TOBJECT else 0)

    def spec(self, obj: Any, split: int, bufsize: int | None) -> Spec:
        if split > 0 and split != DEFAULT_SPLIT:
            message("Warning", "TTree::Bronch", "%s cannot be split, resetting splitlevel to 0",
                    self._classname)  # fmt: skip
        return Whole(self._classname, custom=self._own, object=self._names, holds=self._used,
                     split=0, basket_size=bufsize)  # fmt: skip

    def entry(self, obj: Any) -> bytes:
        classname, payload, _used = _payload_of(obj)
        if self._names:
            return named(classname, payload)
        return payload if self._own else payload[RECORD_HEAD:]


class RootSplit(MacroSplit):
    """An object of one of ROOT's classes that has no streamer of its own, split by member."""

    def instance(self, obj: Any, writer: Any = None) -> Instance:
        return _instance(obj)


def _instance(obj: Any) -> Instance:
    """``obj`` as its class's members: those its record in a file has, where it has one."""
    from ...writer import Record
    from ..core.declared import current_writer, root_row
    from ..core.records import recorded

    classname, record = str(obj.ClassName()), recorded(obj, current_writer())
    if isinstance(record, Record) and isinstance(record.members, dict):
        return Instance(classname, record.members)
    return Instance(classname, root_row(obj, classname))


def _split(name: str, obj: Any, split: int, bufsize: int | None) -> RootSplit | None:
    """The kind splitting ``obj``, or ``None`` for one holding something not split here."""
    from ...wsplit import SplitDeclared, unrolled
    from .objects import process_index

    made, catalogue = _instance(obj), Catalogue({})
    checksum, version, _elements = INFOS[made.classname]
    try:
        nodes = unrolled(catalogue, made, name, split)
        kind = RootSplit(SplitDeclared(
            made.classname, checksum, version, nodes, catalogue, (), (made.classname,),
            process_index, split=split, basket_size=bufsize,
        ))  # fmt: skip
        kind.entry(obj)  # one entry written aside, which meets every member
    except UnsupportedFeatureError:
        return None
    kind.placed.clear()
    return kind


def root_kind(name: str, obj: Any, split: int, bufsize: int | None) -> Kind | None:
    """How a branch holds ``obj``, or ``None`` when it is of no class a file can be given."""
    if not hasattr(obj, "GetUniqueID"):  # a ``std::array``, a number: no object of ROOT's
        return None
    try:
        classname, _payload, used = _payload_of(obj)
    except UnsupportedFeatureError:
        return None
    if classname not in INFOS:
        return None
    whole = classname in STREAMS_ITSELF or classname in KEPT_WHOLE
    if split > 0 and (classname == "TObject" or not whole):
        made = _split(name, obj, split, bufsize)
        if made is not None:
            return made
    return RootWhole(classname, used, split)
