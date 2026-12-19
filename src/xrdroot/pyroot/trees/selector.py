"""``TSelector``, and ``TTree::MakeSelector``'s skeleton, run the way ROOT runs one.

    >>> t.Process("Tree.C")                                        # doctest: +SKIP
    >>> t.MakeSelector("Tree")                                     # doctest: +SKIP

ROOT's ``MakeSelector`` writes a class deriving from ``TSelector`` whose
``Process(entry)`` reads the tree's branches through a ``TTreeReader``, and
``TTree::Process`` builds that class from the macro and calls it entry by entry
- ``Init``, ``Begin``, ``SlaveBegin``, ``Process`` for each entry,
``SlaveTerminate``, ``Terminate``. The class it writes is C++ here as it is in
ROOT: the translator reads it, so a macro that fills in ``Process`` runs
unchanged. What the skeleton names its readers is ROOT's rule - the leaf's
name with its dots turned into underscores, an array reader for a fixed-size
array or a collection, a value reader for everything else - and the option
picks which of them to write: nothing for every leaf of the tree, ``"@"`` for
the objects each top-level branch holds, a branch's name for the leaves under
it, ``"@branch"`` for that branch as an object, and several of them joined by
``;``.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import numpy as np

from ... import plugins
from ...errors import UnsupportedFeatureError
from ..core.collections import THashList
from ..core.declared import find_class
from ..core.messages import Error
from ..core.objects import TObject
from ..core.strings import TString
from .layout import element_class

__all__ = ["TSelector", "TSelectorList"]

#: The C++ spelling of a leaf of each numpy dtype, as ROOT's own leaf types are spelled.
_LEAF_TYPE = {
    ("b", 1): "Bool_t",
    ("f", 4): "Float_t",
    ("f", 8): "Double_t",
    ("i", 1): "Char_t",
    ("i", 2): "Short_t",
    ("i", 4): "Int_t",
    ("i", 8): "Long64_t",
    ("u", 1): "UChar_t",
    ("u", 2): "UShort_t",
    ("u", 4): "UInt_t",
    ("u", 8): "ULong64_t",
}

#: The C++ spelling of a ``std::vector``'s element, which ROOT writes in lower case.
#: ROOT's leaf type names themselves: a leaf that has one needs no reading to be typed.
_NAMED = frozenset({"Bool_t", "Char_t", "Double_t", "Float_t", "Int_t", "Long64_t",
                    "Long_t", "Short_t", "UChar_t", "UInt_t", "ULong64_t", "ULong_t",
                    "UShort_t"})  # fmt: skip

#: The classes whose branch holds many objects: ROOT's two arrays, and any ``vector<T>``.
_COLLECTIONS = frozenset({"TClonesArray", "TObjArray"})


#: What a selector stops with: nothing, its whole ``Process``, or the file being read.
CONTINUE, ABORT_PROCESS, ABORT_FILE = 0, 1, 2


class TSelectorList(THashList):
    """``TSelectorList``: what a selector makes, kept for its ``Terminate`` to find by name."""


class TSelector(TObject):
    """``TSelector``: the option, the lists and the reader a ``Process`` call runs with.

    ROOT's generated class derives from this one and overrides ``Init``, ``Begin``,
    ``SlaveBegin``, ``Process``, ``SlaveTerminate`` and ``Terminate``; a macro that
    overrides some of them keeps these for the rest, as ROOT's does.
    """

    CLASS_TITLE = "A utility class for tree and object processing"
    kContinue, kAbortProcess, kAbortFile = CONTINUE, ABORT_PROCESS, ABORT_FILE

    def __init__(self, tree: Any = None) -> None:
        super().__init__()
        self.fStatus = 0
        self.fAbort = CONTINUE
        self.fOption = TString("")
        self.fObject: Any = None
        self.fInput: Any = None
        self.fOutput: Any = TSelectorList()
        self.fTree: Any = tree
        self.fReader: Any = None

    @staticmethod
    def GetSelector(filename: Any) -> Any:
        """``GetSelector("name.C+")``: the selector the macro declares, or - of a name with no
        file's ending - of the class declared already; with ROOT's error, none."""
        spelled = str(filename)
        if not Path(_plain(spelled)).suffix:
            return _of_class(spelled)
        if not Path(_plain(spelled)).is_file():
            Error("TSelector::GetSelector", f"The file {spelled} does not define a class named "
                                            f"{Path(_plain(spelled)).stem}.")  # fmt: skip
            return None
        return loaded(spelled)

    def GetOption(self) -> Any:
        return str(self.fOption)

    def SetOption(self, option: Any) -> None:
        """The option ``Process`` was given, kept as ROOT keeps it - a ``TString``, which a
        selector asks ``fOption.Contains("goff")`` of."""
        self.fOption = TString(option)

    def SetObject(self, obj: Any) -> None:
        self.fObject = obj

    def SetInputList(self, inputs: Any) -> None:
        self.fInput = inputs

    def GetInputList(self) -> Any:
        return self.fInput

    def GetOutputList(self) -> Any:
        return self.fOutput

    def GetStatus(self) -> int:
        """What ``TTree::Process`` gives back, which is the selector's own to set."""
        return int(self.fStatus)

    def SetStatus(self, status: int) -> None:
        self.fStatus = int(status)

    def Abort(self, why: Any, what: int = ABORT_PROCESS) -> None:
        """``Abort(why, what)``: stop, after this entry, the whole loop or this file of it."""
        from ..core.messages import message

        self.fAbort = int(what)
        where = "TSelector::AbortProcess" if what == ABORT_PROCESS else "TSelector::AbortFile"
        message("Info", where, "%s", str(why))

    def GetAbort(self) -> int:
        return int(self.fAbort)

    def ResetAbort(self) -> None:
        self.fAbort = CONTINUE

    def Version(self) -> int:
        """Which methods run the loop: ROOT's oldest selectors, of version 0, are asked by
        ``ProcessCut`` and ``ProcessFill``, and ``Init`` is called from version 2 on."""
        return 0

    def Init(self, tree: Any = None) -> None:
        """Point the reader the skeleton declares at ``tree``: what every entry is read by."""
        reader = getattr(self, "fReader", None)
        if reader is not None:
            reader.SetTree(tree)
        self.fTree = tree

    def Begin(self, tree: Any = None) -> None:
        self.fTree = tree

    def SlaveBegin(self, tree: Any = None) -> None:
        self.fTree = tree

    def Notify(self) -> bool:
        return True

    def Process(self, entry: int) -> bool:
        return False

    def ProcessCut(self, entry: int) -> bool:
        return True

    def ProcessFill(self, entry: int) -> None:
        """An entry the cut kept, for a selector of version 0 to fill with."""

    def SlaveTerminate(self) -> None:
        """The end of the loop; nothing to do in a plain selector."""

    def Terminate(self) -> None:
        """The end of the query; nothing to do in a plain selector."""


