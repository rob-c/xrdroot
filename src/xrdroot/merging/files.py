"""``hadd``: many ROOT files made into one, object by object and directory by directory.

    >>> xrdroot.merge("all.root", ["run1.root", "run2.root", "run3.root"])   # doctest: +SKIP

Every name in every input is merged with the same name in every other, as
ROOT's ``TFileMerger`` merges them: directories are walked all the way down,
and what a later file holds that no earlier one did is taken up too.
Histograms and profiles add up, efficiencies add up what passed and what was
tried, graphs gather their points, trees and RNTuples hold every input's
entries one after another - a tree's baskets copied across as they are
where they can be, which is what makes this fast - and anything else, which
ROOT has no ``Merge`` for, is carried over as it is from every file it is
in, one cycle per file, with a :class:`MergeWarning` saying so once.

The inputs are read one at a time, in order, each opened, taken in and
closed before the next: a thousand files cost one open file and the
histograms being added up, not a thousand handles. What goes wrong is
refused with the name of the object and the file it is in - two histograms
binned differently, two trees with different branches, the same name
holding different classes - and a merge that raises leaves no output
behind, since :func:`~xrdroot.create` takes back what it wrote.
"""

from __future__ import annotations

import fnmatch
import os
import re
import warnings
from collections.abc import Iterable, Iterator, Sequence
from typing import Any, NamedTuple

from ..compression import CODES, LEVELS
from ..errors import FormatError, ROOTError
from ..file import Directory, Key, ROOTFile, Source, open_root
from ..objects import TREE_CLASSES
from ..streamers import read_infos
from ..transport import parse
from ..winfo import INFOS
from ..writer import WritableDirectory, WritableFile, create
from ..wupdate import AS_FILED, _setting, update
from .baskets import Moved
from .infos import carry
from .objects import list_record, mergeable, read_for_merging
from .records import copy_record
from .trees import TreeMerge, normal_codes, rewritable

__all__ = ["MergeWarning", "Merged", "merge", "resolve_compression", "walk"]

#: The classes a key names a directory by, old and new.
DIRECTORIES = ("TDirectory", "TDirectoryFile")
#: The class of an RNTuple's anchor, which a directory lists like any key.
NTUPLE = "ROOT::RNTuple"


#: The class names a streamer element's text spells, one token at a time: a base's name, a
#: member's type, or an argument of a container's type such as ``vector<BottomLevel>``'s.
_TOKENS = re.compile(r"[A-Za-z_]\w*(?:::\w+)*")


def _reached(name: str, full: dict[str, tuple[int, int, tuple[Any, ...]]]) -> set[str]:
    """The classes the record of ``name`` holds: itself, its bases' and its members' classes.

    A member-wise record names the class of each member it writes, and a container's
    arguments are classes of their own, so what a file describes of a class reaches every
    class whose description the reading of its bytes depends on.
    """
    seen = {name}
    waiting = [name]
    while waiting:
        here = waiting.pop()
        found = full.get(here)
        if found is None:
            continue
        for element in found[2]:
            for token in _spelled(element):
                if token in full and token not in seen:
                    seen.add(token)
                    waiting.append(token)
    return seen


def _spelled(element: Any) -> Iterator[str]:
    """The names an element's own text gives, whichever shape the element is."""
    for field in element:
        if isinstance(field, str):
            yield from _TOKENS.findall(field)


class MergeWarning(UserWarning):
    """Something a merge did that ROOT's ``hadd`` does too, and that is worth knowing."""


class Merged(NamedTuple):
    """What a merge did: how each object came to be, and how its trees' baskets went.

    ``objects`` maps each path in the output to ``"merged"``, ``"copied"``,
    ``"tree"``, ``"rntuple"`` or ``"directory"``; ``baskets`` counts the tree
    baskets copied byte for byte, packed again on the way, and left where
    they were; ``entries`` counts the tree entries that went the slow way,
    read and written again; ``skipped`` names the inputs passed over.
    """

    objects: dict[str, str]
    baskets: Moved
    entries: int
    skipped: list[str]


