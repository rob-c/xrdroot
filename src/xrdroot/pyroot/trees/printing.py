"""``TTree::Print`` and ``TTree::Show``: the text ROOT prints, laid out as it lays it out.

The formats are ``TTree::Print``'s and ``TBranch::Print``'s ``printf``
strings, and a long branch title is broken where ``TBranch::Print`` breaks
it - at a colon, before the line would pass column 77, the next line
starting ``*         |``. ``Show`` is ``TTree::Show``'s: a leaf's name in
fifteen columns, at most twenty of its values, and the line broken after the
first value and then every five (for floating point and text) or ten (for
integers) - ROOT's own arithmetic, kept exactly. A leaf of a split branch is
the exception, because ``TTree::Show`` hands it to ``TLeafElement::PrintValue``:
its branch prints the whole line itself, so a collection's own leaf is one line
of how many objects it holds and a split member's values are never broken.

The byte counts are this reader's: the baskets' sizes as the file records
them, which for a tree written here are the sizes this writer's baskets
took, and for ROOT's own trees are ROOT's, less the few hundred bytes ROOT
adds for the size of the branch record itself.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import Any

import numpy as np

from .layout import BranchInfo, LeafInfo
from .memory import tree_record

__all__ = ["tree_lines", "branch_lines", "show_lines"]

#: The column a line of ``Print`` ends at, before its closing star.
LINE_END = 77
#: The line of stars around a tree's header.
STARS = "*" * 78
#: The line of dots after each branch.
DOTS = "*" + "." * 76 + "*"
#: The types of a member ``PrintValueAux`` prints with ``%f``, where a ``Double32_t`` has ``%g``.
SINGLE = ("Float_t", "Float16_t")
#: How many values of one leaf ``Show`` prints at most: its ``lenmax``.
SHOW_MAX = 20
#: The leaf classes ``Show`` puts five values to a line for, rather than ten.
FIVE_A_LINE = ("TLeafF", "TLeafD", "TLeafC", "TLeafF16", "TLeafD32")
#: The class of a record that names none, by a member only that class's streamer writes, the
#: more specific first: ``TRefArray`` writes the identifiers it refers to as ``TRef`` does not.
#: ROOT prints the type the member was *declared* with - ``TRef`` for a ``TRef`` - which only
#: the file's streamer information names here, so the record's own members have to say it.
RECORD_CLASSES = (("fUIDs", "TRefArray"), ("fPID", "TRef"))


def _ratio(tot: int, zipped: int) -> float:
    return (tot + 0.00001) / zipped if zipped else 1.0


def tree_lines(
    name: str,
    title: str,
    entries: int,
    branches: Sequence[BranchInfo],
    key: Any = None,
    record: int | None = None,
    packed: int = 0,
    regrown: int = 0,
) -> list[str]:
    """The header ``TTree::Print`` puts above the branches.

    ROOT counts the tree's own key and record in its totals; ``key`` is the
    :class:`xrdroot.Key` the tree was read from, when whoever read it says,
    ``record`` the length of the tree's key and record when it is known
    otherwise - in memory, or written in this session - and ``packed`` that
    record's bytes on file. ROOT counts the record as it would write it today, which
    is ``regrown`` bytes more than the file's. Without a key the tree is one made here, and ROOT's
    total is then the baskets plus whatever the tree streams to, which
    :func:`tree_record` counts when every branch is one it can count.
    """
    every = [below for branch in branches for below in branch.walk()]
    tot = sum(branch.tot_bytes for branch in every)
    zipped = sum(branch.zip_bytes for branch in every)
    total = tot + _own_record(name, title, branches, key, record) + regrown
    on_file = zipped + packed if key is None else zipped + key.nbytes
    return [
        STARS,
        f"*Tree    :{name:<10}: {title:<54} *",
        f"*Entries : {entries:8d} : Total = {total:15d} bytes  File  Size = {on_file:10d} *",
        f"*        :          : Tree compression factor = {_ratio(tot, zipped):6.2f}"
        "                       *",
        STARS,
    ]


def _own_record(
    name: str, title: str, branches: Sequence[BranchInfo], key: Any, record: int | None
) -> int:
    """What the tree's own record adds to its branches' bytes, as ``TTree::Print`` counts it.

    ROOT streams the tree object itself - ``b.Length()`` - and adds the key and
    the record of the file's key only for a tree read from a file: a tree that is
    new has neither, so nothing but its streamed self is added, and the baskets
    count only once it has been written (``TBranch::GetTotalSize`` adds them only
    while ``fZipBytes`` is set).
    """
    if key is not None:
        return int(key.keylen) + (int(key.objlen) if record is None else record)
    return record if record is not None else (tree_record(name, title, branches) or 0)


def _title(branch: BranchInfo) -> str:
    """What ``TBranch::Print`` shows for a title: the leaf's type when the title says nothing."""
    text = "" if branch.title == branch.name else branch.title
    if len(branch.leaves) != 1:
        return text
    if len(text) >= 2 and text[-2] == "/" and text[-1].isalpha():
        return text
    return branch.leaves[0].typename + (f" {text}" if text else "")


