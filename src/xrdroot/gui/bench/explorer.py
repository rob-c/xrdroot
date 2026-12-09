"""What is in the open files, as the items of the workbench's Files panel.

A newcomer's first question about a ROOT file is "what is in it?", so every item carries a
one-line answer beside its name - ``TTree · 20 000 entries``, ``double``, ``TH1F · 3 000
entries`` - and says whether a click on it draws something. Items are listed lazily, a level
at a time, because a file can hold thousands of keys and a tree hundreds of branches.
"""

from __future__ import annotations

import pathlib
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np

from ...errors import UnsupportedFeatureError
from ...file import open_root
from ...graph2d import GRAPHS2D, Graph2D
from ...graph2d import members as graph2d_members
from ...objects import TREE_CLASSES
from ...stacks import MultiGraph, Stack
from ...tree import Group
from ._format import sized

#: What an item is, which decides its icon and what a click on it does. ``more`` is not
#: something a file holds: it is the last row of a folder too full to list, saying so.
Kind = Literal["file", "directory", "tree", "branch", "histogram", "graph", "object", "more"]

#: ROOT's names for a folder inside a file: a key whose own keys are what a click expands.
_FOLDERS = frozenset({"TDirectory", "TDirectoryFile"})

#: How a histogram's class name starts: ``TH1F``, ``TH2D``, and ROOT's ``TProfile`` family.
_HISTOGRAMS = ("TH", "TProfile")

#: What a listing says a branch is, when its own class name is all it can know: a branch of a
#: split object is a branch, and its members are the branches under it.
_BRANCH = "TBranch"

#: How a branch's type starts when its values are numbers - one an entry, or a collection of
#: them - which is what a histogram is filled with and the only thing a click can draw. Every
#: other type is a row with something else to say: ``str`` is text, ``dict`` is an object the
#: file wrote whole, and ``? (TLeafElement)`` is a leaf nothing here decodes.
_NUMBERS = ("bool", "float", "int", "uint")

#: The classes whose objects only the experiment's own software reads back: an LHCb file writes
#: its event classes and their Gaudi bases with their own streamers, and the sentence about one
#: names LHCb rather than sending a reader after a dictionary that is not on PyPI.
_EXPERIMENT = ("DataObject", "Gaudi::", "LHCb::")

#: How many keys a folder lists before it stops and says how many it left: a directory of
#: thousands is a wall of rows nobody reads, and the filter finds one by name anyway.
LISTED = 200

#: The last row of a folder that holds more than :data:`LISTED` keys, saying what is left.
#: ``N`` is how many keys the folder holds that the row is not standing for.
MORE = "… {count} more - type in the filter to find one"

#: How far into a file a search for trees looks, and how many keys it visits: a file kept as a
#: tree of a thousand folders is not worth walking to the end of before the first row is drawn.
MAX_DEPTH, MAX_KEYS = 8, 5000


@dataclass(frozen=True)
class Item:
    """One row of the Files panel.

    ``key`` is unique across every open file and stable while the file is open
    (``"demo.root"``, ``"demo.root:events"``, ``"demo.root:events/pt"``,
    ``"demo.root:dir/h_m"``); the face keeps it and hands it back. ``expandable`` says the
    item has children worth asking for; ``plottable`` says a click draws it - a numeric branch,
    a histogram, a graph.
    """

    kind: Kind
    name: str
    key: str
    detail: str
    expandable: bool
    plottable: bool


@dataclass(frozen=True)
class Search:
    """What looking through one file for trees found, and whether it stopped before the end.

    ``trees`` is largest first, because the tree a window shows of a file holding several is
    the one with the most entries in it, and the reader is told what the others were. ``looked``
    is how many keys the search visited and ``stopped`` says it reached :data:`MAX_KEYS` of them
    or :data:`MAX_DEPTH` folders before the file ran out: a search that says nothing looks
    complete and is not, so the face has a sentence to show when this is true.
    """

    trees: tuple[Item, ...] = ()
    looked: int = 0
    stopped: bool = False

    def keys(self) -> list[str]:
        """The trees found, largest first, by key: what a window has to choose between."""
        return [one.key for one in self.trees]

    def paths(self) -> list[str]:
        """The trees found, largest first, by their path inside the file, which is how a ROOT
        macro and a reopened file name one: ``Btree/DecayTree``, and not ``DecayTree``."""
        return [one.key.partition(":")[2] for one in self.trees]