def _of_class(name: str) -> Any:
    """A selector of the class called ``name``, or ``None`` with ROOT's reason for it."""
    from ..core.reflection import TClass

    made = TSelector if name == "TSelector" else find_class(name)
    if made is not None and issubclass(made, TSelector):
        return made()
    known = made or TClass(name).HasDictionary()
    why = "does not exist or does not derive from TSelector" if known else "could not be loaded"
    Error("TSelector::GetSelector", f"class {name} {why}")
    return None


def _observed(tree: Any, column: str) -> Any:
    """What ``column`` holds in the first entry, which is what its reader has to be.

    ROOT types a reader from the dictionary of the class it split a branch of; xrdroot
    reads the entry instead, so a branch of a class, a collection of them and a number
    are told apart by what the file holds rather than by a name that may be missing.
    """
    before = tree._read_entry
    try:
        tree._read_entry = 0
        return tree._current(column)
    except Exception:  # the column is refused or absent: fall back on its leaf's type
        return None
    finally:
        tree._read_entry = before


def _numeric(leaf: Any, value: Any) -> str:
    """The C++ type of a numeric leaf: its own name, or the dtype it was read as."""
    if leaf.typename in _NAMED:
        return str(leaf.typename)
    dtype = np.asarray(value).dtype
    return _LEAF_TYPE.get((dtype.kind, dtype.itemsize), "Double_t")


def _vector_element(spelled: str) -> str | None:
    """The one element a container's spelled type holds, or ``None`` for any other spelling."""
    from ...cppstd.containers import element_spelling

    return element_spelling(spelled)


def _element(leaf: Any) -> str:
    """The C++ type one item of a collection leaf holds: the element its container names."""
    held = _vector_element(str(leaf.typename))
    assert held is not None  # the leaf's own flag said a single-kind container names it
    return held


def _many(branch: Any) -> bool:
    """Does this branch hold a collection of objects, or one object per entry?

    ROOT declares ``TTreeReaderArray<Element>`` for a branch of a collection - a
    ``TClonesArray``, a ``TObjArray`` or a container - and ``TTreeReaderValue<Class>``
    for one of a class, whose own members may hold collections without the branch
    holding more than one object.
    """
    if branch is None:
        return False
    from ...cppstd.containers import is_container_class

    spelled = str(branch.classname)
    return bool(branch.clones) or spelled in _COLLECTIONS or is_container_class(spelled)