def _pieces(text: str) -> Iterator[str]:
    """A title in the pieces ``TBranch::Print`` wraps it by: up to and with each colon."""
    begin = 0
    while begin < len(text):
        end = begin + 1
        while end < len(text) - 1 and text[end] != ":":
            end += 1
        yield text[begin : end + 1]
        begin = end + 1


def _wrapped(head: str, text: str) -> str:
    line, column = head, len(head)
    for piece in _pieces(text):
        if column + len(piece) >= LINE_END + 1:
            line += " " * (LINE_END - column) + "*\n*" + " " * 9 + "| "
            column = 12
        line += piece
        column += len(piece)
    return line + " " * (LINE_END - column) + "*"


def branch_lines(branch: BranchInfo, count: int) -> list[str]:
    """The four lines ``TBranch::Print`` prints for one branch, numbered ``count``."""
    text = _title(branch)
    head = f"*Br{count:5d} :{branch.name:<9} : "
    first = head + f"{text or ' ':<54}"
    first = _wrapped(head, text) if len(first) > LINE_END else first.ljust(LINE_END) + "*"
    ratio = _ratio(branch.tot_bytes, branch.zip_bytes)
    where = f"File Size  = {branch.zip_bytes:10d} *"
    if not branch.zip_bytes and not branch.baskets:
        where = "One basket in memory    *"  # what ROOT says of a branch not yet written
    total = branch.tot_bytes + branch.streamed
    return [
        first,
        f"*Entries :{branch.entries:9d} : Total  Size={total:11d} bytes  {where}",
        f"*Baskets :{branch.baskets:9d} : Basket Size={branch.basket_size:11d} bytes  "
        f"Compression= {ratio:6.2f}     *",
        DOTS,
    ]


def element_lines(branch: BranchInfo, count: int) -> tuple[list[str], int]:
    """``TBranchElement::Print``: a split object's heading, then each branch under it.

    The top of a split object (``fID`` -2) prints a heading of its own; a
    branch holding others and a count (``fType`` 2 or more) prints as a
    branch too; then come the branches under it, numbered on from ``count``.
    What comes back is the lines and the number the next branch takes.
    """
    if not branch.children:
        return branch_lines(branch, count), count + 1
    lines: list[str] = []
    if branch.fid == -2:
        heading = f"{branch.name:<66}"
        if branch.title != branch.name:
            heading = f"{branch.name:<9} : {branch.title:<54}"
        lines += [
            f"*Branch  :{heading} *",
            f"*Entries : {branch.entries:8d} : BranchElement (see below)"
            "                              *",
            DOTS,
        ]
    if branch.btype >= 2:
        lines += branch_lines(branch, count)
        count += 1
    for child in branch.children:
        more, count = element_lines(child, count)
        lines += more
    return lines, count


