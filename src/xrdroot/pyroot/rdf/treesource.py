"""What a frame of a PyROOT ``TTree`` or ``TChain`` reads, when the tree alone is not all.

A chain of ``file?#tree`` parts whose trees have names of their own is a
:class:`~xrdroot.rdf.patchwork.Patched` patchwork, and a tree with a friend
indexed by ``BuildIndex`` - or one of another length - reads it beside it as
a :class:`~xrdroot.rdf.patchwork.Befriended` friend: the entries no tree or
no friend has a value for are then the ones ``DefaultValueFor`` and
``FilterAvailable`` deal with. Any other tree is read as it is.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from ...chain import Chain as _Chain
from ...rdf.patchwork import Befriended, Friend, Patched
from ...rdf.sources import Source, Table
from ...tree import TTree as _Tree

__all__ = ["entry_list_indices", "source_of"]


def _matching_sublist(elists: list[Any], path: str, treename: str) -> Any:
    """Return the ``TEntryList`` sublist belonging to ``(treename, path)``, or ``None``."""
    resolved = str(Path(path).resolve())
    for each in elists:
        ename, efile = each._names()
        if ename == treename and (efile == path or str(Path(efile).resolve()) == resolved):
            return each
    return None


def entry_list_indices(tree: Any) -> np.ndarray[Any, Any] | None:
    """Global entry numbers selected by ``tree.GetEntryList()``, or ``None`` if unset."""
    getter = getattr(tree, "GetEntryList", None)
    elist = getter() if callable(getter) else None
    if elist is None:
        return None
    sublists = getattr(elist, "_lists", None)
    files = getattr(tree, "_files", None)
    if sublists is None or not files:
        return np.asarray(elist._entries(), dtype=np.int64)
    from ...file import open_root

    selected: list[np.ndarray[Any, Any]] = []
    offset = 0
    for path, tname in files:
        with open_root(path) as opened:
            size = int(opened[tname].num_entries)
        sub = _matching_sublist(sublists, path, tname)
        if sub is not None:
            local = np.asarray(sub._entries(), dtype=np.int64)
            selected.append(local[(local >= 0) & (local < size)] + offset)
        offset += size
    return np.concatenate(selected) if selected else np.zeros(0, dtype=np.int64)


def _patched(tree: Any) -> Patched | None:
    """A chain of trees of different names, as a patchwork of them; else ``None``."""
    files = getattr(tree, "_files", None)
    if not files or len({name for _, name in files}) < 2:
        return None
    return Patched(files)


def _index(friend: Any) -> tuple[str, str] | None:
    found = getattr(friend, "_index", None)
    return None if found is None else (str(found.major), str(found.minor))


def _matched(tree: Any, friend: Any) -> bool:
    """Whether a friend is read entry for entry beside the tree, as the tree's own data reads
    it - which a chain's data does not."""
    if _index(friend) is not None:
        return False
    return hasattr(tree._xrd, "add_friend") and len(friend._xrd) == len(tree._xrd)


class _FriendSource(Befriended):
    """``Befriended`` whose friends' columns are known by their bare names too, as a tree's
    are: the first friend with a column of that name is the one read.

    A friend of another length than the tree's is read as ROOT's reader reads one: a friend
    that ends before the tree does is ROOT's ``runtime_error`` at the first entry it has no
    value for - not a column with no value that ``DefaultValueFor`` could give one - and one
    that goes on past the end of the tree makes the warning ROOT makes of it.
    """

    def __init__(self, main: Source, friends: Any, name: str = "") -> None:
        super().__init__(main, friends)
        #: The tree's own name, which ROOT's warning about a longer friend quotes.
        self.tree_name = name
        self._warned = False

    def names(self) -> list[str]:
        theirs = [column for one in self.friends for column in one.source.names()]
        return list(dict.fromkeys([*super().names(), *theirs]))

    def _split(self, name: str) -> tuple[Friend, str] | None:
        found = super()._split(name)
        if found is not None or name in self.main.names():
            return found
        return next(((one, name) for one in self.friends if name in one.source.names()), None)

    def read(self, name: str, start: int, stop: int) -> Any:
        self._lengths(name, start, stop)
        return super().read(name, start, stop)

    def available(self, name: str, start: int, stop: int) -> Any:
        self._lengths(name, start, stop)
        return super().available(name, start, stop)

    def _lengths(self, name: str, start: int, stop: int) -> None:
        """ROOT's refusal of an entry a friend has no value for, and its warning about a
        friend that outlasts the tree."""
        self._check_short_friend(name, start, stop)
        self._warn_long_friend(start)

    def _check_short_friend(self, name: str, start: int, stop: int) -> None:
        """Refuse reading past the end of an unindexed friend shorter than the main tree."""
        found = self._split(name)
        if found is None:
            return
        friend = found[0]
        if friend.index is None and stop > len(friend.source):
            raise RuntimeError(
                f"Cannot read entry {max(start, len(friend.source))} from friend tree "
                f"'{_friend_name(friend)}'. The friend tree has less entries than the main "
                f"tree. Make sure all trees of the dataset have the same number of entries."
            )

    def root_description(self) -> str:
        table = getattr(self.main, "table", None)
        if isinstance(table, (_Tree, _Chain)):
            friends = [(one.alias, _friend_table(one)) for one in self.friends]
            return _tree_description(table, friends)
        return super().root_description()

    def _warn_long_friend(self, start: int) -> None:
        """Warn once when an unindexed friend has entries beyond the main tree."""
        if self._warned:
            return
        longer = [
            one for one in self.friends
            if one.index is None and len(one.source) > len(self.main) and start < len(self.main)
        ]  # fmt: skip
        if longer:
            self._warned = True
            _warn_past_the_end(self.tree_name, len(self.main), _friend_name(longer[0]))