def _member_type(tree: Any, branch: Any, leaf: Any) -> str | None:
    """The type the file's streamer information gives the member a branch stands for.

    A branch split out of a class carries the class it was split from - ``ClassB`` for
    the branch of its member ``fC``, whose own type is ``ClassC`` - so a reader of it
    typed from the branch alone would hand a macro a ``ClassB``. ROOT types it from the
    class's dictionary, which is the same account of the member as the file's streamer
    information: what a branch names is its own class for one holding a whole object.
    """
    backing = getattr(tree, "_backing", None)
    held = getattr(backing(), "branches", {}).get(branch.name) if backing else None
    source = getattr(held, "_source", None)
    if source is None:
        return None
    found = source.streamers().get(branch.classname, {}).get(leaf.name.rpartition(".")[2])
    return None if found is None else str(found.typename)


def _held_reader(held: str) -> tuple[str, str] | None:
    """The reader of a branch holding the member ``held`` - a ``vector<T>`` - or ``None``.

    A collection the entry could not be read as is still a collection the file's streamer
    information names: ROOT declares ``TTreeReaderArray<Particle>`` for the
    ``TreeEventTreeSimple1`` branch of ``EventData::fParticles``, whose ``vector<Particle>``
    is one block of the entry, so the macro's ``fParticles[i].fPosX`` reads an element.
    """
    element = _vector_element(held)
    if element is None:
        return None
    if element in ("bool", "Bool_t"):
        return "Value", "vector<bool>"
    return "Array", element


def _read_type(tree: Any, leaf: Any) -> tuple[Any, tuple[str, str] | None]:
    """What the entry holds, and - only when it holds nothing - the reader the file types.

    A tree being filled has no entry to read yet, and a column this reader refuses raises
    rather than say what it holds; what is left is the file's streamer information, which
    for a ``vector<Particle>`` member says the reader is an array of ``Particle``.
    """
    value = _observed(tree, leaf.column)
    if value is not None:
        return value, None
    held = _member_type(tree, tree._branch_info(leaf.branch), leaf)
    return None, (None if held is None else _held_reader(held))


def _object_reader(tree: Any, leaf: Any) -> tuple[str, str]:
    """The reader of a branch of objects or of a collection of them."""
    branch = tree._branch_info(leaf.branch)
    held = _member_type(tree, branch, leaf) or element_class(branch, leaf)
    return ("Array" if _many(branch) else "Value"), held


def _plain_reader(tree: Any, leaf: Any, value: Any) -> tuple[str, str]:
    """The reader of a leaf of numbers, one per entry or several."""
    if leaf.vector:
        element = _element(leaf)
        if element in ("bool", "Bool_t"):
            return "Value", "vector<bool>"
        return "Array", element
    if leaf.size > 1 or isinstance(value, np.ndarray):
        return "Array", _numeric(leaf, value)
    return "Value", _numeric(leaf, value)


def _reader(tree: Any, leaf: Any) -> tuple[str, str]:
    """``Value`` or ``Array``, and the C++ type: how ROOT declares this leaf's reader."""
    value, made = _read_type(tree, leaf)
    if made is not None:
        return made
    if isinstance(value, Mapping):
        return _object_reader(tree, leaf)
    return _plain_reader(tree, leaf, value)


def _leaves(tree: Any) -> list[Any]:
    """Every leaf ROOT declares a reader for: the ``TObject`` base of an object is none."""
    return [leaf for leaf in tree._leaves() if not leaf.name.endswith("TObject")]


def _top(tree: Any) -> list[Any]:
    """The tree's top-level branches, which ``@`` names as objects."""
    return list(tree._layout())


def _under(tree: Any, name: str) -> list[Any]:
    """The leaves of the branch ``name``: those whose path is that branch and its members."""
    return [leaf for leaf in _leaves(tree)
            if leaf.column == name or leaf.column.startswith(f"{name}.")]


def _chosen(tree: Any, option: str) -> list[Any]:
    """What the readers of ``option`` are, in ROOT's reading of it.

    Nothing is every leaf of the tree, ``@`` the objects its top-level branches hold, a
    branch's name the leaves under it, ``@branch`` that branch as an object; several of
    those are joined by ``;``. A name the tree does not have is ROOT's warning, and the
    other parts are still read.
    """
    if not option:
        return _leaves(tree)
    found: list[Any] = []
    for part in option.split(";"):
        found += _part(tree, part)
    return found


def _part(tree: Any, part: str) -> list[Any]:
    """What one ``;``-separated part of an option names, and a warning if it names nothing."""
    if part == "@":
        return _objects(tree, _top(tree))
    if part.startswith("@"):
        branch = part[1:]
        matched = [top for top in tree._every_branch() if top.name == branch]
        if matched:
            return _objects(tree, matched)
        _no_branch(tree, branch)
        return []
    leaves = _under(tree, part)
    if not leaves:
        _no_branch(tree, part)
    return leaves