def resolve_compression(compression: Any, first: int) -> tuple[str | None, int | None]:
    """The algorithm and level a setting asks for, however it was spelled.

    ``None`` is the first input's, as ``hadd -ff`` has it; a number is
    ROOT's ``algorithm * 100 + level`` - ``101``, ``505``, ``0`` for none -
    as ``hadd -f505`` spells it; a name is that algorithm at its usual level,
    and a pair a name and a level.
    """
    if compression is None:
        return _setting(AS_FILED, None, normal_codes(first))
    if isinstance(compression, bool) or not isinstance(compression, (int, str, tuple)):
        raise ValueError(
            f"compression is {compression!r}; it is None for the first input's, a number "
            f"such as 101 or 505 as ROOT spells a setting, an algorithm's name, or a pair "
            f"of a name and a level"
        )
    if isinstance(compression, int):
        return _setting(AS_FILED, None, normal_codes(compression))
    name, level = (compression, None) if isinstance(compression, str) else compression
    return _setting(name, level, 0)


def codes_of(algorithm: str | None, level: int | None) -> int:
    """ROOT's number for an algorithm and level, which is what a file's header holds."""
    if algorithm is None:
        return 0
    return CODES[algorithm] * 100 + (LEVELS[algorithm] if level is None else level)


class _Selection:
    """Which names are taken: ``hadd``'s ``-L`` list, to skip or to take only.

    A name matches by itself or by its path from the top of the file, and
    either may be a shell pattern. A directory named in ``only`` takes
    everything in it; one named in ``skip`` takes nothing.
    """

    def __init__(self, skip: Iterable[str] | None, only: Iterable[str] | None) -> None:
        self.skip = _patterns(skip)
        self.only = None if only is None else _patterns(only)

    def skipped(self, path: str) -> bool:
        return _matches(self.skip, path)

    def listed(self, path: str) -> bool:
        """Is ``path`` named in ``only``, which takes a directory whole?"""
        return self.only is not None and _matches(self.only, path)

    def taken(self, path: str, inside: bool) -> bool:
        """Is the object at ``path`` merged; ``inside`` says a directory above was listed."""
        return self.only is None or inside or _matches(self.only, path)


def _patterns(given: Iterable[str] | str | None) -> list[str]:
    if given is None:
        return []
    return [given] if isinstance(given, str) else [str(item) for item in given]


def _matches(patterns: list[str], path: str) -> bool:
    name = path.rpartition("/")[2]
    return any(fnmatch.fnmatchcase(path, p) or fnmatch.fnmatchcase(name, p) for p in patterns)


def walk(directory: Directory, prefix: str = "") -> Iterator[tuple[str, list[Key]]]:
    """Every name in ``directory``, with its path and its keys, oldest cycle first."""
    held: dict[str, list[Key]] = {}
    for key in directory._keys:
        held.setdefault(key.name, []).append(key)
    for name, keys in held.items():
        keys.sort(key=lambda key: key.cycle)
        yield f"{prefix}{name}", keys


def _is_local_file(target: Any) -> bool:
    return isinstance(target, (str, os.PathLike)) and parse(os.fspath(target)).is_local


def _local_path(target: Any) -> str:
    return str(parse(os.fspath(target)).path)


