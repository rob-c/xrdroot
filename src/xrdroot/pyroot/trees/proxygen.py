"""ROOT's ``TTreeProxyGenerator``: the selector ``TTree::MakeProxy`` writes, word for word.

``MakeProxy("generatedSel", "script.C")`` - and ``TTree::Draw("script.C+")``,
which calls it - writes ``generatedSel.h``: a ``TSelector`` holding one proxy
per branch of the tree (``TFloatProxy px``, ``TArrayIntProxy hits`` ...), all
reading the entry a ``TBranchProxyDirector`` is told, with the script's own
file included inside the class, so that ``double script() { return px; }`` reads
the branch ``px``. Each entry ``Process`` fills ``htemp`` with what the script
returns - only when the cut script, if there is one, says yes - or, with option
``nohist``, just calls it. Six functions named after the script -
``script_Begin`` and its kin - are the hooks a script may define, and do
nothing unless it does.

The text is ROOT's, line for line, since a tutorial keeps the header it writes;
the proxies it names are :mod:`.proxies`, so that the translator reads the
header as it stands. This writes it for a tree of leaves of numbers or of text
- the branches ``AnalyzeOldBranch`` reads, one leaf each; for a branch of
objects, or of several leaves, ROOT nests a proxy class per class of the tree,
which is not written here (see :func:`writes`).
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

__all__: list[str] = []

#: The extensions ``WriteProxy`` looks for a header of the script's under, in its order.
HEADER_EXTENSIONS = (".h", ".hh", ".hpp", ".hxx", ".hPP", ".hXX")

#: ROOT's leaf types, whose names the proxy types are made from.
LEAF_TYPES = frozenset({"Bool_t", "Char_t", "UChar_t", "Short_t", "UShort_t", "Int_t", "UInt_t",
                        "Long_t", "ULong_t", "Long64_t", "ULong64_t", "Float_t", "Double_t",
                        "Float16_t", "Double32_t"})  # fmt: skip

#: A dimension of a leaf, ``[3]`` or ``[n]``.
DIMENSION = re.compile(r"\[([^\]]*)\]")


def writes(tree: Any) -> bool:
    """Is ``tree`` one whose proxy this writes: no friends, and every branch one leaf of
    numbers or of text?"""
    if getattr(tree, "_friends", None):
        return False
    return all(_plain(branch) for branch in tree._layout())


def _plain(branch: Any) -> bool:
    if branch.classname or branch.children or len(branch.leaves) != 1:
        return False
    leaf = branch.leaves[0]
    return not leaf.vector and leaf.typename in LEAF_TYPES


def _dimensions(leaf: Any) -> list[int]:
    """``AnalyzeOldLeaf``'s dimensions of a leaf, from its name and then its title: each a
    size, ``-1`` for ``[]`` and ``-2`` for one a variable counts."""
    found = []
    for text in (leaf.name, leaf.title):
        for size in DIMENSION.findall(text[text.find("[") :] if "[" in text else ""):
            found.append(-1 if not size else _leading_int(size))
    return found


def _leading_int(text: str) -> int:
    """``sscanf("%d")`` of a dimension: its number, or ``-2`` when it is a variable's name."""
    digits = re.match(r"\s*[-+]?\d+", text)
    return int(digits.group(0)) if digits else -2


def proxy_type(leaf: Any) -> str:
    """The proxy ``AnalyzeOldLeaf`` declares for a leaf: ``TFloatProxy``, ``TArrayIntProxy``,
    ``TArrayProxy<TArrayType<Float_t,3> >`` for an array of arrays."""
    shape = _dimensions(leaf)
    if not shape and leaf.text:  # a C string is an array of char
        shape = [-1]
    typename = str(leaf.typename)
    short = typename[: typename.rfind("_")] if "_" in typename else typename
    if not shape:
        return f"T{short}Proxy"
    if len(shape) == 1:
        return f"TArray{short}Proxy"
    inner = len(shape) - 2
    made = "TArrayProxy<" + "TMultiArrayType<" * inner + f"TArrayType<{typename},{shape[-1]}> "
    for at in range(inner, 0, -1):
        made += f",{shape[at]}> "
    return made + ">"