def _printed(leaf: LeafInfo, value: Any) -> str:
    """One value as ``TLeaf::PrintValue`` prints it: ``%g`` for floating point, else whole - but
    ``%f`` for a member of single precision, as ``TStreamerInfo::PrintValueAux`` has it.

    A value that is one object's members rather than a number is an object ROOT streams
    itself - a ``TRef`` - which it prints as the class the value names, or, when the record
    names no class, as the reference its members are, and failing that as the pointer ROOT
    would have shown.
    """
    if isinstance(value, Mapping):
        return _record_class(value) or "->"
    number = np.asarray(value).item()
    if isinstance(number, float):
        single = leaf.classname == "TLeafElement" and leaf.typename in SINGLE
        return f"{number:f}" if single else f"{number:g}"
    return str(int(number))


def _record_class(value: Mapping[str, Any]) -> str | None:
    """The class a record of one object's members names, or ``None`` when nothing says it."""
    named = value.get("classname")
    if named:
        return str(named)
    found = [name for member, name in RECORD_CLASSES if member in value]
    return found[0] if found else None


def _values(value: Any) -> list[Any]:
    return list(np.asarray(value).reshape(-1)[:SHOW_MAX])


def _per_line(leaf: LeafInfo) -> int:
    """How many values of one leaf go to a line, zero for a leaf that does not break lines.

    A leaf of a split branch - a ``TLeafElement`` - is printed by
    ``TLeafElement::PrintValue``, which hands the work to its branch: a
    ``TBranchElement`` prints a collection's member value after value with
    nothing but a comma between them, whatever their type. Only
    ``TTree::Show``'s own loop breaks a line, after the first value and then
    every five for floating point and text, every ten for integers.
    """
    if leaf.classname == "TLeafElement":
        return 0
    return 5 if leaf.classname in FIVE_A_LINE or leaf.vector else 10


def _joined(leaf: LeafInfo, value: Any) -> str:
    if leaf.text:
        return str(value)
    if leaf.vector:  # ROOT prints where the vector is, not what is in it
        return f"({leaf.typename}*)0x{id(value):x}"
    per_line = _per_line(leaf)
    text = ""
    for at, each in enumerate(_values(value)):
        if at:  # after every value but the last, and a new line after the first and each run
            broke = per_line and (at - 1) % per_line == 0
            text += ", " + ("\n" + " " * 18 if broke else "")
        text += _printed(leaf, each)
    return text


def _count_leaf(leaf: LeafInfo) -> bool:
    """Is this leaf the count ``ROOT`` keeps in a branch of objects?

    A branch of a ``TClonesArray`` - or of any other collection - has one leaf that
    stands for the whole collection and is named after its branch with an
    underscore (``TLeafElement::GetFullName`` makes that name), whose value is
    the members of every object in it. ROOT prints that leaf as the branch's name
    and the number of objects, and nothing else: the members come on the leaves of
    the branches split out of it.
    """
    return leaf.name == f"{leaf.branch}_"


def _objects_in(record: Mapping[str, Any]) -> int:
    """How many objects of a collection a count leaf's own record holds.

    Every member of it holds one value per object, so the first member's outer length is
    the count; a member that is one object's member rather than every object's says
    nothing about it.
    """
    for held in record.values():
        if isinstance(held, (str, bytes, Mapping)):
            continue
        shape = np.shape(held)
        return int(shape[0]) if shape else 1
    return 0  # a collection with nothing in it holds no member to count


def show_lines(entry: int, leaves: Sequence[tuple[LeafInfo, Any]]) -> list[str]:
    """What ``TTree::Show`` prints for one entry, given each leaf and its value in it."""
    lines = [f"======> EVENT:{entry}"]
    for leaf, value in leaves:
        said = _object_said(leaf, value)
        if said is not None:
            lines.append(f" {leaf.branch:<15} = {said}")
        elif isinstance(value, Mapping):
            # A branch that holds a whole object with nothing split out of it hands back the
            # object's members, not a number: ROOT prints the object's members, one a line.
            lines += _record_lines(leaf, value)
        elif leaf.text or leaf.vector or len(_flattened(value)):
            lines.append(_member_line(leaf, value))
    return lines