def _objects(tree: Any, branches: list[Any]) -> list[Any]:
    """One leaf per branch, reading the branch whole: what an ``@`` reader of it reads."""
    found = []
    for branch in branches:
        whole = [leaf for leaf in _leaves(tree) if leaf.column == branch.name]
        found += whole or [leaf for leaf in branch.leaves if not leaf.name.endswith("TObject")]
    return found


def _no_branch(tree: Any, name: str) -> None:
    from ..core.messages import Warning

    Warning("ParseOptions", "Tree %s does not contain a branch named %s.", tree.GetName(), name)


def _declarations(tree: Any, option: str) -> list[str]:
    """The reader declarations of the skeleton, one per name, the first of a name winning."""
    lines: list[str] = []
    seen: set[str] = set()
    for leaf in _chosen(tree, option):
        name = leaf.name.replace(".", "_").replace("[", "_").replace("]", "")
        if name in seen:
            continue
        seen.add(name)
        kind, held = _reader(tree, leaf)
        lines.append(f'   TTreeReader{kind}<{held}> {name} = {{fReader, "{leaf.column}"}};')
    return lines


#: What ROOT's skeleton declares, less the readers that :func:`_declarations` adds.
_HEAD = """//////////////////////////////////////////////////////////
// This class has been automatically generated by
// xrdroot's TTree::MakeSelector for {tree}/{title}
//////////////////////////////////////////////////////////

#ifndef {name}_h
#define {name}_h

#include <TSelector.h>
#include <TTreeReader.h>
#include <TTreeReaderValue.h>
#include <TTreeReaderArray.h>

class {name} : public TSelector {{
public :
   TTreeReader     fReader;  ///<!the tree reader

   // Readers to access the data (delete the ones you do not need).
{readers}

   {name}(TTree * /*tree*/ =0) {{ }}
   ~{name}() {{ }}
   Int_t   Version() const {{ return 2; }}
   void    Begin(TTree *tree);
   void    SlaveBegin(TTree *tree);
   void    Init(TTree *tree);
   bool    Notify();
   bool    Process(Long64_t entry);
   void    SetOption(const char *option) {{ fOption = option; }}
   void    SetObject(TObject *obj) {{ fObject = obj; }}
   void    SetInputList(TList *input) {{ fInput = input; }}
   TList  *GetOutputList() const {{ return fOutput; }}
   void    SlaveTerminate();
   void    Terminate();
}};

// A macro that fills a skeleton in defines this class's methods out of line and never
// names the class, and the translator emits a header's class only once the macro refers
// to it: this names it, so that the bodies the macro writes belong to the class.
{name} *xrdroot_selector_keep({name} *selector) {{ return selector; }}

#endif
"""

#: The skeleton's own ``.C``: the methods of a selector that reads nothing yet.
_BODY = """// The class definition in {name}.h has been generated automatically by xrdroot's
// TTree::MakeSelector(). This class is derived from the ROOT class TSelector.
//
// To use this file, try the following session on your Tree T:
//
// root> T->Process("{name}.C")
// root> T->Process("{name}.C","some options")
//
#define {name}_cxx

#include "{name}.h"

void {name}::Begin(TTree * /*tree*/)
{{
   TString option = GetOption();
}}

void {name}::SlaveBegin(TTree * /*tree*/)
{{
   TString option = GetOption();
}}

bool {name}::Process(Long64_t entry)
{{
   fReader.SetEntry(entry);

   return true;
}}

void {name}::SlaveTerminate() {{ }}

void {name}::Terminate() {{ }}
"""


def _title(tree: Any) -> str:
    return str(tree.GetTitle()).replace("\n", " ")


#: Skeleton header written by ``TTree::MakeClass``.
_CLASS_HEAD = """//////////////////////////////////////////////////////////
// This class has been automatically generated by
// xrdroot's TTree::MakeClass for {tree}/{title}
//////////////////////////////////////////////////////////

#ifndef {name}_h
#define {name}_h

#include <TROOT.h>
#include <TChain.h>
#include <TFile.h>

class {name} {{
public :
   TTree          *fChain;   //!pointer to the analyzed TTree or TChain
   Int_t           fCurrent; //!current Tree number in a TChain

   // Declaration of leaf types
{leaf_decls}

   // List of branches
{branch_decls}

   {name}(TTree *tree=0);
   virtual ~{name}() {{}}
   virtual Int_t    Cut(Long64_t entry) {{ (void)entry; return 1; }}
   virtual Int_t    GetEntry(Long64_t entry) {{ return fChain ? fChain->GetEntry(entry) : 0; }}
   virtual Long64_t LoadTree(Long64_t entry);
   virtual void     Init(TTree *tree);
   virtual void     Loop();
   virtual void     Show(Long64_t entry = -1) {{ if (fChain) fChain->Show(entry); }}
}};

#endif

#ifdef {name}_cxx
{name}::{name}(TTree *tree) : fChain(0), fCurrent(-1) {{ Init(tree); }}

Long64_t {name}::LoadTree(Long64_t entry) {{
   if (!fChain) return -5;
   Long64_t centry = fChain->LoadTree(entry);
   if (centry < 0) return centry;
   if (fChain->GetTreeNumber() != fCurrent) fCurrent = fChain->GetTreeNumber();
   return centry;
}}

void {name}::Init(TTree *tree) {{
   if (!tree) return;
   fChain = tree;
   fCurrent = -1;
   fChain->SetMakeClass(1);
{binds}
}}
#endif
"""