def data_name(name: str) -> str:
    """``TBranchProxyDescriptor``'s member name for a branch: a C++ name made of it."""
    made = name[:-1] if name.endswith(".") else name
    for each in ".:<>":
        made = made.replace(each, "_")
    if not made[:1].isalpha():
        made = "_" + made
    return made.replace(" ", "").replace("*", "st").replace("&", "rf")


def _descriptors(tree: Any) -> list[tuple[str, str, str]]:
    """Each top-level proxy: its type, its member's name and its branch's; a name met twice
    is ROOT's warning, and only its first branch is read directly."""
    from ..core.messages import Warning

    found: dict[str, tuple[str, str, str]] = {}
    for branch in tree._layout():
        leaf = branch.leaves[0]
        if leaf.name in found:
            Warning("TTreeProxyGenerator", "The branch name \"%s\" is duplicated. Only the first "
                    "instance \n\twill be available directly. The other instance(s) might be "
                    "available via their complete name\n\t(including the name of their mother "
                    "branche's name).", leaf.name)  # fmt: skip
            continue
        found[leaf.name] = (proxy_type(leaf), data_name(leaf.name), str(branch.name))
    return list(found.values())


def _search(script: str) -> str:
    """``WriteProxy``'s path for the script: its own directory, here, then ``-I``'s."""
    from ..core.system import gSystem

    directories = [d for d in str(gSystem.GetIncludePath()).replace("-I", " ").split() if d]
    return ":".join([os.path.dirname(script), ".", *directories])


def _found(search: str, name: str) -> bool:
    from ..core.system import gSystem

    return bool(gSystem.Which(search, name))


def _header_of(search: str, script: str) -> str:
    """The ``#include`` of a header named like the script, when there is one."""
    stem = script[: script.rfind(".")]
    for extension in HEADER_EXTENSIONS:
        if _found(search, stem + extension):
            return f'#include "{stem + extension}"\n'
    return ""