class _Merger:
    """One merge in progress: the output, and what each name in it has come to so far."""

    def __init__(
        self,
        out: WritableFile,
        fast: bool,
        keep: bool,
        trees: bool,
        others: bool = True,
        ntuple_compression: tuple[str | None, int | None] | None = None,
        ntuple_mode: int = 0,
    ) -> None:
        self.out = out
        self.fast = fast
        self.keep = keep
        self.trees = trees
        self.others = others
        self.ntuple_compression = ntuple_compression
        #: How an RNTuple whose fields are not the first one's is taken in, as ROOT's
        #: merging mode numbers it - ``ntuples.FILTER``, ``STRICT`` or ``UNION``.
        self.ntuple_mode = int(ntuple_mode)
        #: The diagnostics ROOT's own merger prints while it merges, as its message system
        #: spells them - ``(kind, where, text)`` - which hadd's driver is the one to print.
        self.notices: list[tuple[str, str, str]] = []
        self.said_experimental = False
        self.codes = normal_codes(out._codes)
        self.kinds: dict[str, str] = {}
        self.classes: dict[str, str] = {}
        self.values: dict[str, Any] = {}
        #: What is worth saying about the merge, said as warnings once it is done.
        self.notes: dict[str, str] = {}
        self.infos: dict[str, dict[tuple[str, int], bytes]] = {}
        #: The classes the input being taken in describes, each with the checksum, the version
        #: and the members it gives it: what that input's records say of themselves.
        self.full: dict[str, tuple[int, int, tuple[Any, ...]]] = {}
        #: The checksum the file now holds each class at, by name and version: one description
        #: of a class at one version is all a file can carry.
        self.kept: dict[tuple[str, int], int] = {}
        #: The input's classes whose record reaches a class the file describes otherwise, so
        #: their bytes could not be read back through what the file now says.
        self.collided: set[str] = set()
        self.moved = Moved(0, 0, 0)
        self.entries = 0
        #: The compression the input being taken in was written with.
        self.input_codes = 0
        #: The keys of a file being added to that what they are merged into takes the place of.
        self.replaced: list[tuple[WritableDirectory, str, int]] = []

    # -- taking in one input ---------------------------------------------

    def take(self, top: ROOTFile, label: str, selection: _Selection, in_place: bool) -> None:
        """Everything in one input, down every directory, merged into what is there so far."""
        # ``hadd`` reads its inputs through a ``TFile``, and a ``TFile`` writes out the
        # whole of the streamer information it read: what it writes describes every class
        # an input described, even one no object of it is, which a tree carried across as
        # its baskets - describing nothing itself - would otherwise leave out. See
        # :mod:`.infos`; the copier carries its source's the same way.
        carry(self.out, top._source, self.infos)
        self.full = dict(read_infos(top._source))
        self.collided = {name for name in self.full if self._reaches_collision(name)}
        for name, (checksum, version, _elements) in self.full.items():
            self.kept.setdefault((name, version), checksum)
        self.input_codes = normal_codes(top.compression)
        self._take_directory(top, "", label, selection, in_place, False)

    def _take_directory(
        self,
        directory: Directory,
        prefix: str,
        label: str,
        selection: _Selection,
        in_place: bool,
        inside: bool,
    ) -> None:
        for path, keys in walk(directory, prefix):
            newest = keys[-1]
            if selection.skipped(path):
                continue
            if newest.classname in DIRECTORIES:
                listed = inside or selection.listed(path)
                self._enter(directory, path, newest, label, selection, in_place, listed)
            elif selection.taken(path, inside):
                self._take_object(directory, path, keys, label, in_place)

    def _enter(
        self,
        directory: Directory,
        path: str,
        key: Key,
        label: str,
        selection: _Selection,
        in_place: bool,
        inside: bool,
    ) -> None:
        self._require_class(path, key.classname, label, "TDirectory")
        if selection.only is None or inside:
            self.out.mkdir(path)
        below = directory._subdirectory(key)
        self._take_directory(below, f"{path}/", label, selection, in_place, inside)

    def _require_class(self, path: str, classname: str, label: str, kind: str) -> None:
        """Refuse a name that holds one class in one file and another in the next."""
        classname = kind if kind == "TDirectory" else classname
        before = self.classes.setdefault(path, classname)
        if before != classname:
            raise ValueError(
                f"{path!r} is a {classname} in {label} and a {before} in the files before "
                f"it; hadd merges an object only with objects of its own class"
            )

    def _take_object(
        self, directory: Directory, path: str, keys: list[Key], label: str, in_place: bool
    ) -> None:
        newest = keys[-1]
        self._require_class(path, newest.classname, label, "")
        if newest.classname in TREE_CLASSES:
            if self.trees:
                if not rewritable(directory._read(newest)):
                    self._carry_tree(directory, path, keys, in_place)
                    return
                self._replace(path, newest, in_place)
                self._take_tree(directory, path, newest, label, in_place)
            return
        if not self.others:
            return
        if newest.classname == NTUPLE:
            self._replace(path, newest, in_place)
            self._take_ntuple(directory, path, newest, label)
            return
        if newest.classname in ("TList", "THashList"):
            value: Any = list_record(newest, directory._source, directory._read(newest))
        else:
            known = newest.classname in INFOS
            value = read_for_merging(directory._read(newest), newest.classname) if known else None
        merger = mergeable(value)
        if merger is None:
            self._carry(directory, path, keys, in_place)
            return
        self._replace(path, newest, in_place)
        self.kinds[path] = "merged"
        before = self.values.get(path)
        self.values[path] = value if before is None else _merged(merger, before, value, path, label)

    def _replace(self, path: str, key: Key, in_place: bool) -> None:
        """Have what is merged take the place, and the cycle, of what it was merged from.

        ROOT writes it over the key the file being added to held - ``kOverwrite`` - so a
        file merged into a hundred times holds one cycle. The old record is given up only
        once every input has been taken in, and a merge that failed leaves it.
        """
        if in_place:
            here, leaf = self.out._place(path)
            here._cycles[leaf] = key.cycle - 1
            self.replaced.append((here, leaf, key.cycle))

    def _carry_tree(self, directory: Directory, path: str, keys: list[Key], in_place: bool) -> None:
        """A tree with branches this writer cannot make again: the first input's, copied.

        ROOT's ``hadd`` copies a tree's record rather than write it without the members it
        cannot make again, so the file keeps the tree exactly as the input that came first
        had it. A later input's tree of the same name is left out: a file's tree is read
        through one description of its branches, and the one it holds is the first's.
        """
        if path in self.kinds:
            self.notes[path] = (
                f"{path!r} from {directory._source.name} is left out: the tree this file "
                f"holds has branches that cannot be written again, so it is copied as the "
                f"first input has it rather than merged"
            )
            return
        self._carry(directory, path, keys[-1:], in_place)

    def _take_tree(
        self, directory: Directory, path: str, key: Key, label: str, in_place: bool
    ) -> None:
        tree = directory._read(key)
        where = f"{path!r} in {label}"
        merging = self.values.get(path)
        if merging is None:
            here, leaf = self.out._place(path)
            merging = self.values[path] = TreeMerge(
                here, leaf, tree, where, fast=self.fast, classname=key.classname
            )
            self.kinds[path] = "tree"
        verbatim = self.keep or self.input_codes == self.codes
        merging.add(tree, where, verbatim=verbatim, in_place=in_place)
        self.moved = Moved(*merging.moved)

    def _take_ntuple(self, directory: Directory, path: str, key: Key, label: str) -> None:
        from .ntuples import NtupleMerge, NtupleMergeRefusal

        if not self.said_experimental:
            self.said_experimental = True
            self.notices.append(
                ("Warning", "TFileMerger::MergeRecursive", "Merging RNTuples is experimental")
            )
        ntuple = directory._read(key)
        merging = self.values.get(path)
        if merging is None:
            here, leaf = self.out._place(path)
            merging = self.values[path] = NtupleMerge(
                here, leaf, ntuple, self.ntuple_mode, compression=self.ntuple_compression
            )
            self.kinds[path] = "rntuple"
        try:
            merging.add(ntuple, f"{path!r} in {label}")
        except NtupleMergeRefusal as why:
            # ROOT's RNTuple merger reports through its ``ROOT.NTuple.Merge`` log channel,
            # and its ``TFileMerger`` says that the merge of the RNTuples gave up.
            self.notices.append(("Error", "ROOT.NTuple.Merge", str(why)))
            self.notices.append(
                ("Error", "TFileMerger::MergeRecursive", "Could NOT merge RNTuples!")
            )
            raise

    def _carry(self, directory: Directory, path: str, keys: list[Key], in_place: bool) -> None:
        """An object nothing here merges: every cycle of it copied over, as ROOT does.

        ROOT says nothing about such an object - ``hadd`` carries a ``TF1`` in
        without a word - so neither does this, unless a later file described the
        class another way at the same version (see :meth:`_as_described`).
        """
        self.kinds[path] = "copied"
        if in_place:
            return  # already in the file being written, where it stays
        here, leaf = self.out._place(path)
        for key in keys:
            if not self._as_described(path, key, directory._source):
                continue
            copy_record(here, leaf, key, directory._source, self.infos)

    def _as_described(self, path: str, key: Key, source: Source) -> bool:
        """Will this cycle read back through the description the file now holds of its class?

        ``hadd`` keeps the first file's description of a class and copies later files' bytes
        in beside it. An object reaches other classes - the members' types and the bases' -
        and every one of those is read through the description the file has; a later input
        that described one of them at the same version with other members gives another
        checksum, and a file cannot hold both. It would say one thing about how long the
        record is and hold another's bytes. ROOT's own ``hadd`` copies such a cycle in all
        the same, and reading it back reports ``TBufferFile::CheckByteCount`` and answers
        garbage; this leaves the cycle out, and says so.
        """
        if key.classname not in self.collided:
            return True
        self.notes[path] = (
            f"{key.name!r} from {source.name} is left out: a {key.classname} reaches a "
            f"class this file describes another way at the same version, so those bytes "
            f"would read back as garbage"
        )
        return False

    def _reaches_collision(self, name: str) -> bool:
        """Does a record of ``name`` reach a class this file already describes otherwise?"""
        for other in _reached(name, self.full):
            found = self.full[other]
            held = self.kept.get((other, found[1]))
            if held is not None and held != found[0]:
                return True
        return False

    # -- the end ------------------------------------------------------------

    def finish(self) -> None:
        """Write every object added up; the trees and RNTuples go in as the file closes."""
        for here, leaf, cycle in self.replaced:
            here.delete(leaf, cycle)
        for path, kind in self.kinds.items():
            if kind == "merged":
                self.out[path] = self.values[path]
            elif kind == "rntuple":
                self.values[path].finish()
        for merging in self.values.values():
            if isinstance(merging, TreeMerge):
                self.entries += merging.slow_entries