@dataclass(frozen=True)
class _Found:
    """Where one key's item lives: what it is, the key it is asked for by, its name, ROOT's
    class name for it, and ``holder`` - whatever holds what the item holds, which is the
    directory a folder's keys live in, the tree a branch lives in, or the object itself.

    One meaning for one field: every gesture that asks an item what is inside it asks the
    holder, so a folder is never mistaken for its parent and a tree is never read twice.
    """

    kind: Kind
    key: str
    name: str
    holder: Any
    classname: str


@dataclass(frozen=True)
class _Open:
    """One file the workbench has open: the path it was opened from and the reader over it.

    The path is kept beside the reader because a key is a name and a save needs a path: two
    files with one name are told apart by the path, and a session names the file it replays.
    """

    path: str
    file: Any


def _dressed_object(classname: str, value: Any) -> Any:
    """Turn a raw ``TGraph2D``/``TGraph2DErrors`` record into a :class:`Graph2D`."""
    if classname not in GRAPHS2D or not isinstance(value, dict):
        return value
    row = graph2d_members(classname=classname)
    row.update(value)
    row["fHistogram"] = None
    for key in ("fX", "fY", "fZ", *GRAPHS2D[classname]):
        row[key] = np.asarray(row[key], dtype=np.float64).reshape(-1)
    return Graph2D(classname, row)


def _kind_of(classname: str) -> Kind:
    """What an item is, from ROOT's class name alone.

    A listing must not read every object in a file to say what each one is: a file of a
    thousand histograms would be a thousand reads before the first row was drawn, and the
    key already says the class.
    """
    if classname in TREE_CLASSES:
        return "tree"
    if classname in _FOLDERS:
        return "directory"
    if classname.startswith(_HISTOGRAMS):
        return "histogram"
    if classname.startswith("TGraph") or classname == "TMultiGraph":
        return "graph"
    return "object"


