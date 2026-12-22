"""Read rootcling's persisted TProtoClass records without executing a shared library."""

from __future__ import annotations

from pathlib import Path
from typing import Any, NamedTuple

from ...buffer import Buffer
from ...errors import FormatError, UnsupportedFeatureError
from ...file import open_root
from ...pyroot.core.reflection import PCM_CLASSES


class _Field(NamedTuple):
    name: str
    spelling: str
    title: str
    dimensions: tuple[int, ...]
    offset: int


def _version(buf: Buffer, kind: str) -> int | None:
    version, end = buf.header()
    if version != 2:
        raise UnsupportedFeatureError(
            f"The dictionary contains {kind} version {version}. "
            "Regenerate the dictionary with ROOT 6.40 or supply its header."
        )
    return end


def _named(buf: Buffer) -> tuple[str, str]:
    """The TDictionary base carries the object's TNamed and an optional attribute map."""
    _, end = buf.header()
    named = buf.named()
    buf.resume(end)
    return named


def _base(buf: Buffer) -> str:
    _, end = buf.header()
    name, _ = _named(buf)
    buf.resume(end)
    return name


def _field(buf: Buffer) -> _Field:
    end = _version(buf, "TDataMember")
    name, title = _named(buf)
    offset = buf.i64()
    buf.i32()  # STL kind
    buf.i64()  # property bits
    count = buf.i32()
    if count < 0:
        raise FormatError("A dictionary field has a negative array dimension count.")
    dims = tuple(buf.i32s(count)) if buf.u8() else ()
    buf.string()  # array index expression
    buf.string()  # unqualified type
    spelling = buf.string()
    buf.resume(end)
    return _Field(name, spelling, title, dims, offset)


def _no_constructor(cls: type, *args: Any) -> Any:
    raise UnsupportedFeatureError(
        f"The saved dictionary contains only the layout of {cls.__name__}. "
        "Load the class header or a native PyCXX dictionary to construct instances."
    )


def _descriptor(name: str, bases: tuple[str, ...], fields: list[_Field], size: int) -> type:
    layout = tuple(field[:4] for field in fields)
    offsets = {field.name: field.offset for field in fields}
    return type(name, (), {
        "__cpp_name__": name,
        "__new__": _no_constructor,
        "_cxx_layout_": (name, bases, layout),
        "_cxx_offsets_": offsets,
        "_cxx_size_": size,
    })


def _record(buf: Buffer) -> type:
    end = _version(buf, "TProtoClass")
    name, _ = buf.named()
    bases = buf.any({"TList": lambda b: b.tlist({"TBaseClass": _base})})
    buf.any({})  # TListOfEnums
    buf.skip_record()  # vector<TProtoRealData>
    _, data_end = buf.header()
    fields = [buf.any({"TDataMember": _field}) for _ in range(buf.i32())]
    buf.resume(data_end)
    buf.skip_record()  # dependent class names
    size = buf.i32()
    buf.resume(end)
    return _descriptor(name, tuple(bases or ()), fields, size)


def layouts(path: str | Path) -> dict[str, type]:
    """Only publish layouts when the entire class array has been read successfully."""
    with open_root(path) as source:
        buf = source.key("__ProtoClasses").buffer(source._source)
        entries = buf.objarray({"TProtoClass": _record})
    return {cls.__name__: cls for cls in entries}


def read_layouts(path: str) -> None:
    """Metadata-only loading never invokes the compiler."""
    PCM_CLASSES.update(layouts(path))


def companion(path: Path) -> Path:
    """A rootmap can identify the declaration header for a trusted dictionary."""
    stem = path.name.removesuffix("_rdict.pcm")
    rootmap = path.with_name(stem + ".rootmap")
    headers: set[str] = set()
    selected = False
    for line in map(str.strip, rootmap.read_text(encoding="utf-8").splitlines()):
        if line.startswith("["):
            library = line[1:].partition("]")[0].strip().partition(" ")[0]
            selected = Path(library).stem == stem
        elif selected and line.startswith("header "):
            headers.add(line[7:].strip())
    if len(headers) != 1:
        raise ValueError("Supply a header explicitly when the rootmap has no unique header.")
    return (rootmap.parent / headers.pop()).resolve(strict=True)


def _fields(layout: Any) -> dict[str, str]:
    """Compare the full type including fixed dimensions even when Clang spells them inline."""
    return {
        name: "".join(spelling.split()) + "".join(f"[{n}]" for n in dims)
        for name, spelling, _, dims in layout[2]
    }


def check(records: dict[str, type], saved: dict[str, type]) -> None:
    """Attach titles and array bounds only to new, unpublished descriptors with matching ABI."""
    for name, layout in saved.items():
        record: Any = records.get(name)
        if record is None:
            raise ValueError(f"The native declarations are missing the saved class {name}.")
        if _identity(record) != _identity(layout):
            raise ValueError(f"The native layout of {name} differs from its rootcling dictionary.")
        record._cxx_layout_ = vars(layout)["_cxx_layout_"]


def _identity(cls: Any) -> tuple[Any, ...]:
    layout = cls._cxx_layout_
    return cls._cxx_size_, layout[1], _fields(layout), cls._cxx_offsets_
