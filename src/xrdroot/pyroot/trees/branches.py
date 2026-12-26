"""``TBranch`` and ``TLeaf``: a tree's columns, by ROOT's names for them.

A branch and its leaves are views onto the tree they belong to: a leaf's
``GetValue`` is the value of the entry the tree last read, and a branch's
``GetEntry`` reads that one branch of an entry into its address. What each
is - name, title, type, length - comes from :mod:`.layout`, the same for a
tree being filled as for one read from a file.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any, ClassVar, cast

import numpy as np

from ...compression import CODES
from ...tree import BasketIOFeatures
from ..core.hooks import update_pad
from ..core.messages import Error
from ..core.references import IS_REFERENCED, NUMBER_MASK
from ..core.strings import TString
from ._base import ListOf, _BackRef, _TObjectLike
from .layout import BranchInfo, LeafInfo
from .store import OBJECT

if TYPE_CHECKING:  # pragma: no cover - for the type checker, not for running
    from .reading import _Reading as TTree

__all__ = ["TBranch", "TBranchRef", "TLeaf", "TRefTable"]

#: What ``TBranch.GetFile`` answers until the file a branch was named is opened: not ``None``,
#: which is a branch whose baskets were told to go nowhere.
_NOBODY: Any = object()

#: ``RCompressionSetting::EDefaults::kUseCompiledDefault``: what a branch is set to
#: when ``SetCompressionSettings`` is given nothing - zlib at level 1.
DEFAULT_COMPRESSION = 101


#: Byte width of scalar ROOT leaf types, returned by :meth:`TLeaf.GetLenType`.
_TYPE_BYTES: dict[str, int] = {
    "Bool_t": 1, "Char_t": 1, "UChar_t": 1, "char": 1, "unsigned char": 1, "bool": 1,
    "Short_t": 2, "UShort_t": 2, "short": 2, "unsigned short": 2,
    "Int_t": 4, "UInt_t": 4, "Float_t": 4, "Float16_t": 4, "int": 4, "unsigned int": 4, "float": 4,
    "Long64_t": 8, "ULong64_t": 8, "Double_t": 8, "Double32_t": 8, "Long_t": 8, "ULong_t": 8,
    "long": 8, "double": 8, "long long": 8,
}


class TLeaf(_TObjectLike):
    """``TLeaf``: one leaf of a branch, and its value in the entry last read."""

    _classname = "TLeaf"
    _tree: _BackRef[TTree] = _BackRef("tree")
    _branch: _BackRef[TBranch | None] = _BackRef("branch")

    def __init__(self, tree: TTree, info: LeafInfo, branch: TBranch | None = None) -> None:
        super().__init__(info.name, info.title)
        self._tree = tree
        self._info = info
        self._branch = branch
        self._classname = info.classname

    def __repr__(self) -> str:
        return f"<{self._classname} {self._name!r} of {self._info.typename}>"

    def GetTypeName(self) -> str:
        return self._info.typename

    def GetFullName(self) -> TString:
        """``GetFullName``: the leaf's name with its branch's whole path, as ROOT joins the two.

        A leaf of a leaf list is ``branch.leaf``, and a branch whose own name already ends in
        a dot - one ``Branch("arrdot.", &arr)`` makes - takes the leaf's name straight after
        it, no dot doubled. A leaf of an object is named after the branch it stands for, so
        ROOT answers the branch's path alone - ``i.x`` for the ``x`` member of the object
        branch ``i``, whose own short name is ``x`` too; a collection's one leaf is its
        count, named after the branch with an underscore - ``vec_`` in the branch ``vec`` -
        which is ``TLeafElement::GetFullName``'s answer for a branch of ``fType`` 3 or 4.

        It is a ``TString`` and not a ``str`` because ROOT's header declares one: a macro
        prints ``leaf->GetFullName().Data()``.
        """
        path = self._path()
        own = path.rpartition(".")[2] or path
        if self._info.vector or self._info.name in (f"{path}_", f"{own}_"):
            return TString(f"{path.rstrip('.')}_")  # the leaf of the count
        if self._classname == "TLeafElement":
            return TString(path)
        if path.endswith("."):
            return TString(path + self.GetName())
        return TString(f"{path}.{self.GetName()}")

    def _path(self) -> str:
        """The whole path of the branch this leaf belongs to, which is the branch's own name
        for a leaf read on its own."""
        branch = self.GetBranch()
        return str(branch.GetFullName()) if branch is not None else self._info.branch

    def GetBranch(self) -> TBranch | None:
        """The branch the leaf belongs to: the one it was listed under, or the tree's own of
        that name - a member's short name alone finds another branch where one exists."""
        if self._branch is not None:
            return self._branch
        return cast("TBranch | None", self._tree._branch_of_leaf(self._info))

    def IsFolder(self) -> bool:
        return False

    def Browse(self, b: Any = None) -> None:
        """``TLeaf::Browse``: the leaf drawn from its tree, named as ``TTree::Draw`` finds it.

        A leaf whose name is not its branch's - one of several, or a member - is drawn
        as ``branch.leaf``; a leaf alone on a branch of its own name, by its name.
        """
        branch = self.GetBranch()
        name = self.GetName()
        if "." not in name and branch is not None and (
            len(branch.GetListOfLeaves()) > 1 or branch.GetName() != name
        ):
            name = f"{branch.GetName().rstrip('.')}.{name}"
        player: Any = self._tree  # TTree::Draw takes a tree's arguments, not TObject's
        player.Draw(name, "", b.GetDrawOption() if b is not None else "")
        update_pad()

    def GetLeafCount(self) -> TLeaf | None:
        """The leaf counting this one's values, or ``None`` when it counts itself."""
        counter = self._info.counter
        return None if counter is None else self._tree.GetLeaf(counter)

    def GetLeafCounter(self, countval: Any = None) -> TLeaf | None:
        """``GetLeafCounter(countval)``: what counts this leaf, and how many values it holds.

        ``countval`` is the C++ ``Int_t&`` of ROOT's signature, which is told the number of
        values one entry holds - the fixed size the leaf's brackets give, or one for a leaf
        another one counts - and the answer is that other leaf, or ``None``. ROOT reads the
        title up to its type letter and looks for the leaf named in the first bracket of it,
        in the branch and then in the tree; a bracket holding a number is the size itself, and
        one that is neither names a count this tree cannot find, which ROOT answers ``-1`` for.
        """
        title = str(self._info.title)
        head = title.split("/")[0]
        _told(countval, 1)
        beg = head.find("[")
        if beg < 0:  # a leaf of one value, or of none: nothing brackets it
            return None
        found = _bracketed(head[beg + 1 :])
        if found is None:  # a bracket with no end: ROOT answers -1 and no leaf
            _told(countval, -1)
            return None
        token, rest = found
        leaf = self._counter_named(token)
        if leaf is not None:
            _told(countval, _sizes(rest))
            return leaf
        if not token.isdigit():  # a name no leaf of this tree has
            _told(countval, -1)
            return None
        _told(countval, int(token) * _sizes(rest))
        return None

    def _counter_named(self, token: str) -> TLeaf | None:
        """The leaf named ``token`` - in this leaf's branch first, then in its tree, and by
        the name with the rest of this leaf's dotted path, as ROOT looks for one."""
        branch = self.GetBranch()
        found = branch.GetLeaf(token) if branch is not None else None
        if found is not None:
            return found
        found = self._tree.GetLeaf(token)
        if found is not None:
            return found
        if "." in self.GetName():
            return self._tree.GetLeaf(f"{self.GetName().rpartition('.')[0]}.{token}")
        return self._tree.FindLeaf(token)

    def GetLenStatic(self) -> int:
        return self._info.size

    def GetLenType(self) -> int:
        """``GetLenType``: byte width of one scalar element of this leaf's type."""
        return _TYPE_BYTES.get(self._info.typename, 0)

    def IsUnsigned(self) -> bool:
        return self._info.typename.startswith("U")

    def _current(self) -> Any:
        return self._tree._current(self._info.column)

    def GetLen(self) -> int:
        """How many values this leaf holds in the entry last read."""
        value = self._current()
        if self._info.text:
            return 1
        return int(np.size(value)) if value is not None else self._info.size

    GetNdata = GetLen

    def GetValue(self, index: int = 0) -> float:
        """Value ``index`` of the entry last read, as a number: zero before any is read."""
        value = self._current()
        if value is None:
            return 0.0
        if self._info.text:
            return float(len(str(value)))
        flat = np.asarray(value).reshape(-1)
        return float(flat[index]) if index < len(flat) else 0.0

    def GetValueLong64(self, index: int = 0) -> int:
        return int(self.GetValue(index))

    def GetValuePointer(self) -> Any:
        """What the entry last read holds for this leaf, as ROOT's buffer would."""
        return self._current()

    def SetAddress(self, address: Any) -> None:
        """``SetAddress``: point this leaf at the caller's own variable, which a read fills.

        A leaf list hands one struct to the branch's ``Branch`` and a macro then re-points
        single leaves at its members - ``leaf->SetAddress(&jets.et)`` - so a leaf's own
        address, not only its branch's, is where its values are. Here that address is bound
        on the tree by the leaf's column, which is the name its values are read by, so an
        entry read fills the caller's object in place as ROOT's does.
        """
        if address is not None:  # ROOT's own null address detaches nothing this tree fills
            self._tree.SetBranchAddress(self._info.column, address)

    def GetMaximum(self) -> Any:
        """``GetMaximum()``: maximum numeric value stored in this leaf across all entries."""
        backing = self._tree._backing()
        arr = np.asarray(backing[self._info.column].array())
        return arr.max().item() if arr.size else 0

    def GetMinimum(self) -> Any:
        """``GetMinimum()``: minimum numeric value stored in this leaf across all entries."""
        backing = self._tree._backing()
        arr = np.asarray(backing[self._info.column].array())
        return arr.min().item() if arr.size else 0


