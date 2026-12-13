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
    """``Befriended`` that also resolves unambiguous bare friend column names."""

    def _bare_names(self) -> list[str]:
        taken = set(self.main.names())
        counts: dict[str, int] = {}
        for one in self.friends:
            for col in one.source.names():
                if col not in taken:
                    counts[col] = counts.get(col, 0) + 1
        return [col for col, n in counts.items() if n == 1]

    def names(self) -> list[str]:
        return list(dict.fromkeys([*super().names(), *self._bare_names()]))

    def _split(self, name: str) -> tuple[Friend, str] | None:
        found = super()._split(name)
        if found is not None or name in self.main.names():
            return found
        matches = [one for one in self.friends if name in one.source.names()]
        return (matches[0], name) if len(matches) == 1 else None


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
    return _FriendSource(main, made)
