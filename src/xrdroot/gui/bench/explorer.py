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

from ...errors import UnsupportedFeatureError
from ...file import open_root
from ...objects import TREE_CLASSES
from ...tree import Group
from ._format import sized

#: What an item is, which decides its icon and what a click on it does.
Kind = Literal["file", "directory", "tree", "branch", "histogram", "graph", "object"]

#: ROOT's names for a folder inside a file: a key whose own keys are what a click expands.
_FOLDERS = frozenset({"TDirectory", "TDirectoryFile"})

#: How a histogram's class name starts: ``TH1F``, ``TH2D``, and ROOT's ``TProfile`` family.
_HISTOGRAMS = ("TH", "TProfile")

#: What a listing says a branch is, when its own class name is all it can know: a branch of a
#: split object is a branch, and its members are the branches under it.
_BRANCH = "TBranch"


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
    if classname.startswith("TGraph"):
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
        """Close the file the item ``key`` belongs to."""
        file_key = str(key).partition(":")[0]
        opened = self._files.pop(file_key, None)
        if opened is None:
            raise UnsupportedFeatureError(
                f"no file called {file_key!r} is open, so there is nothing to close; the files "
                f"open are {self._names()}"
            )
        self._paths.pop(opened.path, None)
        for held in [one for one in self._read if one.partition(":")[0] == file_key]:
            del self._read[held]

    def _names(self) -> str:
        """The open files, named for a sentence that has to say which ones there are."""
        return ", ".join(repr(one) for one in self._files) or "none yet"

    def roots(self) -> list[Item]:
        """The open files, in the order they were opened."""
        return [self.item(key) for key in self._files]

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
        """The keys of a file or a folder, each an item a level down."""
        inside = found.key.partition(":")[2]
        prefix = "" if found.kind == "file" else inside + "/"
        return [self.item(f"{found.key.partition(':')[0]}:{prefix}{name}")
                for name in found.holder.keys()]

    def _branches(self, found: _Found) -> list[Item]:
        """A tree's branches, a split object among them as the branch it is."""
        file_key, _, inside = found.key.partition(":")
        return [self.item(f"{file_key}:{inside}/{name}") for name in found.holder.keys()]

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
        """Every item whose name contains ``text`` (case-insensitive), searched through all
        open files - the Files panel's filter box."""
        wanted = str(text).lower()
        return [item for root in self.roots() for item in self._walk(root)
                if wanted in item.name.lower()]

    def _walk(self, item: Item) -> list[Item]:
        """``item`` and everything under it, a level at a time: a filter has to see a branch
        of a tree the panel has never been expanded to."""
        if not item.expandable:
            return [item]
        return [item, *[one for child in self.children(item.key) for one in self._walk(child)]]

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
            plottable=found.kind in ("histogram", "graph")
            or (found.kind == "branch" and not self._member_names(found)),
        )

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
        """A histogram's or a graph's size, in the word for what that kind counts."""
        held = found.holder
        size, what = ((len(held), ("point", "points")) if found.kind == "graph"
                      else (held.entries, ("entry", "entries")))
        return f"{found.classname} · {sized(size, *what)}"

    def _branch_detail(self, found: _Found) -> str:
        """A branch's type, and whether it holds an array per entry rather than one number."""
        members = self._member_names(found)
        if members:
            return f"split object · {sized(len(members), 'branch', 'branches')}"
        branch = found.holder.branches[found.name]
        kind = branch.typename or f"? ({branch.leaf.classname})"
        return f"{kind} · variable" if branch.is_jagged else kind

    def _held(self, key: str, holder: Any, name: str) -> Any:
        """The object an item names, read once: a tree read for its entry count is the tree the
        viewer opens, so a listing costs one read and not one per row."""
        if key not in self._read:
            self._read[key] = holder[name]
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
