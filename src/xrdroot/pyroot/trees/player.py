"""``Draw``, ``Scan``, ``Print`` and ``Show``: ROOT's ``TTreePlayer``, over xrdroot's.

``Draw`` and ``Scan`` are :meth:`xrdroot.TTree.draw` and ``scan`` with
ROOT's arguments - ``varexp, selection, option, nentries, firstentry`` - and
ROOT's return value, the number of entries (or fills) selected. What ``Draw``
fills is put in ``gDirectory`` under its name (``htemp`` unless ``>>name``
says otherwise), handed to the current pad unless the option says ``goff``,
and a ``varexp`` of ``>>name`` alone fills an entry list with the entries
the selection keeps, as ``TTree::Draw(">>elist", cut, "entrylist")`` does.
"""

from __future__ import annotations

import fnmatch
import io
import re
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import numpy as np

from ...drawspec import split_names
from ...errors import UnsupportedFeatureError
from ...formula import FormulaError
from ...jagged import Jagged
from ...limits import DBL_MAX
from ...stdio import executed, unflushed, unflushed_call
from ..binding import handlers
from ..core.references import session_identifiers
from ..core.reflection import _undictionaried
from ._base import _BackRef, hooks
from .batch import Batch
from .core import as_root_reads
from .friends import _Friends
from .layout import held_typename
from .printing import element_lines, show_lines, tree_lines
from .store import memory_tree

__all__ = ["_Player", "MAX_ENTRIES", "TTreePlayer"]

#: ``TTree::kMaxEntries``: the ``nentries`` that means all of them.
MAX_ENTRIES = 1_000_000_000_000_000_000
#: The settings ``Scan``'s option can carry: ROOT lowercases the option and reads each
#: ``name=value`` out of it, ``col=`` being the ``printf`` conversions one per column.
SCAN_OPTIONS = re.compile(r"(colsize|precision)=(\d+)")
SCAN_COLUMNS = re.compile(r"col=([0-9a-z#.:]*)")


def _count(nentries: int) -> int | None:
    return None if nentries >= MAX_ENTRIES or nentries < 0 else int(nentries)


def _scan_settings(option: str) -> tuple[dict[str, int], list[str] | None]:
    """``colsize=``, ``precision=`` and ``col=`` as ``TTreePlayer::Scan`` reads them."""
    lowered = str(option or "").lower()
    found = dict(SCAN_OPTIONS.findall(lowered))
    columns = SCAN_COLUMNS.search(lowered)
    conversions = None if columns is None else columns.group(1).split(":")
    return {key: int(value) for key, value in found.items()}, conversions


def _entries_before(varexp: str, registry: Any) -> float:
    """The entries a histogram has that ``>>+name`` adds to - to count the fills by. ``>>name``
    starts it again, so whatever it had, all it has afterwards is what the draw filled."""
    from ...drawspec import target

    found = target(varexp)
    held = registry.get(found.name) if found.add and found.name is not None else None
    return float(getattr(held, "entries", 0.0))


def _picture(option: str, parts: int) -> str | None:
    """What a draw of more than three expressions makes: nothing with ``goff``, parallel
    coordinates with ``para`` or ``candle``, the OpenGL data set with ``gl5d`` of five;
    ``None`` for a picture that is not drawn here."""
    if "goff" in option:
        return "goff"
    if "para" in option or "candle" in option:
        return "para"
    return "gl5d" if "gl5d" in option and parts == 5 else None


def _refuse_picture(text: str) -> None:
    from ...errors import UnsupportedFeatureError

    raise UnsupportedFeatureError(
        f"{text!r} draws more than three variables at once, and a picture of them is not "
        f"drawn here; draw with option para for parallel coordinates, candle for a box plot of "
        f"each, or goff and use GetVal(i)"
    )


def _write_scan(scan_file: str, output: str) -> None:
    """Write redirected ``TTree::Scan`` output without the trailing ``==> N selected`` line."""
    from pathlib import Path

    body = "\n".join(line for line in output.splitlines() if not line.startswith("==>"))
    Path(scan_file).write_text(body + "\n", encoding="utf-8")