#: Skeleton source written by ``TTree::MakeClass``.
_CLASS_BODY = """#define {name}_cxx
#include "{name}.h"

void {name}::Loop() {{
   if (fChain == 0) return;
   Long64_t nentries = fChain->GetEntriesFast();
   for (Long64_t jentry=0; jentry<nentries; jentry++) {{
      Long64_t ientry = LoadTree(jentry);
      if (ientry < 0) break;
      fChain->GetEntry(jentry);
   }}
}}
"""


def _flat_leaves(branches: Any) -> list[tuple[str, str, str]]:
    """Collect ``(member_name, cpp_type, branch_name)`` across top-level and split branches."""
    found: list[tuple[str, str, str]] = []
    for branch in branches:
        if branch.children:
            found.extend(_flat_leaves(branch.children))
            continue
        for leaf in branch.leaves:
            if leaf.typename in _NAMED and not leaf.name.endswith("TObject"):
                member = _proxy_name(str(leaf.column))
                found.append((member, str(leaf.typename), str(leaf.column)))
    return found


def make_class(tree: Any, name: str = "", option: str = "") -> int:
    """``TTree::MakeClass``: write ``Name.h`` and ``Name.C`` into the current directory."""
    del option
    written = str(name) or tree.GetName()
    entries = _flat_leaves(_top(tree))
    leaf_lines = [f"   {ctype} {member};" for member, ctype, _ in entries]
    leaf_decls = "\n".join(leaf_lines) or "   // (none)"
    branch_decls = "\n".join(f"   TBranch *b_{m};" for m, _, _ in entries) or "   // (none)"
    binds = "\n".join(
        f'   fChain->SetBranchAddress("{col}", &{member}, &b_{member});'
        for member, _, col in entries
    )
    header = _CLASS_HEAD.format(
        tree=tree.GetName(), title=_title(tree), name=written,
        leaf_decls=leaf_decls, branch_decls=branch_decls, binds=binds,
    )
    Path(f"{written}.h").write_text(header, encoding="utf-8")
    Path(f"{written}.C").write_text(_CLASS_BODY.format(name=written), encoding="utf-8")
    return 0


def make_selector(tree: Any, name: str = "", option: str = "") -> int:
    """``TTree::MakeSelector``: write ``Name.h`` and ``Name.C`` here; ``1`` when they are.

    ROOT writes the class into the current directory, which a macro moves into with
    ``gSystem->cd`` before calling it, so the names are relative paths.
    """
    written = str(name) or tree.GetName()
    readers = "\n".join(_declarations(tree, str(option))) or "   // (no reader)"
    header = _HEAD.format(tree=tree.GetName(), title=_title(tree), name=written, readers=readers)
    Path(f"{written}.h").write_text(header, encoding="utf-8")
    Path(f"{written}.C").write_text(_BODY.format(name=written), encoding="utf-8")
    return 1


class TBranchProxy:
    """What a ``MakeProxy`` class's member holds: one branch's value in one entry.

    ROOT's proxy generator hands a macro one object per branch that answers every way a
    macro reads a branch - ``myvec->size()``, ``myvec[i]``, ``myvecvec.GetEntries()`` and
    ``*myvecvec`` - rather than the value itself, and a macro written against a ROOT proxy
    uses all four idioms. This wraps the value the branch holds and answers them, so that
    such a macro runs here unchanged.
    """

    def __init__(self, value: Any) -> None:
        self.fValue = value

    def __getitem__(self, index: Any) -> Any:
        return self.fValue[index]

    def __iter__(self) -> Any:
        return iter(self.fValue)

    def __len__(self) -> int:
        return len(self.fValue)

    def __deref__(self) -> Any:
        """``*myvecvec``: the collection itself, which the macro then indexes."""
        return self.fValue

    def size(self) -> int:
        """``myvec->size()``: how many the collection holds, as ROOT's proxy counts them."""
        return len(self.fValue)

    def GetEntries(self) -> int:
        """``myvecvec.GetEntries()``: ROOT's proxy names a collection's length this way too."""
        return len(self.fValue)

    def __int__(self) -> int:
        return int(self.fValue)

    def __float__(self) -> float:
        return float(self.fValue)

    def __bool__(self) -> bool:
        return bool(self.fValue)

    def __index__(self) -> int:
        return int(self.fValue)

    def __getattr__(self, name: str) -> Any:
        """Anything else the value answers - ``at(0)``, a class member - the macro asks it."""
        return getattr(self.fValue, name)