def _merged(merger: Any, before: Any, value: Any, path: str, label: str) -> Any:
    """One object merged into what came before it, the refusal naming where it is."""
    try:
        return merger(before, value)
    except (ValueError, TypeError) as why:
        raise ValueError(
            f"{path!r} in {label} cannot be merged with the files before it: {why}"
        ) from None


def _open_output(
    output: Any,
    algorithm: str | None,
    level: int | None,
    append: bool,
    force: bool,
    title: str = "",
) -> tuple[WritableFile, bool]:
    """The file being written, and whether it was already there to be added to."""
    exists = _is_local_file(output) and os.path.exists(_local_path(output))
    if append and exists:
        return update(output, compression=algorithm, level=level), True
    if exists and not force:
        raise FileExistsError(
            f"{os.fspath(output)} is already there; merge(..., force=True) - hadd -f - "
            f"writes over it, and append=True - hadd -a - merges into it"
        )
    return create(output, title=title, compression=algorithm, level=level), False


def _opened(target: Any) -> tuple[ROOTFile, bool]:
    """An input as an open file, and whether it was opened here to be closed here."""
    if isinstance(target, ROOTFile):
        return target, False
    return open_root(os.fspath(target) if isinstance(target, os.PathLike) else target), True


def _label(target: Any) -> str:
    return target.name if isinstance(target, ROOTFile) else os.fspath(target)