@contextmanager
def _scan_sink(player: TTreePlayer | None) -> Iterator[Any]:
    """Where ``Scan`` writes: the output, as ROOT's ``printf`` does, or - redirected by the
    tree's player - the file it names, once the table is whole.

    No method of the tree's: what makes a context manager is ``contextlib``'s code, and an
    ntuple with a method that is not xrdroot's own is not read in one batch.
    """
    if player is None or not (player._scan_redirect and player._scan_file):
        with unflushed():
            yield sys.stdout
        return
    table = io.StringIO()
    yield table
    _write_scan(player._scan_file, table.getvalue())


class TTreePlayer:
    """``TTreePlayer``: player facade holding scan redirection settings for a tree."""

    _tree: _BackRef[Any] = _BackRef("tree")

    def __init__(self, tree: Any = None) -> None:
        self._tree = tree
        self._scan_redirect = False
        self._scan_file = ""

    def SetScanRedirect(self, on: bool = False) -> None:
        self._scan_redirect = bool(on)

    def GetScanRedirect(self) -> bool:
        return self._scan_redirect

    def SetScanFileName(self, name: Any) -> None:
        self._scan_file = str(name)

    def GetScanFileName(self) -> str:
        return self._scan_file


class _Player(_Friends):
    """What a tree draws, scans and prints."""

    def GetPlayer(self) -> TTreePlayer:
        """``TTree::GetPlayer()``: return the player facade controlling ``Scan`` redirection."""
        player: TTreePlayer | None = getattr(self, "_tree_player", None)
        if player is None:
            player = TTreePlayer(self)
            self._tree_player = player
        return player

    def _view(self, text: str = "", *, scan: bool = False) -> Any:
        """What is drawn and scanned: every entry, or the ones the entry list names - and of
        those, when ``text`` reads a friend with an index, the ones that friend has. What
        draws and scans is ROOT's ``TTreePlayer``, a plugin."""
        handlers("TVirtualTreePlayer")
        backing = self._backing()
        if self._entry_list is None:
            return self._matched(backing, text, scan)
        from .copying import subset

        return subset(backing, self._listed(), self._name or "tree", self._listed_elements())

    def Draw(  # type: ignore[override]  # TTree::Draw takes a tree's arguments, not TObject's
        self,
        varexp: str,
        selection: str = "",
        option: str = "",
        nentries: int = MAX_ENTRIES,
        firstentry: int = 0,
    ) -> int:
        """``TTree::Draw``: fill a histogram, profile or graph; how many were selected.

        An expression the formula cannot compile is no end of the program in ROOT:
        ``TTreeFormula::Compile`` says which piece it could not read,
        ``TSelectorDraw::AbortProcess`` says the variables failed, and ``Draw`` answers ``-1``
        for the rows it selected, so the macro goes on to its next draw.
        """
        text = str(varexp).strip()
        selection, option = str(selection or ""), str(option or "")
        try:
            return self._draw(text, selection, option, nentries, int(firstentry))
        except FormulaError as refused:
            _abort_process(refused, text, selection)
            return -1

    def _draw(self, text: str, selection: str, option: str, nentries: int, firstentry: int) -> int:
        """The draw itself: what :meth:`Draw` hands its arguments on to."""
        special = self._special_draw(text, selection, option, nentries, firstentry)
        if special is not None:
            return special
        from . import scatter

        if scatter.wanted(text, option):
            selected = scatter.draw(
                self, text, selection, option, _count(nentries), int(firstentry)
            )
            if selected is not None:
                return selected
        registry = hooks.registry()
        before = _entries_before(text, registry)
        made = self._view(f"{text} {selection}").draw(
            text,
            selection,
            option,
            entries=_count(nentries),
            first_entry=int(firstentry),
            histograms=registry,
            aliases=self._selection_aliases(),
            weight=None if self._weight == 1 else self._weight,
            estimate=self._estimate,
        )
        if "goff" not in option.lower():
            hooks.draw(hooks.wrap(made), option)
        self._draw_histogram = hooks.wrap(made)
        self._drawn: Any = (text, selection, _count(nentries), int(firstentry))
        return int(getattr(made, "selected", made.entries - before))

    def _special_draw(
        self, text: str, selection: str, option: str, nentries: int, firstentry: int
    ) -> int | None:
        """``Draw(">>list")``, and ``Draw("hpx.GetRMS()")`` of methods of whole objects;
        ``None`` for any other expression."""
        if text.startswith(">>"):
            return self._draw_list(text[2:].strip(), selection, option, nentries, firstentry)
        from .proxygen import draw_script

        scripted = draw_script(self, text, selection, option, nentries, firstentry)
        if scripted is not None:
            return scripted
        parts = len(split_names(text.split(">>")[0]))
        if parts > 3 or (parts > 1 and _picture(option.lower(), parts) == "para"):
            return self._draw_values(text, selection, option, _count(nentries), firstentry)
        from .methods import method_draw

        return method_draw(self, text, selection, option, _count(nentries), firstentry)

    def _drawn_values(self, axis: int) -> Any:
        """The values the last ``Draw`` computed for its ``axis``-th expression, as ``GetV1``
        and its kin hand them back: one per entry the selection kept."""
        drawn = getattr(self, "_drawn", None) or []
        if isinstance(drawn, tuple):  # worked out the first time they are asked for
            drawn = self._drawn = self._evaluated(*drawn)
        return drawn[axis] if axis < len(drawn) else None

    def _evaluated(self, text: str, selection: str, count: int | None, first: int) -> list[Any]:
        """Each expression a ``Draw`` drew, for the rows its selection kept.

        The selection is asked for as well as the drawn expressions, and dropped again:
        a selection over a collection keeps *elements*, one per row the draw made, and
        a column that is one value per entry has to be repeated to those rows before it
        is the array ROOT hands back from ``GetV1`` and its kin.
        """
        parts = split_names(text.split(">>")[0])
        cut = selection or None
        batches = list(self._view(f"{text} {selection}").iterate(
            parts, entry_start=first, entry_stop=_stop(first, count), cut=cut,
            aliases=self._selection_aliases(),
        ))  # fmt: skip
        widths = [_row_widths(batch) for batch in batches]
        return [_joined_values(batches, part, widths) for part in parts]

    def _draw_values(
        self, text: str, selection: str, option: str, count: int | None, first: int
    ) -> int:
        """A draw of more than three expressions: each one's values kept for ``GetVal(i)``,
        and how many entries the selection kept - as ROOT keeps them - drawn as parallel
        coordinates with ``para``, and with ``gl5d`` as the five variables OpenGL draws."""
        lowered = option.lower()
        picture = _picture(lowered, len(split_names(text.split(">>")[0])))
        if picture is None:
            _refuse_picture(text)
        values = self._evaluated(text, selection, count, first)
        self._drawn = values
        if picture == "para":
            from ..graphics.parallel import drawn_from

            entries = self._evaluated("Entry$", selection, count, first)[0]
            shown = "candle" if "candle" in lowered else ""
            parts = split_names(text.split(">>")[0])
            drawn_from(self, parts, values, selection, entries, shown)
        elif picture == "gl5d":
            from ..graphics.gl5d import TGL5DDataSet

            TGL5DDataSet(self).Draw(option)
        return 0 if not values else len(values[0])

    def GetVal(self, index: int) -> Any:
        """``GetVal(i)``: the values the last ``Draw`` computed for its ``i``-th expression."""
        return self._drawn_values(int(index))

    def GetHistogram(self) -> Any:
        """The histogram booked by the last Draw, including a scatter's empty frame."""
        return getattr(self, "_draw_histogram", None)

    def GetV1(self) -> Any:
        return self._drawn_values(0)

    def GetV2(self) -> Any:
        return self._drawn_values(1)

    def GetV3(self) -> Any:
        return self._drawn_values(2)

    def GetV4(self) -> Any:
        return self._drawn_values(3)

    def GetSelectedRows(self) -> int:
        values = self._drawn_values(0)
        return 0 if values is None else len(values)

    def GetMinimum(self, columname: Any = "") -> float:
        """``TTree::GetMinimum``: the smallest value the leaf ``columname`` holds, over the tree.

        >>> t = TTree("t", ""); x = np.zeros(1); t.Branch("x", x, "x/D")   # doctest: +SKIP
        >>> t.GetMinimum("x")                                            # doctest: +SKIP
        """
        return self._extreme(str(columname), smallest=True)

    def GetMaximum(self, columname: Any = "") -> float:
        """``TTree::GetMaximum``: the largest value the leaf ``columname`` holds, over the tree."""
        return self._extreme(str(columname), smallest=False)

    def _extreme(self, columname: str, smallest: bool) -> float:
        """ROOT's ``GetMinimum`` and ``GetMaximum``, which read a leaf and nothing else.

        ROOT finds a *leaf* called ``columname`` - not an expression, and not the
        members of a split object - and answers 0 for a name it finds none of,
        which is what a typo looks like here too. It walks the entries the tree's
        own entry list selects, taking every element of a leaf that holds
        several, and compares strictly, so a NaN is never the answer it gives;
        with nothing read the answer stays at the largest or smallest double.
        """
        owner, leaf = self._leaf(columname)
        if leaf is None:
            return 0.0  # ROOT's GetLeaf finds no leaf, and its minimum is 0
        if leaf.text:
            raise UnsupportedFeatureError(
                f"{columname!r} holds text, and ROOT's GetMinimum reads a leaf's value as a "
                f"number; compare the strings in a selection, or read the column with "
                f"arrays() and pick the smallest of it yourself"
            )
        rows = None if self._entry_list is None else self._listed()
        values = owner._backing().arrays([leaf.column], entries=rows)[leaf.column]
        numbers = np.asarray(getattr(values, "content", values), dtype=np.float64).ravel()
        numbers = numbers[~np.isnan(numbers)]
        if not len(numbers):
            return DBL_MAX if smallest else -DBL_MAX
        return float(numbers.min() if smallest else numbers.max())

    def _leaf(self, columname: str) -> tuple[Any, Any]:
        """The tree a leaf of that name belongs to, and the leaf.

        ROOT's ``GetLeaf`` looks through the tree and then through its friends, so a
        friend's ``y`` is an extreme of the tree it was added to, read at the same
        entry numbers.
        """
        for tree in (self, *[friend for _, friend in self._friends]):
            found = next((leaf for leaf in tree._leaves() if leaf.name == columname), None)
            if found is not None:
                return tree, found
        return None, None

    def _draw_list(
        self, name: str, selection: str, option: str, nentries: int, firstentry: int
    ) -> int:
        """``Draw(">>elist", cut)``: the entries the cut keeps, as a ``TEntryList``.

        With the ``entrylistarray`` option the list is a ``TEntryListArray``, which also says
        which element of each entry's collection the cut kept: a cut over elements throws
        some of them away and keeps the entry, so a list of the entries alone would draw
        back elements the cut had dropped.
        """
        from .entrylist import TEntryList, TEntryListArray

        adding = name.startswith("+")
        name = name.lstrip("+").strip()
        listing = "entrylistarray" in option.lower()
        kept, elements = self._passing(selection, nentries, firstentry, listing)
        if self._entry_list is not None:
            listed = self._listed()
            kept = [int(listed[row]) for row in kept]
            if elements is not None and self._listed_elements() is not None:
                raise UnsupportedFeatureError(
                    "an array entry list drawn into a tree that is read through another "
                    "entry list is not supported: the elements the two keep are numbered "
                    "in different views of the tree; draw the list on the tree itself, or "
                    "clear the list the tree already has"
                )
        registry = hooks.registry()
        found = registry.get(name) if adding else None
        if isinstance(found, TEntryList):
            made = found
        else:
            made = TEntryListArray(name, selection) if listing else TEntryList(name, selection)
        self._enter_in(made, kept, elements)
        registry[name] = made
        return len(kept)

    def _passing(
        self, selection: str, nentries: int, firstentry: int, listing: bool
    ) -> tuple[list[int], dict[int, Any] | None]:
        """The entries a draw into a list keeps, and - when the list is an array list - which
        elements of each of them the cut kept."""
        if not listing or not selection:
            return self._kept(selection, nentries, firstentry), None
        from ...formula.select import passing

        stop = None if _count(nentries) is None else firstentry + int(nentries)
        kept, elements = passing(
            self._view(), selection, firstentry, stop, aliases=self._selection_aliases()
        )
        return [int(entry) for entry in kept], elements

    def _kept(self, selection: str, nentries: int, firstentry: int) -> list[int]:
        """The entries ``selection`` keeps, of ``nentries`` from ``firstentry``."""
        stop = None if _count(nentries) is None else firstentry + int(nentries)
        return [
            int(entry)
            for batch in self._view().iterate(
                ["Entry$"],
                entry_start=firstentry,
                entry_stop=stop,
                cut=selection or None,
                aliases=self._selection_aliases(),
            )
            for entry in batch["Entry$"]
        ]

    def Project(
        self,
        hname: str,
        varexp: str,
        selection: str = "",
        option: str = "",
        nentries: int = MAX_ENTRIES,
        firstentry: int = 0,
    ) -> int:
        """``TTree::Project``: the named histogram filled with what ``Draw`` would draw."""
        return self.Draw(f"{varexp}>>{hname}", selection, f"goff{option}", nentries, firstentry)

    def Scan(
        self,
        varexp: str = "",
        selection: str = "",
        option: str = "",
        nentries: int = MAX_ENTRIES,
        firstentry: int = 0,
    ) -> int:
        """``TTree::Scan``: print ROOT's table of values; how many entries it selected."""
        settings, conversions = _scan_settings(option)
        with _scan_sink(getattr(self, "_tree_player", None)) as sink:
            text = self._view(f"{varexp} {selection}", scan=True).scan(
                self._scan_names(varexp),
                str(selection or ""),
                titles=self._scan_titles(varexp),
                entries=_count(nentries),
                first_entry=int(firstentry),
                width=settings.get("colsize"),
                precision=settings.get("precision"),
                conversions=conversions,
                file=sink,
                aliases=self._selection_aliases(),
                on_error=_column_refused,
            )
        if selection:  # a formula of its own, which ROOT has cling compile a line for
            executed()
        found = re.search(r"==> (\d+) selected", text)
        if found is not None:
            return int(found.group(1))
        return len({line.split("*")[1] for line in text.splitlines()[3:-1] if "*" in line})

    def _scan_names(self, varexp: Any) -> str:
        """``*`` as ROOT expands it: each branch, a whole object's members under its name.

        A branch the file wrote as one object - not split - is scanned member by member,
        each named for the branch it came from, ``obj.x``; a member whose class nothing has
        a dictionary of is left out, because ROOT cannot ask it for a value - it warns that
        once as the file is read, which the reader here does too.
        """
        if str(varexp or "*") != "*":
            return str(varexp or "")
        return ":".join(expression for expression, _ in self._scan_pairs())

    def _scan_titles(self, varexp: Any) -> list[str] | None:
        """What ``Scan``'s header prints for each column, when that is not the expression.

        ROOT titles each column with its formula's leaf name, which qualifies a plain branch
        with the leaf it carries: ``value.value``, printed ``value.val`` at nine characters,
        where the expression evaluated is ``value``. A table named by the caller prints what
        the caller wrote.
        """
        if str(varexp or "*") != "*":
            return None
        return [title for _, title in self._scan_pairs()]

    def _scan_pairs(self) -> list[tuple[str, str]]:
        """``*`` as ROOT expands it: each column's expression, and the title it prints under."""
        source = self._backing()
        groups = set(source.groups())
        members = _split_members(source, groups)
        found: list[tuple[str, str]] = []
        for name, branch in source.branches.items():
            found.extend(_scanned_columns(name, branch, groups, members, source.unreadable))
        return found

    def Print(self, option: str = "") -> None:
        """``TTree::Print``: the tree, then every branch, in ROOT's table."""
        layout = self._layout()
        record, packed = self._record(layout)
        regrown = getattr(self._source, "regrown", 0) if self._tree_key is not None else 0
        lines = tree_lines(
            self._name,
            self._title,
            self.GetEntries(),
            layout,
            self._tree_key,
            record,
            packed,
            regrown,
        )
        wanted = str(option or "")
        pattern = wanted if wanted and wanted not in ("all", "toponly") else "*"
        count = 0
        for branch in layout:
            if fnmatch.fnmatchcase(branch.name, pattern):
                more, count = element_lines(self._named_types(branch), count)
                lines.extend(more)
            else:
                count += len(branch.walk())
        print("\n".join(lines))

    @unflushed_call
    def Show(self, entry: int = -1, lenmax: int = 20) -> None:
        """``TTree::Show``: every leaf's values in one entry - the last read, unless told."""
        from ..core.messages import Error

        if entry == self._read_entry == -1 and self._show_current():
            return
        at = max(self._read_entry, 0) if entry == -1 else int(entry)
        if not 0 <= at < self.GetEntries():
            Error("TTree::Show()", "Cannot read entry %lld (entry does not exist)", at)
            return
        if entry != -1:
            self.GetEntry(at)
        self._read_entry = at
        self._show_entry(at, self._batch)

    def _show_current(self) -> bool:
        row = self._store.current() if self._store is not None else None
        if row is None:
            return False
        tree = as_root_reads(memory_tree("tree", lambda out: row.write(out, "tree", "")))
        live = Batch(lambda: tree)
        live.columns = row.leaf_columns()
        self._show_entry(-1, live)
        return True

    def _show_entry(self, at: int, batch: Batch) -> None:
        index = max(0, at)
        leaves = [
            (
                self._spelled(branch, leaf),
                self._shown(top.name, branch.name, index, batch.value(leaf.column, index)),
            )
            for top in self._layout()
            for branch in top.walk()
            if branch.btype not in NODES  # a base or an object split: ROOT gives it no leaf
            for leaf in branch.leaves
            if self._active(leaf.column) and leaf.size >= 0  # ``GetLen``, as ``Show`` asks it
        ]
        print("\n".join(show_lines(at, leaves)))

    def _named_types(self, branch: Any) -> Any:
        """``branch`` and those under it, each leaf with its member's type; a base and an object
        split have no leaf in ROOT, so nothing to type."""
        leaves = [self._spelled(branch, leaf) for leaf in branch.leaves]
        leaves = [] if branch.btype in NODES and branch.children else leaves
        children = tuple(self._named_types(child) for child in branch.children)
        return branch._replace(leaves=leaves, children=children)

    def _spelled(self, branch: Any, leaf: Any) -> Any:
        """``leaf`` with the type of the member it stands for, when that is an object: its
        branch names only the class the member was split from."""
        if leaf.classname != "TLeafElement" or leaf.typename != branch.classname:
            return leaf
        if branch.fid == WHOLE and leaf.typename not in SAID and not leaf.vector:
            return leaf._replace(pointer=leaf.typename)  # an object no branch splits
        if leaf.name == f"{leaf.branch}_":  # how many objects a collection holds
            return leaf._replace(typename="Int_t")
        return leaf._replace(typename=held_typename(self, branch, leaf) or leaf.typename)

    def _shown(self, top: str, branch: str, entry: int, value: Any) -> Any:
        """A branch's value in ``entry`` as ``Show`` prints it: as read, unless the tree is
        being filled and the object its top branch holds says what reading it back sets. An
        object's number names the process that gave it as this session numbers processes."""
        slot = self._store.slots.get(top) if self._store is not None else None
        shown = getattr(slot, "shown", None)
        if shown is not None:
            return shown(branch, entry, value)
        if branch.rpartition(".")[2] == "fUniqueID":
            return session_identifiers(value, self.GetCurrentFile())
        return value

    def SetAlias(self, alias: str, expression: str) -> bool:
        self._aliases[alias] = expression
        return True

    def GetAlias(self, alias: str) -> str | None:
        return self._known_aliases().get(alias)

    def GetListOfAliases(self) -> Any:
        """``GetListOfAliases``: a ``TNamed`` of each, titled with what it stands for, and no
        list at all of a tree that was given none."""
        from ..core.collections import TList
        from ..core.objects import TNamed

        if not self._aliases:
            return None
        found = TList()
        for name, expression in self._aliases.items():
            found.Add(TNamed(name, expression))
        return found

    def GetUserInfo(self) -> Any:
        """``GetUserInfo``: the list, made when first asked for, of whatever a program keeps
        with the tree. It is written with it, read with it and copied with it."""
        from ..core.records import user_list

        if self._user_info is None:
            self._user_info = user_list(getattr(self._source, "user_info", None) or ())
        return self._user_info

    def SetWeight(self, weight: float = 1.0, option: str = "") -> None:
        self._weight = float(weight)

    def GetWeight(self) -> float:
        return self._weight

    def SetEstimate(self, estimate: int = 1_000_000) -> None:
        self._estimate = int(estimate) if estimate > 0 else self._estimate

    def GetEstimate(self) -> int:
        return self._estimate

    def SetScanField(self, count: int = 50) -> None:
        """How many rows ``Scan`` pauses after in ROOT; a script never waits here."""