#: What ``MakeProxy`` writes: ROOT's proxy class, whose members are read entry by entry.
#: The macro's file is included inside the class, as ROOT includes it, so that the names
#: the macro reads are the proxies the class holds.
_PROXY = """//////////////////////////////////////////////////////////
// This class has been automatically generated by
// xrdroot's TTree::MakeProxy for {tree}/{title}
// Called with option "{option}", as T->Process("{name}.h+") does
//////////////////////////////////////////////////////////

#ifndef {name}_h
#define {name}_h

#include <TSelector.h>
#include <TTreeReader.h>
#include <vector>

class {name} : public TSelector {{
public :
   TTreeReader fReader;   ///<!the tree the proxies read

   // One proxy per branch of the tree: what the branch holds in the entry being read.
{members}

// The macro's own functions, made the class's members as ROOT's proxy makes them, so
// that the names they read are the proxies above.
#include "{macro}"
{cut_include}

   {name}(TTree * /*tree*/ =0) : fReader() {{ }}
   ~{name}() {{ }}
   Int_t   Version() const {{ return 2; }}
   bool    Process(Long64_t entry);
   void    SetOption(const char *option) {{ fOption = option; }}
   void    SetObject(TObject *obj) {{ fObject = obj; }}
   void    SetInputList(TList *input) {{ fInput = input; }}
   TList  *GetOutputList() const {{ return fOutput; }}
}};

// A header's class is emitted only once a macro refers to it, as for MakeSelector's.
{name} *xrdroot_selector_keep({name} *selector) {{ return selector; }}

// What the macro's function returns is ROOT's proxy's histogram fill, in a histogram its
// option's binning describes; xrdroot's proxy calls that function once per entry and keeps
// no histogram, so a macro that wants one fills it itself.
inline bool {name}::Process(Long64_t entry) {{
   fReader.SetLocalEntry(entry);
{reads}
   {fills};
   return true;
}}

#endif
"""


def _proxy_name(branch: str) -> str:
    """The member ROOT's proxy names a branch: its path, its dots joined by ``_``."""
    made = branch.replace(".", "_").replace("[", "_").replace("]", "").rstrip("_")
    made = re.sub(r"[^0-9A-Za-z_]", "_", made)
    return f"_{made}" if not made or made[0].isdigit() else made


def _proxy_type(branch: Any) -> str | None:
    """What a proxy member of this branch is declared as, or ``None`` for a branch of objects.

    A number or a ``vector<T>`` is spelled with the type the branch holds, which is all a
    proxy member needs: what it is set to each entry answers every way a macro reads one.
    A branch of objects would need the class's own definition, which a header ROOT writes
    without that class's dictionary cannot carry - ROOT warns that the dictionary is
    missing here, and so does the comment this leaves in its place.
    """
    spelled = str(branch.classname)
    if _vector_element(spelled) is not None:
        return spelled
    leaves = [leaf for leaf in branch.leaves if not leaf.name.endswith("TObject")]
    if len(leaves) == 1 and leaves[0].typename in _NAMED:
        leaf = leaves[0]
        if getattr(leaf, "size", 1) > 1 or getattr(leaf, "counter", None) is not None:
            return f"std::vector<{leaf.typename}>"
        return str(leaf.typename)
    return None


def _branch_proxies(branch: Any) -> tuple[list[tuple[str, str]], list[str]]:
    """Extract proxy declarations from one branch, descending into split sub-branches."""
    if branch.children:
        members: list[tuple[str, str]] = []
        left: list[str] = []
        for child in branch.children:
            c_mem, c_left = _branch_proxies(child)
            members.extend(c_mem)
            left.extend(c_left)
        return members, left
    held = _proxy_type(branch)
    if held is not None:
        return [(f"{held} {_proxy_name(branch.name)}", str(branch.leaves[0].column))], []
    multi = [
        (f"{leaf.typename} {_proxy_name(str(leaf.column))}", str(leaf.column))
        for leaf in branch.leaves
        if leaf.typename in _NAMED and not leaf.name.endswith("TObject")
    ]
    return (multi, []) if multi else ([], [str(branch.name)])