class _Proxy:
    """What ``WriteProxy`` is writing: the class, the scripts and the tree's proxies."""

    def __init__(self, tree: Any, script: str, cut: str, prefix: str, option: str) -> None:
        self.tree, self.script, self.cut = tree, script, cut
        base = os.path.basename(prefix)
        self.classname = base[: base.rfind(".")] if "." in base else base
        self.header = prefix if "." in base else prefix + ".h"
        self.function = os.path.basename(script[: script.rfind(".")])
        self.cut_function = os.path.basename(cut[: cut.rfind(".")]) if cut else ""
        self.nohist = "nohist" in option
        self.proxies = _descriptors(tree)
        self.width = max([2, *(len(kind) + 2 for kind, _, _ in self.proxies)])

    def text(self, headers: str) -> str:
        return "".join([self._banner(), self._prologue(headers), self._interface(),
                        self._class(), self._definitions()])  # fmt: skip

    def _banner(self) -> str:
        from ..core.timing import TDatime
        from ..core.troot import gROOT
        from .chain import TChain

        tree = self.tree
        lines = ["/" * 73 + "\n", "//   This class has been automatically generated \n",
                 f"//   (at {TDatime().AsString()} by ROOT version {gROOT.GetVersion()})\n"]
        if isinstance(tree, TChain):
            lines.append(f"//   from TChain {tree.GetName()}/{tree.GetTitle()}\n")
        else:
            lines.append(f"//   from TTree {tree.GetName()}/{tree.GetTitle()}\n")
            lines.append(f"//   found on file: {_file_name(tree)}\n")
        return "".join([*lines, "/" * 73 + "\n", "\n\n"])

    def _prologue(self, headers: str) -> str:
        name = self.classname
        return (
            f"#ifndef {name}_h\n#define {name}_h\n\n"
            "#define R__BRANCHPROXY_GENERATOR_VERSION 2\n\n"
            "// ROOT headers needed by the proxy\n"
            + "".join(f"#include <{each}.h>\n" for each in (
                "TROOT", "TChain", "TFile", "TPad", "TH1", "TSelector", "TBranchProxy",
                "TBranchProxyDirector", "TBranchProxyTemplate", "TFriendProxy"))
            + "using namespace ROOT::Internal;\nusing ROOT::Detail::TBranchProxy;\n\n"
            "// forward declarations needed by this particular proxy\n\n\n"
            f"// Header needed by this particular proxy\n{headers}\n\n"
        )  # fmt: skip

    def _interface(self) -> str:
        f = self.function
        return (
            f"class {f}_Interface {{\n"
            f"   // This class defines the list of methods that are directly used by "
            f"{self.classname},\n"
            "   // and that can be overloaded in the user's script\n"
            "public:\n"
            f"   void {f}_Begin(TTree*) {{}}\n"
            f"   void {f}_SlaveBegin(TTree*) {{}}\n"
            f"   bool {f}_Notify() {{ return true; }}\n"
            f"   bool {f}_Process(Long64_t) {{ return true; }}\n"
            f"   void {f}_SlaveTerminate() {{}}\n"
            f"   void {f}_Terminate() {{}}\n"
            "};\n\n\n"
        )

    def _class(self) -> str:
        name, width = self.classname, self.width
        members = "".join(f"   {kind:<{width}} {member};\n" for kind, member, _ in self.proxies)
        made = "".join(f',\n      {member:<{width}}(&fDirector,"{branch}")'
                       for _, member, branch in self.proxies)  # fmt: skip
        cut = f'#include "{self.cut}"\n' if self.cut else ""
        return (
            f"class {name} : public TSelector, public {self.function}_Interface {{\n"
            "public :\n"
            "   TTree          *fChain;         ///<!pointer to the analyzed TTree or TChain\n"
            "   TH1            *htemp;          ///<!pointer to the histogram\n"
            "   TBranchProxyDirector fDirector; ///<!Manages the proxys\n\n"
            "   // Optional User methods\n"
            "   TClass         *fClass;    // Pointer to this class's description\n"
            "\n   // Proxy for each of the branches, leaves and friends of the tree\n"
            f"{members}\n\n"
            f"   {name}(TTree *tree=0) : \n"
            "      fChain(0),\n      htemp(0),\n      fDirector(tree,-1),\n"
            f'      fClass                (TClass::GetClass("{name}")){made}\n'
            "      { }\n"
            f"   ~{name}() override;\n"
            "   Int_t   Version() const override {return 1;}\n"
            "   void    Begin(::TTree *tree) override;\n"
            "   void    SlaveBegin(::TTree *tree) override;\n"
            "   void    Init(::TTree *tree) override;\n"
            "   bool    Notify() override;\n"
            "   bool    Process(Long64_t entry) override;\n"
            "   void    SlaveTerminate() override;\n"
            "   void    Terminate() override;\n\n"
            f"   ClassDefOverride({name},0);\n\n\n"
            "//inject the user's code\n"
            f'#include "{self.script}"\n{cut}'
            "};\n\n#endif\n\n\n"
            f"#ifdef __ROOTCLING__\n#pragma link C++ class {name};\n#endif\n\n\n"
        )  # fmt: skip

    def _filled(self) -> str:
        """The line of ``Process`` that runs the script: into ``htemp``, under the cut."""
        call = f"{self.function}()" if self.nohist else f"htemp->Fill({self.function}())"
        return f"   if ({self.cut_function}()) {call};\n" if self.cut else f"   {call};\n"

    def _definitions(self) -> str:
        name, f = self.classname, self.function
        title = f"{self.script} {{{self.cut}}}" if self.cut else self.script
        return (
            f"inline {name}::~{name}() {{\n   // destructor. Clean up helpers.\n\n}}\n\n"
            f"inline void {name}::Init(TTree *tree)\n{{\n"
            "//   Set branch addresses\n   if (tree == 0) return;\n   fChain = tree;\n"
            "   fDirector.SetTree(fChain);\n   if (htemp == 0) {\n"
            "      htemp = fDirector.CreateHistogram(GetOption());\n"
            f'      htemp->SetTitle("{title}");\n'
            "      fObject = htemp;\n   }\n}\n\n"
            f"bool {name}::Notify()\n{{\n"
            "   // Called when loading a new file.\n   // Get branch pointers.\n"
            f"   fDirector.SetTree(fChain);\n   {f}_Notify();\n   \n   return true;\n}}\n   \n"
            f"\ninline void {name}::Begin(TTree *tree)\n{{\n"
            "   // The Begin() function is called at the start of the query.\n"
            "   // The tree argument is deprecated.\n\n"
            f"   TString option = GetOption();\n   {f}_Begin(tree);\n\n}}\n"
            f"\ninline void {name}::SlaveBegin(TTree *tree)\n{{\n"
            "   // The SlaveBegin() function is called after the Begin() function.\n"
            "   // The tree argument is deprecated.\n\n"
            f"   Init(tree);\n\n   {f}_SlaveBegin(tree);\n\n}}\n\n"
            f"inline bool {name}::Process(Long64_t entry)\n{{\n"
            + PROCESS_COMMENT
            + f"   fDirector.SetReadEntry(entry);\n{self._filled()}"
            f"   {f}_Process(entry);\n   return true;\n\n}}\n\n"
            f"inline void {name}::SlaveTerminate()\n{{\n"
            "   // The SlaveTerminate() function is called after all entries or objects\n"
            f"   // have been processed.\n   {f}_SlaveTerminate();\n}}\n\n"
            f"inline void {name}::Terminate()\n{{\n"
            "   // Function called at the end of the event loop.\n"
            "   htemp = (TH1*)fObject;\n"
            "   Int_t drawflag = (htemp && htemp->GetEntries()>0);\n   \n"
            '   if (gPad && !drawflag && !fOption.Contains("goff") '
            '&& !fOption.Contains("same")) {\n'
            "      gPad->Clear();\n   } else {\n"
            '      if (fOption.Contains("goff")) drawflag = false;\n'
            "      if (drawflag) htemp->Draw(fOption);\n   }\n"
            f"   {f}_Terminate();\n}}\n"
        )  # fmt: skip