def _first_codes(inputs: Sequence[Any], skip_errors: bool) -> int:
    """The compression the first input that opens was written with."""
    for target in inputs:
        try:
            opened, owned = _opened(target)
        except (OSError, ROOTError):
            if skip_errors:
                continue
            raise
        codes: int = opened.compression
        if owned:
            opened.close()
        return codes
    return 0


def merge(
    output: Any,
    inputs: Sequence[Any],
    *,
    compression: Any = None,
    force: bool = False,
    fast: bool = True,
    skip_keys: Iterable[str] | None = None,
    only_keys: Iterable[str] | None = None,
    append: bool = False,
    keep_compression: bool | None = None,
    skip_errors: bool = False,
    trees: bool = True,
    others: bool = True,
    title: str = "",
    ntuple_compression: Any = None,
    ntuple_mode: int = 0,
    notices: list[tuple[str, str, str]] | None = None,
) -> Merged:
    """Merge ``inputs`` into one ROOT file at ``output``, as ``hadd output inputs...`` does.

        >>> xrdroot.merge("all.root", ["a.root", "b.root"])                  # doctest: +SKIP
        >>> xrdroot.merge("all.root", paths, compression=505, force=True)     # doctest: +SKIP

    ``inputs`` are anything :func:`~xrdroot.open_root` opens, or files
    already open; ``output`` anything :func:`~xrdroot.create` writes to.
    An output already there is refused unless ``force`` writes over it
    (``hadd -f``) or ``append`` merges into it, what it holds taken as the
    first input (``hadd -a``) - its trees' baskets left where they are, and
    each merged object in the place of the cycle it was merged from.

    ``compression`` is the output's: the first input's unless said, or
    ROOT's number for a setting (``hadd -f505``), or an algorithm's name, or
    a pair of a name and a level. A tree's baskets are copied byte for byte
    when their input was compressed as the output is, or whatever it was
    when ``keep_compression`` says so (``hadd -fk``) - which, unless told
    otherwise, it does when ``compression`` is left alone, and does not
    when a setting is given (``keep_compression=False`` with ``compression``
    left alone is ``hadd -ff``); otherwise each is decompressed and
    compressed again, still without decoding an entry. ``fast=False``
    (``hadd -O``) reads every tree's entries and writes them afresh instead.

    ``skip_keys`` and ``only_keys`` are names - or paths from the top of the
    file, or shell patterns of either - to leave out or to take alone
    (``hadd -L`` with ``-Ltype``); ``trees=False`` leaves the trees out
    (``hadd -T``) and ``others=False`` everything else. ``skip_errors`` passes
    over an input that will not open rather than stopping (``hadd -k``).
    ``title`` is a new output's own, as ``TFile::Open`` gives one; ``hadd``
    leaves it empty. ``ntuple_mode`` is ROOT's merging mode for an RNTuple
    whose fields are not the first one's - :data:`.ntuples.FILTER`, ``STRICT``
    or ``UNION`` - and ``notices``, where given, collects the diagnostics
    ROOT's own merger prints as it goes, as ``(kind, where, text)``:
    ``TFileMerger`` is what prints them.

    What was done comes back as a :class:`Merged`.
    """
    given = list(inputs)
    if not given:
        raise ValueError("a merge needs at least one input to merge")
    _require_distinct(output, given)
    algorithm, level = resolve_compression(compression, _first_codes(given, skip_errors))
    ntuple_setting = (
        None if ntuple_compression is None else resolve_compression(ntuple_compression, 0)
    )
    keep = compression is None if keep_compression is None else keep_compression
    out, appending = _open_output(output, algorithm, level, append, force, title)
    merger = _Merger(
        out,
        fast,
        keep,
        trees,
        others,
        ntuple_compression=ntuple_setting,
        ntuple_mode=ntuple_mode,
    )
    selection = _Selection(skip_keys, only_keys)
    skipped = _run_merge(merger, out, output, given, selection, appending, skip_errors, notices)
    for note in merger.notes.values():
        warnings.warn(note, MergeWarning, stacklevel=2)
    return Merged(merger.kinds, merger.moved, merger.entries, skipped)