#: ``TBranchElement``'s ``fID`` of a branch holding each entry's object whole.
WHOLE = -1
#: The classes of an object ``TStreamerInfo::PrintValue`` prints the text of.
SAID = ("TString", "string")
#: ``TBranchElement``'s ``fType`` for a base and for an object member split, branches holding
#: only the branches of their members - which a reader keeps a column for, and ROOT no leaf.
NODES = (1, 2)


def _split_members(source: Any, groups: set[str]) -> set[str]:
    """Every branch that is a member of a split object rather than a column of its own.

    A group names each member by the member's own name and records the branch that member is
    read as, and the two spellings differ when two objects of one class are written to one
    file: the second one's member branch is ``s2.value`` where its member is ``value``. A
    group that is itself no one's member writes its columns, so both of its spellings are that
    branch's and neither is a column of its own - but a group another object holds as a
    member, such as the ``P3`` inside ``evt``, is skipped as a plain branch here and keeps
    its members' own branches, which is where ``P3.Px`` is scanned from.
    """
    named = {name: getattr(source.branches[name], "members", {}) for name in groups}
    claimed = {member for members in named.values() for member in members}
    found = set(claimed)
    for name, members in named.items():
        if name not in claimed:
            found.update(members.values())
    return found


def _scanned_columns(
    name: str,
    branch: Any,
    groups: set[str],
    members: set[str],
    unreadable: Any,
) -> list[tuple[str, str]]:
    """What ``*`` scans one branch as: nothing, one name per member, or the branch itself.

    A split object's members are branches of their own here as well as members of the object,
    and ROOT scans each once, under the object's name; a branch the file cannot be read for has
    no value to print at all. Each column is its expression and the title it prints under.
    """
    if name in members:
        return []
    if name in groups:
        return _object_columns(name, branch)
    if name in unreadable:
        return []
    return [(_undimensioned(name), _leaf_title(name, branch))]