#: What ROOT's generated ``Process`` says of itself, before its two lines of work.
PROCESS_COMMENT = """\
   // The Process() function is called for each entry in the tree to be processed.
   // The entry argument specifies which entry in the currently loaded tree is to be processed.
   // It can be passed to either TTree::GetEntry() or TBranch::GetEntry()
   // to read either all or the required parts of the data.
   //
   // This function should contain the "body" of the analysis. It can contain
   // simple or elaborate selection criteria, run algorithms on the data
   // of the event and typically fill histograms.

   // WARNING when a selector is used with a TChain, you must use
   //  the pointer to the current TTree to call GetEntry(entry).
   //  The entry is always the local entry number in the current tree.
   //  Assuming that fChain is the pointer to the TChain being processed,
   //  use fChain->GetTree()->GetEntry(entry).


"""


def _file_name(tree: Any) -> str:
    """The file a tree is in, as ``WriteProxy`` names it, or ROOT's words for none."""
    directory = tree.GetDirectory()
    found = getattr(directory, "GetFile", None)
    held = found() if callable(found) else None
    return str(held.GetName()) if held is not None else "Memory Directory"


def write_proxy(tree: Any, script: str, cut: str, prefix: str, option: str) -> str | None:
    """``TTreeProxyGenerator::WriteProxy``: write the proxy, and the header's name - or say
    what is missing, as ROOT does, and write nothing.

    A header there already is left alone when all that differs is the line with the
    date, so that a second draw of the same script does not build it again.
    """
    from ..core.messages import Error

    search = _search(script)
    if not _found(search, script):
        Error("WriteProxy", "Can not find the user's script: %s", script)
        return None
    if cut and not _found(f"{os.path.dirname(cut)}:.:{search}", cut):
        Error("WriteProxy", "Can not find the user's cut script: %s", cut)
        return None
    if "." not in script:
        Error("WriteProxy", "User's script (%s) has no extension! Nothing will be written.",
              script)  # fmt: skip
        return None
    made = _Proxy(tree, script, cut, prefix, option)
    headers = _header_of(search, script) + (_header_of(search, cut) if cut else "")
    text = made.text(headers)
    target = Path(made.header)
    if not (target.is_file() and _undated(target.read_text(errors="replace")) == _undated(text)):
        target.write_text(text, encoding="utf-8")
    return made.header