def _tree_description(
    table: Any, friends: list[tuple[str, Any]] | None = None
) -> str:
    """ROOT's ``Describe`` words for one tree or chain: its names, files and friends."""
    chain = isinstance(table, _Chain)
    name = str(getattr(table, "name", "") or getattr(table, "tree_name", ""))
    described = "Dataframe from " + ("TChain" if chain else "TTree") + (
        f" {name}" if name else ""
    )
    if chain:
        described += _chain_where(list(table.files))
    else:
        source = getattr(table, "_source", None)
        described += _tree_where(str(getattr(source, "name", "")))
    held = _friends_of(table) if friends is None else friends
    if held:
        described += "\nwith friend" + ("" if len(held) == 1 else "s") + "\n"
        described += "\n".join(_friend_description(alias, one) for alias, one in held)
    return described


def _friend_table(friend: Any) -> Any:
    """The internal tree or chain a ``Friend`` reads."""
    table = getattr(friend.source, "table", None)
    return table if table is not None else friend.source


def _chain_where(files: list[str]) -> str:
    """`` in file a.root``, or `` in files`` followed by a line for each of them."""
    if len(files) == 1:
        return f" in file {files[0]}"
    return " in files\n" + "\n".join(f"  {path}" for path in files)


def _tree_where(source: str) -> str:
    """`` (in-memory)`` for a tree in no file, else `` in file a.root``."""
    return " (in-memory)" if not source or source.startswith("<") else f" in file {source}"


def _friends_of(table: Any) -> list[tuple[str, Any]]:
    """A tree's friends in the order they were added, as the internal tree keeps them."""
    attribute = "_beside" if isinstance(table, _Chain) else "_friends"
    return list(getattr(table, attribute, {}).items())


def _friend_description(alias: str, friend: Any) -> str:
    """One friend's lines: its name, alias in parentheses where they differ, and its files."""
    line = _friend_line(alias, friend)
    if isinstance(friend, _Chain):
        return _chain_friend(line, friend)
    return _tree_friend(line, friend)


def _friend_line(alias: str, friend: Any) -> str:
    """A friend's name and, where it differs, its alias in parentheses."""
    name = str(getattr(friend, "name", "") or alias)
    renamed = f" ({alias})" if alias != name else ""
    return f"  {name}{renamed}"


def _chain_friend(line: str, friend: Any) -> str:
    """A chain friend's files: one on the same line, several with their tree names under it."""
    files = list(friend.files)
    if len(files) == 1:
        return f"{line} {files[0]}"
    subnames = [
        str(link.tree_name or friend.tree_name) for link in friend._links
    ]
    return line + "\n" + "\n".join(
        f"    {subname} {path}" for subname, path in zip(subnames, files, strict=True)
    )


def _tree_friend(line: str, friend: Any) -> str:
    """A tree friend's file on its line, or the line alone for an in-memory tree."""
    source = getattr(friend, "_source", None)
    path = str(getattr(source, "name", ""))
    if path and not path.startswith("<"):
        return f"{line} {path}"
    return line + "\n"


def attach_description(source: Any) -> None:
    """Give an engine frame's tree a source ROOT's own ``Describe`` words, friends included."""
    if not isinstance(source, Table):
        return
    table = getattr(source, "table", None)
    if isinstance(table, (_Tree, _Chain)):
        source.root_description = lambda: _tree_description(table)  # type: ignore[method-assign]


def _friend_name(friend: Friend) -> str:
    """The tree a friend reads, by the name its files give it."""
    table = getattr(friend.source, "table", None)
    return str(getattr(table, "name", "") or friend.alias)


def _warn_past_the_end(tree: str, entries: int, friend: str) -> None:
    """ROOT's ``SetEntryBase`` warning about a friend that has entries the tree has not.

    ``Warning in <SetEntryBase>: Last entry available from main tree '<tree>' was <n> but
    friend tree '<friend>' has more entries beyond the end of the main tree.``
    """
    from ..core.messages import message

    message(
        "Warning", "SetEntryBase",
        f"Last entry available from main tree '{tree}' was {entries - 1} but friend tree "
        f"'{friend}' has more entries beyond the end of the main tree.",
    )  # fmt: skip


def source_of(tree: Any) -> Source | None:
    """The source a frame of ``tree`` reads, or ``None`` when the tree's own is all of it."""
    patched = _patched(tree)
    friends = list(getattr(tree, "_friends", []))
    matched = patched is None and all(_matched(tree, friend) for _, friend in friends)
    if matched:
        return None
    main: Source = patched if patched is not None else Table(tree._xrd)
    if not friends:
        return main
    made = [Friend(alias, source_of(one) or Table(one._xrd), _index(one)) for alias, one in friends]
    return _FriendSource(main, made, str(tree.GetName()))