class Explorer:
    """The open files and what is in them.

    Opening the same path twice opens it once. A file that cannot be read is refused with
    the reader's own sentence, so the face can show it in Messages.
    """

    def __init__(self) -> None:
        #: The open files by key, in the order they were opened: a dict keeps that order.
        self._files: dict[str, _Open] = {}
        #: The path each open file was asked for by, so that asking twice opens it once.
        self._paths: dict[str, str] = {}
        #: The trees, histograms and graphs already read, by key: a listing that says how many
        #: entries a tree holds must not read it again for the next row.
        self._read: dict[str, Any] = {}

    # -- opening and closing ---------------------------------------------------------------

    def open(self, path: Any) -> Item:
        """Open a ROOT file and return its top item."""
        asked = str(path)
        known = self._paths.get(asked)
        if known is not None:
            return self.item(known)
        held = open_root(asked)
        key = self._key_for(asked)
        self._files[key] = _Open(asked, held)
        self._paths[asked] = key
        return self.item(key)

    def _key_for(self, asked: str) -> str:
        """The key a newly opened file gets: its own name, or its whole path when another open
        file is already called that - two samples of one name are still two files."""
        name = pathlib.Path(asked).name or asked
        return name if name not in self._files else asked

    def close(self, key: str) -> None:
        """Close the file the item ``key`` belongs to, and the handle under it.

        The handle is closed here and not left to the collector: a window closed on a file of a
        gigabyte has no reason to hold its descriptor until the next collection answers, and a
        reader on a machine that counts descriptors has no reason to let it.
        """
        file_key = str(key).partition(":")[0]
        opened = self._files.pop(file_key, None)
        if opened is None:
            raise UnsupportedFeatureError(
                f"no file called {file_key!r} is open, so there is nothing to close; the files "
                f"open are {self._names()}"
            )
        self._paths.pop(opened.path, None)
        opened.file.close()  # a handle left to the collector is a descriptor held for nothing
        for held in [one for one in self._read if one.partition(":")[0] == file_key]:
            del self._read[held]

    def _names(self) -> str:
        """The open files, named for a sentence that has to say which ones there are."""
        return ", ".join(repr(one) for one in self._files) or "none yet"

    def roots(self) -> list[Item]:
        """The open files, in the order they were opened."""
        return [self.item(key) for key in self._files]

    def paths(self) -> list[str]:
        """The files this window has open, by the path each was opened from, in that order.

        A key is a name and a save needs a path, and these are the paths of files being read:
        a write must not land on one of them, whichever file of several the window is showing.
        """
        return [one.path for one in self._files.values()]

    # -- what an item holds ----------------------------------------------------------------

    def children(self, key: str) -> list[Item]:
        """What is inside the item ``key``: a file's or a directory's keys, a tree's
        branches (a split object's sub-branches under it), nothing for a leaf."""
        found = self._lookup(key)
        if found.kind in ("file", "directory"):
            return self._keys(found)
        if found.kind == "tree":
            return self._branches(found)
        if found.kind == "branch":
            return self._members(found)
        return []

    def _keys(self, found: _Found) -> list[Item]:
        """The keys of a file or a folder, each an item a level down: the first
        :data:`LISTED` of them, and then a row saying how many were left."""
        listed = self._all(found)
        if len(listed) <= LISTED:
            return listed
        return [*listed[:LISTED], self._more(found, len(listed) - LISTED)]

    def _all(self, found: _Found) -> list[Item]:
        """Every key of a file or a folder, without the cap a listing puts on them: what a
        search reads, which has to see the key the listing left out."""
        inside = found.key.partition(":")[2]
        prefix = "" if found.kind == "file" else inside + "/"
        return [self.item(f"{found.key.partition(':')[0]}:{prefix}{name}")
                for name in found.holder.keys()]

    def _more(self, found: _Found, left: int) -> Item:
        """The row that stands for the keys a folder was too full to list.

        It is an item so that the column draws it like every other row and a click on it is a
        click on a row; it is not something the file holds, so it names nothing and a click on
        it does nothing.
        """
        return Item(kind="more", name=MORE.format(count=left), key=f"{found.key}…",
                    detail="", expandable=False, plottable=False)  # fmt: skip

    def _branches(self, found: _Found) -> list[Item]:
        """A tree's branches as ROOT keeps them: the ones at the top of the tree, a split object
        among them as the branch it is.

        ROOT writes a split object as one branch per member, and the file records every member as
        a branch of the tree, so a listing of every record draws the columns twice - once under
        the object and once beside it. A member is listed under the object it belongs to, which
        is the shape a ``TTree`` has and the shape its own browser draws; nothing is lost, since
        opening the object is one click and the filter looks under it for free.
        """
        file_key, _, inside = found.key.partition(":")
        nested = self._nested(found.holder)
        return [self.item(f"{file_key}:{inside}/{name}")
                for name in found.holder.keys() if name not in nested]

    def _nested(self, tree: Any) -> set[str]:
        """The branches the file keeps as members of a split object rather than at the top of
        the tree: where a listing of the top of the tree stops and the objects begin."""
        members: set[str] = set()
        for name in tree.groups():
            members.update(tree.branches[name].members.values())
        return members

    def _members(self, found: _Found) -> list[Item]:
        """The branches under a split object, which is what a folder of columns looks like."""
        prefix = found.key.rpartition("/")[0]
        return [self.item(f"{prefix}/{name}") for name in self._member_names(found)]

    def _member_names(self, found: _Found) -> list[str]:
        """The branches a split object is made of, by the names ROOT keeps them under: ROOT
        splits an object into one branch per member and leaves the object holding nothing, so
        the members are the group's own list and nothing is read to find them."""
        branch = getattr(found.holder, "branches", {}).get(found.name)
        return [] if not isinstance(branch, Group) else list(branch.members.values())

    def find(self, text: str) -> list[Item]:
        """Every item whose name or one-line answer contains ``text`` (case-insensitive),
        searched through all open files - the Files panel's filter box.

        The answer counts as well as the name, because a type is what a reader filters by when
        they want a number to plot: ``float64`` is every column of doubles in every open tree,
        whether it sits at the top of its file or three folders in.
        """
        wanted = str(text).lower()
        return [item for root in self.roots() for item in self._walk(root)
                if wanted in item.name.lower() or wanted in item.detail.lower()]

    def _walk(self, item: Item) -> list[Item]:
        """``item`` and everything under it, a level at a time: a filter has to see a branch
        of a tree the panel has never been expanded to, and a key of a folder it never listed.

        The walk goes through :meth:`_all` rather than :meth:`children`, because the filter is
        what the row of a folder too full to list sends the reader to: a search that stopped at
        the cap would find nothing in the part of the folder the row is standing for.
        """
        if not item.expandable:
            return [item]
        found = self._lookup(item.key)
        below = (self._all(found) if found.kind in ("file", "directory")
                 else self.children(item.key))
        return [item, *[one for child in below for one in self._walk(child)]]

    def trees(self, key: str) -> Search:
        """Every tree in the file ``key`` belongs to, largest first, and whether looking
        stopped before the file ran out.

        Only directory keys are read on the way down - a key says whether it is a tree or a
        folder before anything is opened - and a tree that is found is read for its own entry
        count, which is a record at one key and never a basket of entries. That is what makes
        it affordable to ask a two-gigabyte file how many trees it holds before the first row
        is drawn: two directories and two records, and the branches stay unread until one of
        the trees is shown.
        """
        file_key = str(key).partition(":")[0]
        found = self._lookup(file_key)
        found_keys: dict[str, int] = {}
        looked, stopped = self._walked(file_key, found.holder, found_keys)
        ordered = sorted(found_keys, key=lambda one: (-found_keys[one], one))
        return Search(tuple(self.item(one) for one in ordered), looked, stopped)

    def _walked(self, file_key: str, top: Any,
                found_keys: dict[str, int]) -> tuple[int, bool]:  # fmt: skip
        """Fill ``found_keys`` with each tree's key and entry count, a folder at a time, and
        return how many keys were visited and whether the search stopped at a limit.

        Breadth first, so that the trees nearest the top are the ones found when the budget
        runs out: a file whose first folders hold its trees is answered when the search stops.
        """
        looked, stopped = 0, False
        queue: list[tuple[str, Any, int]] = [("", top, 0)]
        while queue and not stopped:
            prefix, directory, depth = queue.pop(0)
            for name, classname in directory.classnames().items():
                if looked >= MAX_KEYS:
                    stopped = True
                    break
                looked += 1
                inside = f"{file_key}:{prefix}{name}"
                if classname in TREE_CLASSES:
                    found_keys[inside] = int(self._held(inside, directory, name).num_entries)
                elif classname in _FOLDERS:
                    stopped = self._deeper(queue, inside, directory, name, depth)
        return looked, stopped

    def _deeper(self, queue: list[tuple[str, Any, int]], key: str, directory: Any, name: str,
                depth: int) -> bool:  # fmt: skip
        """Put the folder ``name`` in the queue to be looked in, and say whether that is the
        depth the search was told to stop at."""
        if depth + 1 >= MAX_DEPTH:
            return True
        inside = key.partition(":")[2]
        queue.append((f"{inside}/", self._held(key, directory, name), depth + 1))
        return False

    def tree_key(self, file_key: str, name: Any) -> str:
        """The key of the tree a tree's name names in one open file: the tree at that path
        inside the file when there is one there, and otherwise the one tree anywhere in it that
        is called that.

        ``--tree DecayTree`` is how a reader who was told a tree's name asks for it, and an
        analysis file keeps that tree in a folder: a name that one tree has is enough, wherever
        the folder is. Two trees of one name are two trees, so those are refused with both paths
        rather than one of them guessed at - a session that starts on the wrong tree starts
        wrong all the way down.
        """
        wanted = str(name).strip()
        file_key = str(file_key).partition(":")[0]
        at_path = self._path_to_tree(file_key, wanted)
        if at_path is not None:
            return at_path
        search = self.trees(file_key)
        found = [key for key, path in zip(search.keys(), search.paths(), strict=True)
                 if path.rsplit("/", 1)[-1] == wanted]
        return self._one_named(file_key, wanted, found, search.paths())

    def _path_to_tree(self, file_key: str, wanted: str) -> str | None:
        """The key of the tree at exactly that path in the file, ``None`` when nothing is."""
        if not wanted:
            return None
        try:
            found = self._lookup(f"{file_key}:{wanted}")
        except UnsupportedFeatureError:
            return None
        return found.key if found.kind == "tree" else None

    def _one_named(self, file_key: str, wanted: str, found: list[str],
                   paths: list[str]) -> str:  # fmt: skip
        """The one key a bare name found, or the sentence saying which trees have that name."""
        if len(found) == 1:
            return found[0]
        if found:
            raise UnsupportedFeatureError(
                f"{wanted!r} names {sized(len(found), 'tree', 'trees')} in {file_key!r}: "
                f"{', '.join(paths)} · give the path of the one you meant, as in --tree "
                f"{paths[0]}"
            )
        raise UnsupportedFeatureError(
            f"{file_key!r} holds no tree called {wanted!r} · it holds "
            f"{', '.join(paths) or 'no tree at all'}"
        )

    # -- the things an item names ----------------------------------------------------------

    def tree(self, key: str) -> Any:
        """The tree the item ``key`` is or belongs to (a tree, or one of its branches),
        as the reader opened it; refused when ``key`` is neither."""
        found = self._lookup(key)
        if found.kind in ("tree", "branch"):
            return found.holder
        raise UnsupportedFeatureError(
            f"{found.name!r} is a {found.classname} and not a tree or a branch of one, so there "
            "is no tree for the viewer to show; choose a tree, or a column of one"
        )

    def object(self, key: str) -> Any:
        """The histogram or graph the item ``key`` names, read from its file."""
        found = self._lookup(key)
        if found.kind not in ("histogram", "graph"):
            raise UnsupportedFeatureError(
                f"{found.name!r} is a {found.classname}, and this reads histograms and graphs; "
                "a tree is browsed as a tree, and a class this library cannot draw is not shown"
            )
        return found.holder

    # -- finding an item, and saying what it looks like ------------------------------------

    def item(self, key: str) -> Item:
        """One key as the panel's row: its name, its one-line answer, and what a click does."""
        found = self._lookup(key)
        return Item(
            kind=found.kind,
            name=found.name,
            key=found.key,
            detail=self._detail(found),
            expandable=self._expandable(found),
            plottable=self._drawable(found),
        )

    def _drawable(self, found: _Found) -> bool:
        """Whether a click on the item draws it: a histogram or a graph as the file stores it,
        and a branch that holds numbers - one an entry, or a collection of them - under the name
        ``TTree::Draw`` takes for it.

        A split object holds no number of its own, because ROOT leaves the object itself empty
        and its members are the branches under it, so a click on one opens it instead; a branch
        of a class the file wrote whole is not a column at all, and :meth:`cannot_draw` is where
        a click on one is answered.
        """
        if found.kind in ("histogram", "graph"):
            return True
        if found.kind != "branch" or self._member_names(found):
            return False
        if found.name in getattr(found.holder, "unreadable", {}):
            return False  # a column this reader does not decode is no column to draw either
        return self._type(found).startswith(_NUMBERS)

    def cannot_draw(self, key: str) -> str:
        """Why a click on the branch ``key`` draws nothing: a sentence naming the branch, the
        class the file wrote it with, and what there is to do instead.

        A refusal is what a reader gets for pointing at something real, so it cannot be the
        expression parser's complaint about a character - an object branch's name is not an
        expression, and the reason is in the file: whether ROOT split that object into branches,
        whether it streamed the whole object, and whether this reader follows the class at all.
        """
        found = self._lookup(key)
        if found.kind != "branch":
            raise UnsupportedFeatureError(
                f"{found.name!r} is a {found.classname} and not a branch, so there is no column "
                "to draw; click a row of a tree instead"
            )
        members = self._member_names(found)
        if members:
            return (f"{found.name!r} is a split object of "
                    f"{sized(len(members), 'branch', 'branches')} and holds no number of its "
                    "own · open it in the Branches column and draw one of the branches it "
                    "holds")
        return self._not_a_column(found)

    def _not_a_column(self, found: _Found) -> str:
        """The sentence for a leaf that is not a number: a whole object, a value this reader
        refuses, or a word.

        A member of a split object carries its object's class name on its record, and it is the
        record's ``whole`` that says a branch holds the object itself: a member is a column of
        whatever it holds, and only the object is the thing no column of numbers describes.
        """
        branch = found.holder.branches[found.name]
        reason = getattr(found.holder, "unreadable", {}).get(found.name, "")
        if branch.record.whole and branch.record.classname:
            return self._whole_object(found.name, branch.record.classname)
        kind = self._type(found)
        if reason:
            return (f"the branch {found.name!r} holds {kind} and this reader cannot decode it: "
                    f"{reason} · draw a branch of this tree that holds a number an entry")
        return (f"the branch {found.name!r} holds {kind}, not a number an entry, so there is "
                "nothing in it to put in a histogram · draw a branch that holds numbers")

    def _whole_object(self, name: str, classname: str) -> str:
        """The sentence for a branch holding one object per entry, which ROOT takes one of two
        ways: split into a branch per member, whose members are then drawable here, or streamed
        whole, which is a column of objects and never a column of numbers."""
        whose = ("LHCb's own software" if classname.startswith(_EXPERIMENT)
                 else f"a program with the {classname} dictionary")  # fmt: skip
        return (f"the branch {name!r} holds an object of class {classname}, which this file "
                "writes whole instead of splitting it into branches, so it is not a column of "
                f"numbers and there is nothing in it to draw · read it with {whose}, or draw a "
                "branch of this tree that holds a number an entry")

    def _expandable(self, found: _Found) -> bool:
        """Whether a click on the item opens something: a level's worth of children, so a
        leaf says so at once instead of offering an empty triangle."""
        if found.kind in ("file", "directory"):
            return bool(found.holder.keys())
        if found.kind == "tree":
            return bool(found.holder.keys())
        if found.kind == "branch":
            return bool(self._member_names(found))
        return False

    def _detail(self, found: _Found) -> str:
        """The one-line answer beside an item's name: what it is, and how much of it there is."""
        if found.kind in ("file", "directory"):
            what = "ROOT file" if found.kind == "file" else "folder"
            return f"{what} · {sized(len(found.holder.keys()), 'key', 'keys')}"
        if found.kind == "tree":
            return f"{found.classname} · {sized(found.holder.num_entries, 'entry', 'entries')}"
        if found.kind == "branch":
            return self._branch_detail(found)
        if found.kind in ("histogram", "graph"):
            return self._object_detail(found)
        return found.classname

    def _object_detail(self, found: _Found) -> str:
        """A histogram's, stack's or graph's size, in the word for what that kind counts."""
        held = found.holder
        if isinstance(held, MultiGraph):
            return f"{found.classname} · {sized(len(held), 'graph', 'graphs')}"
        if isinstance(held, Stack):
            return f"{found.classname} · {sized(len(held), 'histogram', 'histograms')}"
        size, what = ((len(held), ("point", "points")) if found.kind == "graph"
                      else (held.entries, ("entry", "entries")))
        return f"{found.classname} · {sized(size, *what)}"

    def _branch_detail(self, found: _Found) -> str:
        """A branch's type, and whether it holds an array per entry rather than one number."""
        members = self._member_names(found)
        if members:
            return f"split object · {sized(len(members), 'branch', 'branches')}"
        kind = self._type(found)
        return f"{kind} · variable" if found.holder.branches[found.name].is_jagged else kind

    def _type(self, found: _Found) -> str:
        """What a branch holds in the reader's words: its own type, or - when the file says
        nothing better of it - the class of the leaf that carries it."""
        branch = found.holder.branches[found.name]
        return branch.typename or f"? ({branch.leaf.classname})"

    def _held(self, key: str, holder: Any, name: str) -> Any:
        """The object an item names, read once: a tree read for its entry count is the tree the
        viewer opens, so a listing costs one read and not one per row."""
        if key not in self._read:
            self._read[key] = _dressed_object(holder.classnames().get(name, ""), holder[name])
        return self._read[key]

    def _lookup(self, key: str) -> _Found:
        """The item ``key`` names, found from the top of its file a directory at a time."""
        file_key, _, path = str(key).partition(":")
        opened = self._files.get(file_key)
        if opened is None:
            raise UnsupportedFeatureError(
                f"no file called {file_key!r} is open, so {str(key)!r} names nothing; the files "
                f"open are {self._names()}"
            )
        if not path:
            return _Found("file", file_key, pathlib.Path(opened.path).name, opened.file, "TFile")
        return self._descend(file_key, "", opened.file, path.split("/"))

    def _descend(self, file_key: str, prefix: str, directory: Any, parts: list[str]) -> _Found:
        """The item a path names inside a file, walking down one folder at a time."""
        name, rest = parts[0], parts[1:]
        classname = directory.classnames().get(name)
        if classname is None:
            raise UnsupportedFeatureError(
                f"{prefix or file_key} holds no key called {name!r}; it holds "
                f"{', '.join(directory.keys()) or 'nothing'}"
            )
        key = f"{file_key}:{prefix}{name}"
        kind = _kind_of(classname)
        if not rest:
            return _Found(kind, key, name, self._held(key, directory, name), classname)
        if kind not in ("directory", "tree"):
            raise UnsupportedFeatureError(
                f"{name!r} is a {classname} and holds nothing inside it, so "
                f"{'/'.join(rest)!r} names nothing"
            )
        inside = self._held(key, directory, name)
        if kind == "tree":
            return self._branch(key, inside, rest)
        return self._descend(file_key, f"{prefix}{name}/", inside, rest)

    def _branch(self, tree_key: str, tree: Any, rest: list[str]) -> _Found:
        """The branch a path names under a tree, refused by name when the tree has no such one."""
        name = "/".join(rest)
        if name not in tree.keys():
            raise UnsupportedFeatureError(
                f"{tree_key.partition(':')[2]!r} has no branch called {name!r}; it has "
                f"{', '.join(tree.keys()) or 'none'}"
            )
        return _Found("branch", f"{tree_key}/{name}", name, tree, _BRANCH)