def _leaf_title(name: str, branch: Any) -> str:
    """A plain branch's column title: the leaf's name, branch-qualified, as ROOT prints it.

    ROOT titles a column with its formula's leaf name, which for a plain leaf - a ``TLeafI``
    and its kin, written by ``Branch("value", &value)`` - is ``branch.leaf`` even when the two
    spellings agree: ``roottest/root/tree/branches``' reference prints ``value.val``, clipped
    from ``value.value``, where this printed ``value``, and ``runbadmix``'s prints
    ``values.va``. An element leaf, the kind a split object's member carries, is named after
    its branch already, and ROOT prints that once.
    """
    leaf = getattr(branch, "leaf", None)
    held = str(getattr(leaf, "name", "") or "")
    if getattr(leaf, "classname", "") == "TLeafElement":
        return _undimensioned(name)
    return f"{_undimensioned(name)}.{_undimensioned(held or name)}"


def _object_columns(name: str, branch: Any) -> list[tuple[str, str]]:
    """A whole object's members as ``Scan`` names them: the object's name, then the member.

    A member is titled ``event.run``: ROOT prints the branch the file records, and a file that
    wrote the object split records its members under the object's own name already. A file
    that wrote an unnamed member of an interpreted class records them bare - ``Beg`` inside
    ``evt`` - and then the object's name has to be put back, or ``evt.Beg`` would scan as
    ``Beg`` and no formula would compile. Qualifying a member that is already qualified
    made ``event..event.run``, which no formula compiles either, so only a bare one is.

    A member whose class nothing has a dictionary of is left out, because ROOT cannot ask
    a value of one - it warns about it once, as the file is read.
    """
    types = _member_types(branch)
    #: The name with its separator, which a branch named ``sdot1.`` already holds: ROOT records
    #: that branch as the members it holds rather than as their mother, so its member
    #: ``value`` is ``sdot1.value`` and not ``sdot1..value``.
    padded = name if name.endswith(".") else f"{name}."
    found: list[tuple[str, str]] = []
    for member in getattr(branch, "members", {}):
        spelled = _undimensioned(member)
        held = types.get(spelled, "")
        if held and _undictionaried(held.rstrip("*").strip()):
            continue
        qualified = spelled if spelled.startswith(padded) else f"{padded}{spelled}"
        found.append((qualified, qualified))
    return found