def _told(countval: Any, value: int) -> None:
    """Tell the ``Int_t&`` of ``GetLeafCounter`` what it is to hold, when one was given."""
    if countval is not None:
        from ..core.refs import store

        store(countval, int(value))


def _bracketed(text: str) -> tuple[str, str] | None:
    """The first bracket's inside, and whatever brackets follow it, of a leaf's title."""
    end = text.find("]")
    return None if end < 0 else (text[:end], text[end + 1 :])


def _sizes(rest: str) -> int:
    """The product of the numbered brackets in ``rest``, which is one less than 1 when none."""
    size = 1
    for part in re.findall(r"\[([^\[\]]+)\]", rest):
        if part.strip().isdigit():
            size *= int(part)
    return size


class TBranch(_TObjectLike):
    """``TBranch``: a column of a tree, its leaves, and what its baskets hold."""

    _classname = "TBranch"
    _tree: _BackRef[TTree] = _BackRef("tree")

    def __new__(cls, tree: Any = None, info: Any = None) -> Any:
        """A branch of a class is the ``TBranchElement`` ROOT makes of it, which is what
        ``Class()`` and ``InheritsFrom`` are asked about - a macro writes the style of the
        branch it read, ``eb->InheritsFrom(TBranchElement::Class())``."""
        if cls is TBranch and getattr(info, "classname", "") != "":
            return object.__new__(TBranchElement)
        return object.__new__(cls)

    def __init__(self, tree: TTree, info: BranchInfo) -> None:
        super().__init__(info.name, info.title)
        self._tree = tree
        self._made = info
        if info.classname:
            self._classname = "TBranchElement"
        self._leaves = ListOf(TLeaf(tree, leaf, self) for leaf in info.leaves)
        self._compress: int | None = None
        #: The file its baskets are in, when ``SetFile`` named one: read back from the writer's
        #: own record of it, since ROOT keeps it on the branch and one branch is asked about
        #: through a fresh view here every time.
        self._file_name = info.file_name
        if not self._file_name:
            self._file_name = self._kept_file_name()
        #: The file this branch's baskets are in when it was given one, or opened into by
        #: ``GetFile``: the tree's own file is asked for as the tree moves, which is what ROOT
        #: leaves in ``fDirectory`` for a branch whose ``fFileName`` is empty.
        self._own_file: Any = _NOBODY

    def _kept_file_name(self) -> str:
        """The file name kept for this branch: the writer's record of it, or the view's own.

        A tree being filled keeps one in the writer it writes through, so that every view of a
        branch answers the same; a tree read from a file has no writer, and the branch itself
        keeps the name, as ROOT's ``fFileName`` does.
        """
        store = self._tree._store
        return self._file_name if store is None else store.files.get(self._info.name, "")

    def SetFile(self, file_or_name: Any = "") -> None:
        """``SetFile``: the file this branch's baskets go to - named, or the one it is handed.

        ``SetFile(TFile*)`` gives the branch that directory as its own and empties its file name
        when it is the tree's own file - ``TTree::SetDirectory`` does that to every branch it
        moves; ``SetFile(const char*)`` names a file beside the tree's and leaves the directory
        unset, the file being made when a basket first fills it. The branches under this one
        take the same file, as ROOT's do.
        """
        held = file_or_name.__real__() if hasattr(file_or_name, "__real__") else file_or_name
        getter = getattr(held, "GetName", None)
        if callable(getter):
            self._own_file = held
            self._file_name = "" if held is self._tree.GetCurrentFile() else str(getter())
        elif isinstance(held, str):  # a name beside the tree's, opened when it is first asked for
            self._own_file = _NOBODY
            self._file_name = held
        else:  # ``SetFile(nullptr)``, and an object that names nothing: no file of its own
            self._own_file = None
            self._file_name = ""
        self._diverted()

    def _diverted(self) -> None:
        """Tell the writer which branches put their baskets in a file of their own, if any."""
        store = getattr(self._tree, "_store", None)
        if store is None:
            return
        for each in self._info.walk():
            if self._file_name:
                store.files[each.name] = self._file_name
            else:
                store.files.pop(each.name, None)
        self._tree._changed()

    def GetFile(self, mode: int = 0) -> Any:
        """``GetFile``: the file this branch's baskets are in, or the one they will go to.

        Its own once ``SetFile`` gave it one, the tree's otherwise: a branch the tree made keeps
        the directory the tree was in when it was made, and ``TTree::SetDirectory`` moves both.
        ``mode`` 1 opens the file for writing, which is how ROOT's first basket in a branch of
        its own makes that file appear in ``gROOT``'s list of files. A branch with no file name
        of its own is in the tree's file, wherever the tree has been moved to since.
        """
        named = self.GetFileName()
        if named:
            held = self._own_file
            if held is _NOBODY or held is None:  # not opened yet, or not there when last asked
                held = self._own_file = self._open_own(mode, named)
            return held
        return None if self._own_file is None else self._tree.GetCurrentFile()

    def _open_own(self, mode: int, name: str) -> Any:
        """The branch's own file, found in ``gROOT``'s list of files or opened as ``mode`` says.

        ROOT answers nothing for a name whose file is not there: ``GetFile(0)`` opens it to read,
        ``TFile`` says the file does not exist and the branch has no file.
        """
        from ..core.files import TFile
        from ..core.troot import gROOT

        found = gROOT.GetListOfFiles().FindObject(name)
        if found is not None:
            return found
        opened = TFile(name, "RECREATE" if mode else "READ")
        return None if getattr(opened, "IsZombie", None) and opened.IsZombie() else opened

    def GetFileName(self) -> str:
        """``GetFileName()``: the file of their own the baskets are in, or an empty string.

        Read back through the writer's record of it, so that one branch asked about twice
        answers the same: ROOT keeps the name on the branch, and here a branch is reached
        through a view of it that is made afresh each time.
        """
        return self._info.file_name or self._kept_file_name()

    def GetMakeClass(self) -> int:
        """``GetMakeClass()``: decomposed reading mode flag for this branch."""
        return 0

    @property
    def _info(self) -> BranchInfo:
        """What the branch is now - its baskets once the tree is written, say - which the
        tree knows; as it was made, if the tree no longer has a branch of its path.

        The whole path is what a member branch is looked up by: its short name alone is the
        name of a branch the tree holds in its own right too.
        """
        path = self._made.full_name or self._name
        found = self._tree._branch_at(path)
        return found if found is not None else self._made

    def __repr__(self) -> str:
        return f"<{self._classname} {self._name!r} with {len(self._leaves)} leaves>"

    def GetClassName(self) -> str:
        return self._info.classname

    def GetID(self) -> int:
        """``fID``: which of the streamer elements of the class it was split from this branch
        stands for, and ``-1`` for a branch that stands for none - ``TBranch``'s answer,
        which ``TBranchElement`` overrides with the one its member was given.

        ROOT numbers the elements of a class with its base classes first, so the first member
        of a class deriving from ``TObject`` is 1, its second 2; a macro reads it back by
        index to find the element's own name and type (``fID`` in ``TBranchElement``).
        """
        return self._info.fid

    def GetFullName(self) -> TString:
        """``fFullName``: the whole path the branch is reached by - ``o.fV`` for a member of a
        split object, and ``jets.`` for a branch a macro named with its trailing dot.

        ROOT keeps a short name beside the full one, and for a sub-branch of a split object
        the short name is the member alone (``fV``); every branch hands its whole path to
        ``GetFullName``, which is what a macro prints beside the leaf's own full name
        (``execGetBranch`` prints ``branch full name: p.f``) and what it looks one up by.
        The answer is a ``TString``, which is what ``TBranch.h`` declares and what
        ``execLeafFullName``'s ``GetFullName().Data()`` asks of it.
        """
        return TString(self._info.full_name or self._name)

    def GetClonesName(self) -> str:
        """``fClonesName``: the class of the objects a ``TClonesArray`` branch holds.

        ROOT keeps the name for a ``TClonesArray`` alone and leaves it empty for a
        collection of a ``std::vector`` and for an object split into its members, and
        a macro reads it to make the ``TClonesArray`` it reads the branch into.
        """
        return self._info.clones

    def GetEntries(self) -> int:
        return self._tree.GetEntries()

    def GetListOfLeaves(self) -> ListOf:
        return self._leaves

    def GetListOfBranches(self) -> ListOf:
        """The branches under this one: one per member, for a branch of objects split."""
        return ListOf(TBranch(self._tree, child) for child in self._info.children)

    def IsFolder(self) -> bool:
        """``IsFolder``: a branch of several leaves, or of members, is opened, not drawn."""
        return len(self._leaves) > 1 or bool(self._info.children)

    def Browse(self, b: Any = None) -> None:
        """``TBranch::Browse``: the members or the leaves handed over, or the branch drawn.

        A branch of one leaf is drawn by its name, any ``[n]`` dimension taken off, so
        that the whole array is drawn.
        """
        if self._info.children:
            self.GetListOfBranches().Browse(b)
        elif len(self._leaves) > 1:
            self._leaves.Browse(b)
        else:
            player: Any = self._tree  # TTree::Draw takes a tree's arguments, not TObject's
            player.Draw(self.GetName().split("[")[0], "", b.GetDrawOption() if b else "")
            update_pad()

    def GetSplitLevel(self) -> int:
        return 99 if self._info.children else 0

    def SetAutoDelete(self, autodel: bool = True) -> None:
        """Whether ROOT deletes the object read into at each entry; here it is replaced."""

    def GetLeaf(self, name: str) -> TLeaf | None:
        return self._leaves.FindObject(name)  # type: ignore[no-any-return]

    def GetTree(self) -> TTree:
        return self._tree

    def GetMother(self) -> TBranch:
        return self

    def GetEntry(self, entry: int = 0, getall: int = 0) -> int:
        """Read this branch alone of entry ``entry`` into its address; the bytes come back.

        A chain's branch is that of the file being read, and counts the entries of its tree.
        """
        leaves = [leaf for branch in self._info.walk() for leaf in branch.leaves]
        return self._tree._load(self._tree._in_chain(entry), [leaf.column for leaf in leaves])

    def BackFill(self) -> int:
        """``TBranch::BackFill``: fill this branch's address from the entry it read again.

        ROOT's own loops read an entry and then hand each branch of it to the baskets of the
        cluster it belongs to with ``BackFill``, which answers the bytes it wrote. What a
        branch here has to fill is the entry its tree last read, read into the address it was
        given, and those bytes come back; a branch with no address to read into - one a macro
        only looked at - fills nothing and answers 0, as does one whose tree has read none.
        """
        entry = int(self._tree.GetReadEntry())
        if entry < 0 or self.GetAddress() is None:
            return 0
        return self.GetEntry(entry)

    def SetAddress(self, address: Any) -> None:
        self._tree.SetBranchAddress(self._name, address)

    def GetAddress(self) -> Any:
        held = self._tree._reader_buffers.get(self._name)
        return held.reference() if held is not None else self._tree._addresses.get(self._name)

    def GetReadEntry(self) -> int:
        return self._tree.GetReadEntry()

    def GetStatus(self) -> bool:
        """``TBranch::GetStatus``: is this branch read, or has ``SetStatus(0)`` left it out?

        ROOT keeps it as the branch's own ``kDoNotProcess`` bit, and ``TTree::SetBranchStatus``
        walks the branches it matches setting that bit. A tree here makes its branches as they
        are asked for - the file holds the layout, not the objects - so the tree keeps the state
        and the branch reads and writes it there: one place, so the two spellings of "off"
        cannot disagree.
        """
        return self._tree._branch_status(self._name)

    def SetStatus(self, status: Any = True) -> None:
        """``SetStatus(1)``: read this branch again, ``SetStatus(0)``: leave it out.

        ``tree->SetBranchStatus("*", 0)`` then ``tree->GetBranch(n)->SetStatus(1)`` per branch
        is how ``tree/readspeed`` reads only the branches it was named.
        """
        self._tree._set_branch_status(self._name, bool(status))

    def GetBasketSize(self) -> int:
        """``GetBasketSize``: the bytes of an entry this branch's basket holds - as it is now:
        ``TTree::Fill`` sizes every basket anew at the tree's first autoflush."""
        if getattr(self._tree, "_store", None) is not None:
            return int((self._tree.GetBranch(self.GetName()) or self)._info.basket_size)
        return self._info.basket_size

    def GetBasketSeek(self, basket: int = 0) -> int:
        """``GetBasketSeek``: file byte offset of basket ``basket``, or 0 when unavailable."""
        owner = self._tree.GetTree() if hasattr(self._tree, "GetTree") else self._tree
        backing = owner._backing() if getattr(owner, "_store", None) is None else None
        branches = getattr(backing, "branches", None)
        found = branches.get(self._name) if isinstance(branches, dict) else None
        record = getattr(found, "record", None)
        seeks = getattr(record, "basket_seek", ()) if record is not None else ()
        idx = int(basket)
        return int(seeks[idx]) if 0 <= idx < len(seeks) else 0

    def SetBasketSize(self, bufsize: int = 16000) -> None:
        """``SetBasketSize``: how many bytes of an entry this branch's basket holds.

        ROOT keeps at least room for the basket's own key and the branch's name -
        ``100 + strlen(name) + fEntryOffsetLen`` - so a size below that is raised to it, which
        is why ``SetBasketSize(100)`` on ``branch`` answers ``GetBasketSize() == 106``.
        """
        store = getattr(self._tree, "_store", None)
        if store is None:  # a tree read from a file: the size it was written with is the answer
            return
        size = max(int(bufsize), 100 + len(self.GetName()))
        store.basket_sizes[self.GetName()] = size
        # The entry count it holds from: told mid-fill, the baskets from here on close where
        # this size says, which ROOT applies at the next Fill's own check.
        store.basket_starts.setdefault(self.GetName(), []).append((store.entries, size))
        self._tree._changed()

    def GetTotalSize(self, option: str = "") -> int:
        """Include each branch record and its baskets, recursively when requested."""
        branches = self._info.walk() if "*" in option else [self._info]
        return sum(branch.tot_bytes + branch.streamed for branch in branches)

    def GetExpectedType(self, expectedClass: Any = None, expectedType: Any = None) -> int:
        """``GetExpectedType``: ROOT's 0 when it can name the type of what this branch holds.

        ROOT's two arguments are out-parameters - the class a branch of objects holds, never one
        for a branch of numbers, and the ``EDataType`` of its leaf's own type - which a macro
        here passes as variables it cannot see change; what a program reads is the answer, 0 for
        a branch whose leaves name a type and 1 for one with no leaf to name, after ROOT's own
        ``Error`` about it.
        """
        if self._info.leaves:
            return 0
        Error("GetExpectedType", f"Did not find any leaves in {self.GetName()}")
        return 1

    def FindLeaf(self, name: str) -> TLeaf | None:
        """``FindLeaf``: the leaf of this branch called ``name``, or ``None`` for none.

        A branch of objects names its members' leaves after the members - the branch
        ``sample.d`` holds the leaf ``d`` - which is what a program looks one up by.
        """
        return self.GetLeaf(name)

    def GetTotBytes(self) -> int:
        return self._info.tot_bytes

    def GetBasket(self, basketnumber: int = 0) -> Any:
        """``TBranch::GetBasket``: read one of the branch's baskets, or ``None`` for none there.

        ROOT reads the basket's header first and its bytes when a leaf asks for them; here the
        basket the read brought is kept - the branch's whole basket, key and all - and what
        ``TBasket`` is asked afterwards comes from it. A basket past the ones the file holds,
        and one a program that has not written its tree has, is no basket - and neither is one
        written with an IO feature this release does not have, which ROOT refuses by name.
        """
        from .basket import TBasket

        number = int(basketnumber)
        record = self._tree._reader_record(self._info.name)
        branch = self._tree._reader_branch(self._info.name)
        if record is None or branch is None or not 0 <= number < len(record.basket_seek):
            return None
        try:
            basket = branch.basket(number)
        except BasketIOFeatures as refused:
            self._refused_basket(refused, number)
            return None
        self._tree._baskets_in_memory.setdefault(record.name, {})[number] = basket
        # ROOT's branch keeps one TBasket per number and answers the same one every time a
        # program asks - which is what makes what the program writes into it the branch's.
        handles = self._tree._basket_handles.setdefault(record.name, {})
        if number not in handles:
            handles[number] = TBasket(basket, self)
        handles[number]._basket = basket
        return handles[number]

    def _refused_basket(self, refused: Any, number: int) -> None:
        """The two ``Error``s ROOT makes for a basket it will not read.

        ``TBasket::Streamer`` says which of the basket's bits are unknown ones, and
        ``TBranch::GetBasket`` says where the basket is and what the read was - both matched by
        the tests ROOT ships, which hold this kit to its own words.
        """
        from .basket import TBasket

        supported = TBasket.EIOBits.kSupported
        Error(
            "TBasket::Streamer",
            f"The value of fIOBits ({refused.bits:032b}) contains unknown flags (supported flags "
            f"are {supported:032b}), indicating this was written with a newer version of ROOT "
            f"utilizing critical IO features this version of ROOT does not support.  Refusing "
            f"to deserialize.",
        )
        Error(
            "TBranch::GetBasket",
            f"File: {self._reading_file_name()} at byte:{refused.seek}, branch:{self.GetName()}, "
            f"entry:{self._tree.GetReadEntry()}, badread=1, nerrors=1, basketnumber={number}",
        )

    def _reading_file_name(self) -> str:
        """What the file this branch reads from is called - ``file->GetName()`` of ROOT's own.

        The name the file was opened by, which for one kept in memory is the name it was given
        rather than the buffer it stands in.
        """
        held = self._tree.GetCurrentFile() if hasattr(self._tree, "GetCurrentFile") else None
        if held is not None and hasattr(held, "GetName"):
            return str(held.GetName())
        source = getattr(self._tree._source, "name", "")
        return str(source)

    def FlushBaskets(self, create_cluster: bool = True) -> int:
        """``TBranch::FlushBaskets``: send this branch's baskets to the file.

        ROOT writes out the baskets the branch holds in memory, and one of those is the basket
        ``GetBasket`` handed a program - which may have changed what it says of itself, the
        IO-feature bits of a basket written with a newer ROOT among them. Those bits are what
        the basket goes out with, which is how ROOT's own corruption test of them works.
        """
        store = getattr(self._tree, "_store", None)
        held = getattr(self._tree, "_basket_handles", {}).get(self.GetName(), {})
        for basket in list(held.values()):
            if store is not None:
                store.basket_bits[self.GetName()] = int(basket.fIOBits)
        self._tree.FlushBaskets(create_cluster)
        self._tree._snapshot = None  # what the branch held is on file now, not in memory
        return 0

    def GetBulkRead(self) -> Any:
        """``GetBulkRead()``: this branch's bulk read, which ROOT keeps as a member.

        What it answers is what ``TBranch::GetBulkRead`` answers in ROOT - the one object
        through which a basket of this branch's entries is read whole - and it is the same
        object each time the branch is asked, as ROOT's member is.
        """
        from .bulkread import TBulkBranchRead

        held = getattr(self, "_bulk_read", None)
        if held is None:
            held = self._bulk_read = TBulkBranchRead(self)
        return held

    def GetListOfBaskets(self) -> ListOf:
        """``GetListOfBaskets``: one slot per basket of the branch, held in memory or not.

        ROOT's array has a place for every basket the branch may have, and holds a basket
        only where a read has one - ``GetMaxVirtualSize`` and ``SetClusterPrefetch`` say
        which those are - so ``At(i)`` answers the ``TBasket`` that is here or ``None``.
        """
        from .basket import TBasket

        held = self._tree._baskets_in_memory.get(self._info.name, {})
        record = self._tree._reader_record(self._info.name)
        branch = self._tree._reader_branch(self._info.name)
        count = self._info.baskets if record is None else len(record.basket_seek)
        out: list[Any] = []
        for index in range(count):
            if index not in held:
                out.append(None)
                continue
            basket = held[index]
            if basket is None:
                assert branch is not None
                basket = held[index] = branch.basket(index)
            out.append(TBasket(basket, self))
        return ListOf(out)

    def GetZipBytes(self) -> int:
        return self._info.zip_bytes

    def GetWriteBasket(self) -> int:
        return self._info.baskets

    def SetCompressionSettings(self, settings: int = DEFAULT_COMPRESSION) -> None:
        """``SetCompressionSettings``: this branch's baskets compressed otherwise than its
        file's, ``algorithm * 100 + level`` as ROOT spells it; a tree read keeps it to say."""
        self._compress = int(settings)
        store = getattr(self._tree, "_store", None)
        if store is not None:
            store.compressions[self._name] = int(settings)
            self._tree._changed()

    def SetCompressionLevel(self, level: int = 1) -> None:
        algorithm = self.GetCompressionAlgorithm()
        self.SetCompressionSettings(algorithm * 100 + max(0, min(int(level), 99)))

    def SetCompressionAlgorithm(self, algorithm: int = 0) -> None:
        self.SetCompressionSettings(int(algorithm) * 100 + self.GetCompressionLevel())

    def GetCompressionSettings(self) -> int:
        """What the branch's baskets are compressed with: what it was told, what its
        record says, or else its file's, which ROOT gives a branch as it is made."""
        if self._compress is not None:
            return self._compress
        recorded = self._info.compress
        if recorded >= 0:
            return recorded
        algorithm, level = self._tree._compression()
        return CODES[algorithm] * 100 + int(level) if algorithm and level else 0

    def GetCompressionLevel(self) -> int:
        return self.GetCompressionSettings() % 100

    def GetCompressionAlgorithm(self) -> int:
        return self.GetCompressionSettings() // 100

    def Print(self, option: str = "") -> None:
        from .printing import branch_lines

        print("\n".join(branch_lines(self._info, 0)))