def _object_said(leaf: LeafInfo, value: Any) -> str | None:
    """What stands for an object in its leaf's line; ``None`` for a leaf of anything else."""
    if getattr(leaf, "pointer", ""):  # a split object's top: where the object is, ROOT's way
        return f"({leaf.pointer}*)0x{id(value):x}"
    if _points(leaf):  # a member pointing at an object: where that is
        return f"({leaf.typename}){id(value):x}"
    if not isinstance(value, Mapping):
        return None
    if _count_leaf(leaf):  # a collection: ROOT prints how many objects it holds
        return str(_objects_in(value))
    return _record_class(value)  # a ``TRef``, whose name is its class's


def _member_line(leaf: LeafInfo, value: Any) -> str:
    """One leaf's line: a branch of objects' by its branch's name, which ``TBranchElement``
    prints - ``fEventTime[3]``, where its leaf is ``fEventTime`` - and a fixed array of every
    object as ``TStreamerInfo::PrintValueAux`` lays it out."""
    element = leaf.classname == "TLeafElement"
    name = leaf.branch if element else leaf.name
    if _arrays_of_objects(value):
        return f" {name:<15} = {', '.join(_counted(leaf, one) for one in value[:SHOW_MAX])}"
    texts = _texts(value)
    if texts is not None:
        return f" {name:<15} = {', '.join(texts)}"
    if element and _counts_itself(leaf):
        return f" {name:<15} = {_counted(leaf, value)}"
    if element and getattr(leaf, "size", 1) > 1:
        return f" {name:<15} = {_arrays(leaf, value)}"
    return f" {name:<15} = {_joined(leaf, value)}"


def _flattened(value: Any) -> Any:
    """What is counted to say whether a leaf holds anything: its values, or its arrays."""
    return value if _arrays_of_objects(value) else np.reshape(value, -1)


def _arrays_of_objects(value: Any) -> bool:
    """Is it an array of its own length in every object of a collection?"""
    return isinstance(value, list) and bool(value) and isinstance(value[0], np.ndarray)


def _points(leaf: LeafInfo) -> bool:
    """Is it a member that points at one object - not at characters, which are its value?"""
    typename = getattr(leaf, "typename", "")
    return bool(typename.endswith("*")) and typename != "char*"


def _counts_itself(leaf: LeafInfo) -> bool:
    """Is it an array another member counts, ``Double32_t *fClosestDistance; //[fNvertex]``? A
    member of every object of a collection is counted too, by the leaf of how many there are."""
    return bool(leaf.counter) and not str(leaf.counter).endswith("_")


def _counted(leaf: LeafInfo, value: Any) -> str:
    """An array another member counts, as ``PrintValueAux`` and its ``PrintCR`` print it: they
    are told its length is the pointer's, one, so the new line that ends an array comes after
    the first value, and a comma after every other."""
    per_line = ARRAY_LINE.get(leaf.typename, ARRAY_LINE_DEFAULT)
    text = ""
    for at, each in enumerate(np.asarray(value).reshape(-1)):
        broke = at and at % per_line == per_line - 1
        text += f"{_printed(leaf, each)} " + (", " if at else "\n")
        text += "\n" + " " * 20 if broke else ""
    return text


def _arrays(leaf: LeafInfo, value: Any) -> str:
    """Every object's fixed array, each value followed by a space and then a comma - or, after
    an object's last, a new line - and the objects themselves a comma apart: ``PrintValueClones``
    round ``PrintValueAux``'s arrays, whose closing new line leaves a blank one under them. No
    more objects are printed than of anything else."""
    flat = np.asarray(value).reshape(-1)[: SHOW_MAX * leaf.size]
    per_line = ARRAY_LINE.get(leaf.typename, ARRAY_LINE_DEFAULT)
    objects = [flat[at : at + leaf.size] for at in range(0, len(flat), leaf.size)]
    return ", ".join(_array(leaf, one, per_line) for one in objects)