def _friend_proxies(tree: Any) -> tuple[list[str], list[tuple[str, str]]]:
    """Nested friend structs and read-assignments for ``MakeProxy`` (``alias.branch``)."""
    decls: list[str] = []
    reads: list[tuple[str, str]] = []
    for alias, friend in getattr(tree, "_friends", ()):
        safe = _proxy_name(str(alias))
        leaves = _flat_leaves(_top(friend))
        if not leaves:
            continue
        fields = "\n".join(f"      {ctype} {member};" for member, ctype, _ in leaves)
        decls.append(f"   struct _Friend_{safe} {{\n{fields}\n   }};\n   _Friend_{safe} {safe};")
        for member, _, col in leaves:
            reads.append((f"{safe}.{member}", f"{alias}.{col}"))
    return decls, reads


def _proxies(tree: Any) -> tuple[list[tuple[str, str]], list[str]]:
    """Each branch's member name and column (including split/multi-leaf branches)."""
    members: list[tuple[str, str]] = []
    left: list[str] = []
    for branch in _top(tree):
        b_mem, b_left = _branch_proxies(branch)
        members.extend(b_mem)
        left.extend(b_left)
    return members, left


def make_proxy(tree: Any, classname: str, macro: str = "", cutfilename: str = "",
               option: str = "", maxUnrolling: int = 3) -> int:  # fmt: skip
    """``TTree::MakeProxy``: write ``Name.h``, the proxy class whose ``Process`` runs ``macro``.

    ROOT refuses a proxy that names no macro - it is that macro's function whose value
    each entry fills the histogram with - so a call without one is ROOT's error. A tree
    of leaves of numbers gets ROOT's own header (:mod:`.proxygen`), cut and all; one
    with branches of objects gets this simpler one, which reads each branch whole, and
    whose cut is out of scope - xrdroot reads a cut with ``TTree::Draw`` or a
    selector's ``Process`` instead.
    """
    from ..core.messages import Error

    if not macro:
        Error("TTreePlayer::MakeProxy", "A file name for the user script is required")
        return 0
    from . import proxygen

    if proxygen.writes(tree):
        written = proxygen.write_proxy(tree, str(macro), str(cutfilename or ""), str(classname),
                                       str(option))  # fmt: skip
        return 0 if written is None else 1
    _whole_proxy(
        tree, str(classname) or f"{tree.GetName()}Proxy", str(macro), str(cutfilename or ""),
        str(option),
    )
    return 1


def _proxy_members(tree: Any) -> tuple[str, str]:
    """Member declarations and per-entry reads for a whole-branch proxy header."""
    members, left = _proxies(tree)
    f_decls, f_reads = _friend_proxies(tree)
    declared = "\n".join([*(f"   {m};" for m, _ in members), *f_decls]) or "   // (no proxy)"
    if left:
        declared += (
            "\n   // No proxy for the branch(es) "
            + ", ".join(left)
            + ": a branch of objects needs its class's dictionary."
        )
    reads = "\n".join([
        *(f'   {m.rpartition(" ")[2]} = fTree->_proxy_value("{c}");' for m, c in members),
        *(f'   {t} = fTree->_proxy_value("{c}");' for t, c in f_reads),
    ])
    return declared, reads or "   // (nothing to read)"


def _whole_proxy(tree: Any, written: str, macro: str, cut: str, option: str) -> None:
    """xrdroot's own proxy header, ``written.h``: each branch read whole, entry by entry."""
    declared, reads = _proxy_members(tree)
    call = f"{Path(macro).stem}()"
    fills = f"if ({Path(cut).stem}()) {call}" if cut else call
    header = _PROXY.format(
        tree=tree.GetName(), title=_title(tree), option=option, name=written,
        macro=macro, cut_include=f'#include "{cut}"\n' if cut else "",
        members=declared, reads=reads, fills=fills,
    )  # fmt: skip
    Path(f"{written}.h").write_text(header, encoding="utf-8")


#: A quoted ``#include`` of a file of the macro's own, which ROOT looks for from the
#: current directory and the translator from beside the including file.
_LOCAL_INCLUDE = re.compile(r'^([ \t]*#[ \t]*include[ \t]+)"([^"]+)"', re.MULTILINE)


def _resolved(text: str, path: Path) -> str:
    """A macro's text with each of its own quoted includes made a full path.

    ROOT finds ``#include "generated_selectors/Tree.h"`` from the directory the macro runs
    in - which is where ``MakeSelector`` wrote the skeleton - while the translator searches
    beside the including file and then its own directories. A skeleton written into a
    directory of its own is therefore spelled out here, so that the macro reads the class
    ROOT would read.
    """
    def full(found: re.Match[str]) -> str:
        name = found.group(2)
        if Path(name).is_absolute() or (path.parent / name).is_file():
            return found.group(0)
        if Path(name).is_file():
            return f'{found.group(1)}"{Path(name).resolve()}"'
        return found.group(0)

    return _LOCAL_INCLUDE.sub(full, text)