def _referenced(value: Any) -> Iterator[Any]:
    """Every object in ``value`` that a ``TRef`` may point at, as a branch holds it."""
    from ..core.collections import TCollection
    from ..core.objects import TObject

    if isinstance(value, TCollection):
        for item in value:
            yield from _referenced(item)
    elif isinstance(value, TObject):
        if value.TestBit(IS_REFERENCED):
            yield value
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _referenced(item)


def read_referenced(ref: Any) -> None:
    """File the objects of the entry being read, so that ``ref`` finds the one it names.

    A file ROOT writes says in its ``TRefTable`` which branch holds each referenced object,
    and ROOT reads that branch when a reference asks for an object no branch was given. A
    tree read here keeps no such table, so every collection of the entry is read instead -
    once per entry, because a process numbers its objects from the start in each of them,
    and an object of the entry before would answer to a reference of this one.
    """
    tree = TRefTable._tree
    if tree is None:
        return
    entry = int(tree.GetReadEntry())
    if TRefTable._filed == (id(tree), entry):
        return
    TRefTable._filed = (id(tree), entry)
    TRefTable._kept[:] = _filed_collections(tree, entry)


def _filed_collections(tree: Any, entry: int) -> list[Any]:
    """Read every split collection of one entry, which files what a reference may name.

    What comes back is kept by the caller: a process's table holds its objects weakly, and a
    reference to one of these finds it only while something else still has it - here the
    element the entry was read into, as ROOT's own tree keeps what it read. A collection of
    an object the macro gave the tree to read into was filed as it was read, and a second
    reading would have its references name copies of the objects the macro holds.
    """
    from .copying import _element
    from .rebuild import rebuilt

    backing, made = tree._backing(), []
    for leaf in tree._leaves():
        found = _element(leaf, backing)
        if found is None or entry < 0 or leaf.column in tree._addresses:
            continue
        made.append(rebuilt("TClonesArray", tree._batch.value(leaf.column, entry), None,
                            found[0]))  # fmt: skip
    return made