def _undated(text: str) -> list[str]:
    return [line for line in text.splitlines() if "by ROOT version" not in line]


#: What makes an expression with a dot in it a formula rather than a file to run.
FORMULA_WORDS = ("Alt$", "Entries$", "LocalEntries$", "Length$", "Entry$", "LocalEntry$", "Min$",
                 "Max$", "MinIf$", "MaxIf$", "Iteration$", "Sum$", ">", "<")  # fmt: skip


def _a_file(text: str) -> bool:
    """Does ``text`` name a file ``TTree::Draw`` runs, rather than a formula?"""
    from ..core.system import gSystem

    return not any(word in text for word in FORMULA_WORDS) and gSystem.IsFileInIncludePath(text)


def draw_script(tree: Any, varexp: str, selection: str, option: str, nentries: int,
                firstentry: int) -> int | None:  # fmt: skip
    """``TTreePlayer::DrawSelect`` given a file to run: ``TTreePlayer::DrawScript``'s count of
    the entries processed, or ``None`` for a draw of formulas.

    ``Draw("script.C+")`` writes the proxy ``generatedSel.h`` (:func:`write_proxy`) and
    processes the tree with it, so the histogram filled is what the script returns for
    each entry; a selection is then a cut script, and both must be files.
    """
    from ..core.messages import Error

    if "." in varexp and _a_file(varexp):
        if selection and not _a_file(selection):
            Error("TTreePlayer::DrawSelect", "Drawing using a C++ file currently requires "
                  "that both the expression and the selection are files\n\t\"%s\" is not a "
                  "file", selection)  # fmt: skip
            return 0
        return _draw_script(tree, varexp, selection, option, nentries, firstentry)
    if selection and _a_file(selection):
        Error("TTreePlayer::DrawSelect", "Drawing using a C++ file currently requires that "
              "both the expression and the selection are files\n\t\"%s\" is not a file",
              varexp)  # fmt: skip
        return 0
    return None


def _draw_script(tree: Any, varexp: str, selection: str, option: str, nentries: int,
                 firstentry: int) -> int:  # fmt: skip
    from ..core.messages import Info, Warning
    from ..core.system import gSystem
    from .selector import make_proxy

    script, mode = gSystem._aclic_split(varexp)
    cut = gSystem._aclic_split(selection)[0] if selection else ""
    if not make_proxy(tree, "generatedSel", script, cut, option, 3):
        return -1
    if not mode:
        Warning("TTreePlayer::DrawScript", "TTreeProxy does not work in interpreted mode yet. "
                "The script will be compiled.")  # fmt: skip
        mode = "+"
    Info("TTreePlayer::DrawScript", "Will process tree/chain using %s", f"generatedSel.h{mode}")
    return int(tree.Process(f"generatedSel.h{mode}", option, nentries, firstentry))