def _macro(source: str, path: Path) -> dict[str, Any]:
    """A selector macro's names, built as ROOT builds them when ``Process`` loads the file.

    The translation is the interpreter's, through the provider a host installs, so that a
    tree needs no more of :mod:`xrdroot.pycint` than ``gROOT`` itself does.
    """
    run_source = plugins.lookup("interpreter.run_source")
    if run_source is None:
        raise UnsupportedFeatureError(
            "TTree::Process translates and runs the selector macro with xrdroot's C++ "
            "interpreter, and none is installed here; install xrdroot with its translator, "
            "or call the selector's methods from Python instead"
        )
    return dict(run_source(_resolved(source, path), str(path), call=False))


def _built(names: Mapping[str, Any], where: str) -> Any:
    """An instance of the selector the macro at ``where`` declares, named after its file."""
    stem = Path(where).name.split(".")[0]
    made = names.get(stem)
    if not isinstance(made, type) or not issubclass(made, TSelector):
        raise UnsupportedFeatureError(
            f"the selector {where} declares no class {stem} deriving from TSelector, which "
            f"is what TTree::Process runs; write one with TTree::MakeSelector, or name the "
            f"macro after the class it declares"
        )
    return made()  # ROOT makes it with no tree: ``Init`` is told one


def _plain(spelled: str) -> str:
    """A macro's path without ROOT's ``+``, ``++`` or ``+g``: built with ACLiC there, a macro
    translated here, so the compiled and the interpreted file are the same one."""
    return re.sub(r"\+{1,2}[a-zA-Z]*$", "", spelled)


def loaded(spelled: str) -> Any:
    """The selector the macro ``spelled`` declares, made."""
    path = Path(_plain(spelled))
    names = _macro(path.read_text(encoding="utf-8", errors="replace"), path)
    return _built(names, _plain(spelled))


def process(
    tree: Any, filename: Any, option: Any = "", nentries: int = -1, firstentry: int = 0
) -> int:
    """``TTree::Process``: run a selector, or a macro's, over the tree; its status comes back,
    or ``-1`` from one that aborted.

    ``Begin`` and ``SlaveBegin`` are called first, then ``Init`` - by the selector itself in
    ROOT's older ones - and ``Notify``, which is called again for every file a chain goes on
    to. ``Process`` is told the entry's number in its own file's tree.
    """
    chosen = filename if isinstance(filename, TSelector) else loaded(str(filename))
    last = tree.GetEntries() if int(nentries) < 0 else int(firstentry) + int(nentries)
    tree.LoadTree(int(firstentry))  # so that ``Notify`` is called of it once
    tree.SetNotify(chosen)
    try:
        chosen.SetOption(str(option))
        chosen.Begin(tree)
        chosen.SlaveBegin(tree)
        if chosen.Version() >= 2:
            chosen.Init(tree)
        chosen.Notify()
        _entries(tree, chosen, int(firstentry), last)
    finally:
        tree.SetNotify(None)
    return finished(chosen)


def finished(selector: Any) -> int:
    """The end of a selector's loop: its last two methods, unless it aborted, and its status."""
    if selector.GetAbort() == ABORT_PROCESS:
        return -1
    selector.SlaveTerminate()
    selector.Terminate()
    return int(selector.GetStatus())


def _entries(tree: Any, selector: Any, entry: int, last: int) -> None:
    """The loop: each entry up to ``last``, through any entry list, loaded and processed."""
    each = one_entry(selector)
    while entry < last and selector.GetAbort() != ABORT_PROCESS:
        number = tree.GetEntryNumber(entry)
        local = tree.LoadTree(number) if number >= 0 else -1
        if local < 0:
            return
        each(number, local)
        if selector.GetAbort() == ABORT_FILE:
            # ROOT steps past the file's end and then on, so the next one's first is missed.
            entry += tree.GetTree().GetEntries() - local
            selector.ResetAbort()
        entry += 1


def one_entry(selector: Any) -> Callable[[int, int], None]:
    """How ``selector`` is handed an entry, by its number in the chain and in its own tree.

    A skeleton reads through its ``TTreeReader``, which is moved to each entry here; the class
    ROOT's proxy generator writes has none, and its ``Process`` tells its own director.
    """
    reader = getattr(selector, "fReader", None)
    old = selector.Version() == 0

    def each(number: int, local: int) -> None:
        if reader is not None:
            reader.SetEntry(number)
        if not old:
            selector.Process(local)
        elif selector.ProcessCut(local):
            selector.ProcessFill(local)

    return each