def _array(leaf: LeafInfo, values: Any, per_line: int) -> str:
    """One object's array, as ``PrintValueAux`` and its ``PrintCR`` print it: a ``char[]``'s
    values the characters they are, the nulls after its text among them."""
    characters = leaf.typename in ("Char_t", "Bool_t")
    text = ""
    for at, each in enumerate(values):
        text += f"{chr(int(each) & 0xFF) if characters else _printed(leaf, each)} "
        if at == len(values) - 1:
            text += "\n"
        else:
            text += ", " + ("\n" + " " * 20 if at % per_line == per_line - 1 else "")
    return text


#: How many of an array's values ``PrintCR`` puts on a line, by their type: twenty one-byte
#: values, ten of two or four bytes - but an unsigned int's - and five of anything else.
ARRAY_LINE = {
    **dict.fromkeys(("Bool_t", "Char_t", "UChar_t"), 20),
    **dict.fromkeys(("Short_t", "Int_t", "UShort_t"), 10),
}
ARRAY_LINE_DEFAULT = 5


def _numbers_or_text(value: Any) -> bool:
    """Is this a value ``TLeaf::PrintValue`` can print as numbers - a ``char[]``'s text is not,
    which the caller has already taken out?"""
    flat = np.asarray(value).reshape(-1)
    return bool(flat.size) and flat.dtype.kind in "biufc"


def _texts(value: Any) -> list[str] | None:
    """The strings a member of a ``TString`` per object holds - one name per object of a split
    collection - or ``None`` when the member is not text."""
    flat = np.asarray(value).reshape(-1)
    if not flat.size or flat.dtype.kind not in "US":
        return None
    return [_text_of(each) for each in flat[:SHOW_MAX]]


def _is_characters(value: Any) -> bool:
    """Is this a ``char[N]`` as the reader hands one back - a run of ``int8``?"""
    return isinstance(value, np.ndarray) and value.ndim == 1 and value.dtype == np.int8


def _text_of(value: Any) -> str:
    """The C string a ``char[]`` holds: its bytes up to the first NUL, as ``TLeafC`` reads it."""
    if isinstance(value, np.ndarray):
        value = value.tobytes()
    if isinstance(value, bytes):
        value = value.split(b"\x00", 1)[0].decode("utf-8", "replace")
    return str(value)


def _record_lines(leaf: LeafInfo, value: Mapping[str, Any], depth: int = 1) -> list[str]:
    """One object's members as ``Show`` prints them, a base's members where the base is."""
    lines: list[str] = []
    for name, held in value.items():
        if isinstance(held, Mapping):
            lines += _record_lines(leaf, held, depth + 1)
            continue
        one = _one_member(leaf, name, held, depth)
        if one is not None:
            lines.append(one)
    return lines


def _one_member(leaf: LeafInfo, name: str, held: Any, depth: int) -> str | None:
    """One member as ``Show`` prints it: its text, its numbers, or ``->`` for a pointer.

    A collection of objects - a ``TClonesArray`` - is a pointer ROOT prints as ``->`` rather
    than expanding, and a member that is an object is printed by its own lines instead; Show
    is one entry's numbers, not the whole tree under it.
    """
    marker = f" {'  ' * (depth - 1)}{name:<15} ="
    if isinstance(held, (str, bytes)) or _is_characters(held):  # a char[] member: its text
        return f"{marker} {_text_of(held)}"
    texts = _texts(held)
    if texts is not None:  # a TString member: every object of the collection's own
        return f"{marker} {', '.join(texts)}"
    if _numbers_or_text(held):
        return f"{marker} {_joined(leaf, held)}"
    return None if held is None or np.size(held) == 0 else f"{marker} ->"
