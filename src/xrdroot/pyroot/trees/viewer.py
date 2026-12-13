"""``TTreeViewer``: ROOT's own name for the spreadsheet over a tree.

ROOT spells this class ``TTreeViewer`` and reaches it as ``tree->StartViewer()``;
both are here, over the engine in :mod:`xrdroot.treeview`. The pyroot tree is
unwrapped through its ``_xrd``, so the viewer a macro opens is the same object a
Python session opens, with the same columns, pages, plots and cuts.

The one thing a pyroot session has that the engine's viewer cannot know of is a
``TCutG`` kept in ``gROOT``'s list of specials: ROOT's viewer reads a cut's name
in its cut box exactly as ``TTree::Draw`` reads it, because both ask
``TTreeFormula``. So every selection the engine's viewer compiles is handed the
names a selection may be written with - the tree's aliases and the session's
graphical cuts, see :mod:`~xrdroot.pyroot.trees.cuts`.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from ...scan import scan
from ...treedraw import draw
from ...treeview import TTreeViewer as _Spreadsheet
from ...treeview import _asked, _where
from ..core.strings import TString
from .viewerface import NoTree, ViewerFace

__all__ = ["TTreeViewer"]

#: The name a tree filled in this session has for its bytes: a file before it is on disk, which a
#: window cannot open and a macro cannot name.
MEMORY = "<file>"

#: What an interactive ``StartViewer`` says of a tree whose file is still open for writing: the
#: window takes a tree from a file, and this one reaches the file only once it is closed.
#: What ROOT's ``TTreePlayer::StartViewer`` warns in batch, word for word: there is no window.
BATCH = "The tree viewer cannot run in batch mode"

WRITING = (
    "The tree viewer opens a tree from a file, and {path} is still open for writing, so its "
    "tree is in memory until the file is closed: run `xrdroot view {path}` once the file is closed"
)

#: What it says of a tree no window can open: one made here, or one whose file was closed before
#: it was read back, which is in memory until it is written and that file is opened again.
IN_MEMORY = (
    "The tree viewer opens a tree from a file, and this tree is in memory: `xrdroot view FILE` "
    "opens the file it is written to, once `tree.Write()` has written it and the file is closed"
)

#: What it says of a chain, which reads several files and a window shows one tree of one.
CHAINED = (
    "The tree viewer opens one tree of one file, and this chain reads several: run "
    "`xrdroot view FILE` on the file to show"
)


class _CutTree:
    """A tree whose selections are compiled with the names a session makes selectable.

    The engine's viewer binds a selection at three calls - ``arrays``, ``scan`` and
    ``draw`` - and only the first of them takes an alias mapping of its own; this wraps
    that one, so that the page, the printed table and the plots all read a graphical
    cut's name, and is the tree itself in every other respect.
    """

    def __init__(self, tree: Any, aliases: Any) -> None:
        self._tree = tree
        self._aliases = aliases

    def arrays(self, *args: Any, **kwargs: Any) -> Any:
        kwargs.setdefault("aliases", self._aliases())
        return self._tree.arrays(*args, **kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._tree, name)

    def __contains__(self, name: object) -> bool:
        return name in self._tree

    def __getitem__(self, name: Any) -> Any:
        return self._tree[name]

    def __len__(self) -> int:
        return len(self._tree)


def _in_roots_name(tree: Any) -> Any:
    """An engine tree as ``TFile::Get`` hands it back, which is what ROOT's methods are on."""
    from . import wrap  # the package, which this module is a part of

    return wrap(tree)