def _run_merge(
    merger: _Merger,
    out: WritableFile,
    output: Any,
    given: list[Any],
    selection: _Selection,
    appending: bool,
    skip_errors: bool,
    notices: list[tuple[str, str, str]] | None,
) -> list[str]:
    """Take every input into ``merger``, closing ``out`` and forwarding any notices."""
    skipped: list[str] = []
    try:
        with out:
            if appending:
                _take_output(merger, output, selection)
            for target in given:
                _take_input(merger, target, selection, skip_errors, skipped)
            merger.finish()
    finally:
        if notices is not None:
            notices.extend(merger.notices)
    return skipped


def _require_distinct(output: Any, inputs: list[Any]) -> None:
    if not _is_local_file(output):
        return
    mine = os.path.realpath(_local_path(output))
    for target in inputs:
        if _is_local_file(target) and os.path.realpath(_local_path(target)) == mine:
            raise ValueError(
                f"{os.fspath(output)} is the output and one of the inputs; append=True merges "
                f"into a file that is already there, and a file is never read while it is "
                f"written over"
            )


def _take_output(merger: _Merger, output: Any, selection: _Selection) -> None:
    """What a file being appended to already holds, taken in as the first input."""
    with open_root(os.fspath(output)) as there:
        merger.take(there, os.fspath(output), selection, in_place=True)


def _take_input(
    merger: _Merger, target: Any, selection: _Selection, skip_errors: bool, skipped: list[str]
) -> None:
    """One input, opened, taken in and closed - or passed over, if told to and it will not open."""
    label = _label(target)
    try:
        opened, owned = _opened(target)
    except (OSError, FormatError) as why:
        if not skip_errors:
            raise
        skipped.append(label)
        merger.notes[label] = f"{label} is passed over: {why}"
        return
    try:
        merger.take(opened, label, selection, in_place=False)
    finally:
        if owned:
            opened.close()