def _member_types(branch: Any) -> dict[str, str]:
    """What the file's streamer information says each member of an object holds."""
    source = getattr(branch, "_source", None)
    streamers = getattr(source, "streamers", None)
    if streamers is None:
        return {}
    classname = getattr(getattr(branch, "record", None), "classname", "")
    return {held: str(one.typename) for held, one in streamers().get(classname, {}).items()}


def _undimensioned(name: str) -> str:
    """A branch's name as ROOT names it, without the shape the reader lists it with: the
    branch ``fValues[3]`` of a fixed-size array is ROOT's branch ``fValues``."""
    return name.partition("[")[0]


def _column_refused(refused: Any, name: str) -> None:
    """A column ``Scan`` could not compile, in ROOT's words: ``TTreeFormula::Compile`` says
    so and the scan prints the column empty rather than stopping."""
    from .formula import refused_expression

    refused_expression(refused, name)


def _abort_process(refused: Any, text: str, selection: str) -> None:
    """ROOT's two lines for a ``Draw`` whose variables did not compile.

    ``TTreeFormula::Compile`` names the piece, and ``TSelectorDraw::AbortProcess`` names the
    whole variable list: the drawn expressions as they were written, and the selection after
    them - which is why a draw with neither a cut nor a second expression still shows a comma
    before the closing brace. The ``>>name`` a draw fills is not part of that list; ROOT splits
    the expressions from the histogram's spec before it compiles them.
    """
    from ..core.messages import Info
    from .formula import refused_expression

    drawn = text.partition(">>")[0].strip()
    refused_expression(refused, drawn)
    Info("TSelectorDraw::AbortProcess", "Variable compilation failed: {%s,%s}", drawn, selection)


