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

from ...rdf.patchwork import Befriended, Friend, Patched
from ...rdf.sources import Source, Table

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