class TTreeViewer(ViewerFace, _Spreadsheet):
    """``TTreeViewer(tree)``: the tree as a spreadsheet — browse, page, plot, cut.

    ``TTreeViewer(name)`` takes the tree of that name, and ``TTreeViewer()`` none, which a
    session that ``SaveSource`` wrote gives it afterwards. What a macro sets on the axes, draws
    and records is in :mod:`.viewerface`.

    >>> viewer = TTreeViewer(tree)                  # doctest: +SKIP
    >>> viewer[0:50]                                # the first page of rows
    >>> viewer.plot("mu_pt")                        # the histogram of one gesture
    >>> viewer.cut = "nmuon >= 2"                   # the page and the plot both answer
    >>> viewer.cut = "cutg1"                        # a polygon dragged on a plot
    """

    classname = "TTreeViewer"

    def __init__(self, source: Any = None, announced: bool = True) -> None:
        named = source is None or isinstance(source, (str, TString))
        self._look_at(NoTree() if named else source)
        self._begin()
        if named:
            self._announce()
            self.SetTreeName(source)
        elif announced and hasattr(source, "_xrd"):
            self._announce()
            self.SetTree(source)
        else:  # opened from Python, where what ROOT's prints would be in the way
            self._hold(source if hasattr(source, "_xrd") else _in_roots_name(source))

    def _look_at(self, source: Any) -> None:
        """Read from ``source`` from now on: a session of its own, with no cut yet."""
        _Spreadsheet.__init__(self, source)
        #: The tree as it was handed in - the pyroot one, whose directory says whether a file
        #: is still being written - since what this viewer reads through is the engine tree.
        self._source = source
        ask = getattr(source, "_selection_aliases", None)
        #: The names a selection may be written with, asked afresh each time: a cut
        #: replaced, added or renamed is read as it stands then, as ROOT reads it.
        self._selection_names = ask if callable(ask) else None
        if self._selection_names is not None:
            self.tree = _CutTree(self.tree, self._selection_names)

    def Show(self) -> None:
        """``TTreeViewer::Show``: the workbench window on the file this tree was read from.

        ROOT's viewer is a window of its own, which a tree's ``StartViewer`` shows; the window
        here opens files, so it needs the tree's file on disk and the tree's path inside it -
        which is why a tree in memory, or one whose file is still open for writing, gets a
        sentence instead. A session that is in batch opens nothing and says what ROOT's
        ``TTreePlayer::StartViewer`` says there - :data:`BATCH`, as a warning on stderr - so a
        macro run under ``-b`` prints what ROOT prints. Otherwise the window opens and this
        returns when it is closed, or at once when a window already open is being served and
        this one opens beside it.
        """
        from ..core.messages import Warning
        from ..core.troot import gROOT

        if gROOT.IsBatch():
            Warning("TTreePlayer::StartViewer", BATCH)
            return
        where = self._on_disk()
        if where is not None:
            self._shown(where)

    def _on_disk(self) -> tuple[str, str] | None:
        """The file the tree is on disk in and its path inside it - or ``None``, having said why
        the window has nothing to open there.

        A tree filled in this session lives in a file that is not on disk yet - open for writing,
        or closed before it was read back - and a chain reads several files: a window that opens
        files has none of those to open, so each is a sentence rather than a window.
        """
        from ..core.messages import Info

        opened = self._open_for_writing()
        if opened is not None:
            Info("TTree::StartViewer", WRITING.format(path=opened))
            return None
        engine = getattr(self.tree, "_tree", self.tree)  # the tree itself, not the cut wrapper
        file, name = _where(engine)
        if file == MEMORY:
            Info("TTree::StartViewer", IN_MEMORY)
            return None
        if not file:
            Info("TTree::StartViewer", CHAINED)  # a chain's entries are in no one file
            return None
        return file, str(getattr(engine, "path", "")) or name

    def _open_for_writing(self) -> str | None:
        """The file this session is writing the tree into, while it is open for writing, or
        ``None`` when the tree was read from a file and is already in one."""
        directory = getattr(self._source, "_directory", None)
        found = getattr(directory, "GetFile", None)
        file = found() if callable(found) else None
        if file is None or not file.IsWritable():
            return None
        return str(file.GetName())

    def _shown(self, where: tuple[str, str]) -> None:
        """The window opened on that file and tree, and its loop run until it closes - unless one
        is already being served, in which case this window opens beside it and returns at once."""
        from ...gui import qtbench
        from ...gui.browser import qt

        served = bool(qt.OPEN)
        with self._session_file() as session:
            qtbench.open_window(paths=[where[0]], tree=where[1], session=session)
        if not served:
            qt.run()

    @contextmanager
    def _session_file(self) -> Iterator[str | None]:
        """What was drawn here as the session the window opens with, if anything was."""
        if not self.session.steps:
            yield None
            return
        with TemporaryDirectory() as folder:
            yield self.save_session(str(Path(folder) / "session.json"))

    def _aliases(self) -> Mapping[str, str] | None:
        """A selection's names: the tree's own aliases and the session's graphical cuts."""
        if self._selection_names is None:
            return None
        found: Mapping[str, str] | None = self._selection_names()
        return found

    def text(self, columns: Any = "*", first: int = 0, entries: int | None = None) -> str:
        """The page as ``TTree::Scan`` prints it, the cut applied — a cut's name among them."""
        return scan(
            self.tree,
            str(columns),
            self.cut,
            first_entry=int(first),
            entries=entries,
            aliases=self._aliases(),
        )

    def _draw(
        self,
        expression: str,
        selection: str,
        option: str = "",
        bins: Any = None,
        low: Any = None,
        high: Any = None,
    ) -> Any:
        """One draw at the engine's own verb, its selection compiled with the session's cuts."""
        return draw(
            self.tree,
            str(expression),
            str(selection),
            str(option),
            bins=_asked(bins, low, high),
            aliases=self._aliases(),
        )