class TRefTable(_TObjectLike):
    """``TRefTable``: which branch holds each object a ``TRef`` points at.

    The table is the tree's, kept by its :class:`TBranchRef`, and it is what
    lets a reference be resolved when the branch holding its object has not
    been read: the object's identifier - and the process that numbered it -
    names the branch to read. ROOT records a row per process, because an
    identifier is unique only within the process that gave it, and a file may
    hold references made by several.
    """

    _classname = "TRefTable"

    #: ``fgRefTable``: the table of the tree an entry is being read or written for.
    _current: ClassVar[TRefTable | None] = None
    #: The tree an entry is being read from, which a reference may need an object of.
    _tree: ClassVar[Any] = None
    #: Which tree's entry the objects of have been filed already: ``(id(tree), entry)``.
    _filed: ClassVar[tuple[int, int] | None] = None
    #: The collections of that entry, which the references filed in it point into.
    _kept: ClassVar[list[Any]] = []

    def __init__(self, owner: Any = None, size: int = 100) -> None:
        super().__init__("", "")
        self._owner = owner
        self._parents = self._made_parents()
        #: One row of parent numbers per process, by the process's identifier: 0 is none.
        self._rows: list[list[int]] = []
        #: The processes whose rows these are, in ``fProcessGUIDs`` order.
        self._processes: list[Any] = []
        self._parent = -1
        self._uid = 0
        self._uid_context: Any = None
        TRefTable._current = self

    @staticmethod
    def GetRefTable() -> TRefTable | None:
        """``GetRefTable``: the table of the tree an entry is being read or written for."""
        return TRefTable._current

    @staticmethod
    def SetRefTable(table: TRefTable | None) -> None:
        TRefTable._current = table

    @staticmethod
    def _made_parents() -> Any:
        from ..core.collections import TObjArray

        return TObjArray(1)

    def _index(self, context: Any) -> int:
        """The row of ``context``'s process, made at the end if the table has none."""
        from ..core.references import TProcessID

        held = context if context is not None else TProcessID.GetSessionProcessID()
        for at, known in enumerate(self._processes):
            if known is held:
                return at
        self._processes.append(held)
        self._rows.append([])
        return len(self._rows) - 1

    def Add(self, uid: int, context: Any = None) -> int:
        """``Add``: the current parent holds object ``uid`` of ``context``; -1 if none is set."""
        row = self._rows[self._index(context)]
        number = int(uid) & NUMBER_MASK
        if number >= len(row):
            row.extend([0] * (number + 1 - len(row)))
        if self._parent < 0:
            return -1
        row[number] = self._parent + 1
        return number

    def SetParent(self, parent: Any, branchID: int = -1) -> int:
        """``SetParent``: the branch being read or written now, and the number it has here."""
        if branchID >= 0:
            self._parents.AddAtAndExpand(parent, int(branchID))
            self._parent = int(branchID)
            return self._parent
        found = int(self._parents.IndexOf(parent))
        if found < 0:  # a branch asked for again comes back as another object over the same
            found = next(
                (at for at in range(self._parents.GetEntriesFast())
                 if getattr(self._parents.At(at), "GetName", lambda: None)()
                 == getattr(parent, "GetName", lambda: None)()),
                -1,
            )
        if found < 0:
            found = int(self._parents.GetEntriesFast())
            self._parents.AddAtAndExpand(parent, found)
        self._parent = found
        return found

    def GetParent(self, uid: int, context: Any = None) -> Any:
        """``GetParent``: the branch holding object ``uid`` of ``context``, or ``None``."""
        row = self._rows[self._index(context)]
        number = int(uid) & NUMBER_MASK
        if number >= len(row) or not row[number] or not self._parents:
            return None
        return self._parents.At(row[number] - 1)

    def GetParents(self) -> Any:
        return self._parents

    def GetSize(self, context: Any = None) -> int:
        """``GetSize``: how many identifiers the row of ``context``'s process has room for."""
        return len(self._rows[self._index(context)])

    def GetN(self, context: Any = None) -> int:
        """``GetN``: how many identifiers the row of ``context``'s process holds, last first."""
        row = self._rows[self._index(context)]
        end = len(row)
        while end and not row[end - 1]:
            end -= 1
        return end

    def GetOwner(self) -> Any:
        return self._owner

    def GetUID(self) -> int:
        return self._uid

    def GetUIDContext(self) -> Any:
        return self._uid_context

    def SetUID(self, uid: int, context: Any = None) -> None:
        """``SetUID``: the identifier - and its process - a reference is asking about now."""
        self._uid = int(uid) & NUMBER_MASK
        self._uid_context = context

    def Clear(self, option: str = "") -> None:
        """``Clear``: forget every row's entries, keeping the rows and their room."""
        for row in self._rows:
            row[:] = [0] * len(row)
        self._parent = -1

    def Reset(self, option: str = "") -> None:
        """``Reset``: clear the table, and forget which branches it knew."""
        self.Clear(option)
        self._parents.Clear()

    def Notify(self) -> bool:
        """``Notify``: what the owner does about the identifier last set."""
        return bool(self._owner is not None and self._owner.Notify())

    def FillBuffer(self, buf: Any) -> None:
        """``FillBuffer``: every process's row, as ROOT writes one entry of the table."""
        buf.i32(-len(self._rows))
        for row in self._rows:
            buf.i32(len(row))
            for value in row:
                buf.i32(value)

    def ReadBuffer(self, buf: Any) -> None:
        """``ReadBuffer``: the rows ROOT wrote, one process at a time."""
        first = buf.i32()
        from ..core.references import TProcessID

        rows: list[list[int]] = []
        if first < 0:
            for _ in range(-first):
                count = buf.i32()
                rows.append(list(buf.i32s(count)))
        else:  # the older layout, one process only: its row written without a count pair
            rows = [list(buf.i32s(first))]
        self._rows = rows
        #: The process of each row is ``fProcessGUIDs``'s business, read by the streamer;
        #: until it is, a read table's rows are the session's, which is what a file of one
        #: process has.
        self._processes = [TProcessID.GetSessionProcessID()] * len(rows)

    def GetProcessGUIDs(self) -> list[str]:
        """``fProcessGUIDs``: the processes whose rows this table holds, by UUID."""
        return [str(process.GetTitle()) for process in self._processes]

    def _described(self) -> dict[str, Any]:
        """The rows and their processes as plain data, for the writer to put on file."""
        rows: list[list[int]] = []
        for row in self._rows:
            end = len(row)
            while end and not row[end - 1]:
                end -= 1
            rows.append(row[:end])
        return {"guids": self.GetProcessGUIDs(), "rows": rows}