def _stop(first: int, count: int | None) -> int | None:
    return None if count is None else first + count


def _row_widths(batch: dict[str, Any]) -> np.ndarray[Any, Any] | None:
    """How many values each entry of one batch was drawn as, when its rows are not one apiece.

    A selection over a collection keeps *elements*: a cut written on a fixed-size array
    branch, or on ``3`` of ``jet_pt``, passes some elements of an entry and not others,
    and ROOT then draws one row for each element it passed. What comes back from the read
    is that many values per entry in the columns that loop, and one per entry in those
    that do not - so the columns have to be paired up before anything is handed back as
    ``GetV1`` and its kin. ``None`` is a batch of one value per entry, which is the usual
    shape and needs no pairing.
    """
    for value in batch.values():
        if isinstance(value, Jagged):
            return np.asarray(value.lengths(), dtype=np.int64)
    return None


def _flat(value: Any) -> np.ndarray[Any, Any]:
    """One batch's values for one expression, every row of them in one array.

    A string leaf is the code of its first character - what a ``char`` leaf's
    ``GetValue`` is, as ``TSelectorDraw``'s ``fVal`` keeps it - and 0 for an empty one.
    """
    if isinstance(value, Jagged):
        return np.asarray(value.flat, dtype=np.float64)
    held = np.asarray(value)
    if held.dtype.kind not in "USO":
        return held.astype(np.float64)
    return np.asarray([ord(str(text)[0]) if str(text) else 0 for text in held], dtype=np.float64)


def _joined_values(
    batches: list[dict[str, Any]], part: str, widths: list[np.ndarray[Any, Any] | None]
) -> Any:
    """One expression's values from every batch, as one array of doubles, one value per row.

    A column that is one value per entry is repeated to the rows its entry was drawn as,
    so that a pair drawn from a cut over a collection lines up element for element, as
    ROOT's own ``GetV1`` and ``GetV2`` do; a column that already holds those rows is left
    as it is.
    """
    found = [_flat(batch[part]) for batch in batches]
    values = np.concatenate(found) if found else np.zeros(0)
    rows = [one for one in widths if one is not None]
    if rows and len(values) == sum(len(one) for one in rows):
        return np.repeat(values, np.concatenate(rows), axis=0)
    return values