#: What ``TBranchRef`` is called and titled, as ``TBranchRef::TBranchRef(TTree*)`` sets them.
REF_NAME = "TRefTable"
REF_TITLE = "List of branch numbers with referenced objects"


class TBranchElement(TBranch):
    """``TBranchElement``: the branch ROOT makes of a class - split into a member per branch,
    or one branch holding the whole object."""

    _classname = "TBranchElement"

    def GetEvent(self, entry: int = 0, getall: int = 0) -> int:
        """``GetEvent``: legacy alias for :meth:`GetEntry`."""
        return self.GetEntry(entry, getall)

    def GetBranchOffset(self) -> list[int]:
        """``GetBranchOffset``: per-sub-branch object offsets (vptr-aligned on 64-bit)."""
        subs = self.GetListOfBranches()
        base_offset = 8 if "." in self.GetName() else 0
        return [base_offset for _ in subs]


class TBranchObject(TBranch):
    """``TBranchObject``: ROOT 3's branch of whole objects, each entry the class's name and
    then the object, which a file written before ROOT's own split keeps."""

    _classname = "TBranchObject"


class TBranchRef(TBranch):
    """``TBranchRef``: the branch carrying a tree's :class:`TRefTable`.

    ``TTree::BranchRef`` makes one. It is not among the tree's branches - the
    tree record's ``fBranchRef`` slot holds it - and it has no leaves: its one
    basket holds the table's rows, one per entry, so a reader knows which
    branch to load to find the object a ``TRef`` names.
    """

    _classname = "TBranchRef"

    def __init__(self, tree: TTree) -> None:
        info = BranchInfo(
            name=REF_NAME,
            title=REF_TITLE,
            classname="TBranchRef",
            leaves=[],
            entries=0,
            tot_bytes=0,
            zip_bytes=0,
            baskets=0,
            basket_size=32000,
            compress=1,
        )
        super().__init__(tree, info)
        self._ref_table = TRefTable(self, 100)
        self._requested = -1

    def GetRefTable(self) -> TRefTable:
        return self._ref_table

    def SetParent(self, obj: Any, branchID: int = -1) -> int:
        """``SetParent``: the branch the table's next references belong to."""
        return self._ref_table.SetParent(obj, int(branchID))

    def SetRequestedEntry(self, entry: int) -> None:
        self._requested = int(entry)

    def Clear(self, option: str = "") -> None:
        """``Clear``: no references have been read or written for the entry starting now."""
        self._ref_table.Clear(option)

    def Reset(self, option: str = "") -> None:
        self._ref_table.Reset(option)
        self._made = self._made._replace(entries=0)

    def Notify(self) -> bool:
        """``Notify``: read the branch holding the object a reference asked for."""
        table = self._ref_table
        branch = table.GetParent(table.GetUID(), table.GetUIDContext())
        if branch is not None and branch.GetReadEntry() != self._requested:
            branch.GetEntry(self._requested)
        return True

    def Print(self, option: str = "") -> None:
        from .printing import branch_lines

        print("\n".join(branch_lines(self._info, 0)))

    def _account(self, store: Any) -> None:
        """``Add`` every referenced object the fill just read, under the branch holding it."""
        from ..core.references import TProcessID
        from .objects import _held

        for slot in store.slots.values():
            address = getattr(slot, "address", None)
            if slot.kind != OBJECT or address is None:
                continue
            branch = self._tree.GetBranch(slot.branch)
            if branch is None:
                continue
            numbered = False
            for obj in _referenced(_held(address)):
                number = int(obj.GetUniqueID()) & NUMBER_MASK
                if not numbered:  # the branch takes its number here, before its objects
                    self._ref_table.SetParent(branch, -1)
                    numbered = True
                self._ref_table.Add(number, TProcessID.GetProcessWithUID(obj, obj))
        self._made = self._made._replace(entries=int(store.entries))

    def _has_rows(self) -> bool:
        """Whether any referenced object has been recorded: is there a table to write?"""
        return any(any(row) for row in self._ref_table._rows)

    def _described(self) -> dict[str, Any]:
        """The table as plain data, which the writer lays out beside the tree."""
        return {
            "name": REF_NAME,
            "title": REF_TITLE,
            "entries": int(self.GetEntries()),
            **self._ref_table._described(),
        }
