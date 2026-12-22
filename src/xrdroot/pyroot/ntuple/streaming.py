"""Class streamers inside an RNTuple use ROOT object records and a shared footer dictionary."""

from __future__ import annotations

from contextvars import ContextVar
from functools import lru_cache
from typing import Any

from ...buffer import Buffer
from ...errors import UnsupportedFeatureError
from ...interp import _members, _streamed
from ...rdobjects import DescribedSource, _layout
from ...writer import WBuffer, _streamers, info_entry
from ..core.declared import catalogue_for, payload_of

#: Each fill context can encounter new dynamic classes while filling its own rows.
Infos = dict[tuple[str, int], bytes]
#: A snapshot of a nested member contributes layouts to the same sink as its parent.
CURRENT: ContextVar[Infos] = ContextVar("ntuple_streamers")


def requested(name: str) -> bool:
    """Only an explicitly selected class switches from native fields to an object record."""
    from ..core.interpmeta import class_attributes

    attributes = class_attributes(name)
    return bool(attributes and attributes.GetPropertyAsString("rntupleStreamerMode") == "true")


def descriptions(fields: Any) -> Infos:
    """Even a file with no entries needs the static class descriptions."""
    from .model import _children

    infos: Infos = {}
    for _, kind in fields:
        if kind.streamed:
            for name, layout in catalogue_for(kind.cxx).entries().items():
                infos[name, layout[1]] = info_entry(name, *layout)
        else:
            infos.update(descriptions(_children(kind)))
    return infos


def encode(value: Any) -> bytes:
    obj = payload_of(value)
    if obj is None:
        raise UnsupportedFeatureError(
            "A streamed RNTuple object needs a class dictionary. Declare the class before filling."
        )
    data, _used, entries = obj.root_payload(0)
    CURRENT.get().update(entries)
    return data


def metadata(infos: Infos) -> bytes:
    """The extra type information is a counted TList, including its class tag."""
    buf = WBuffer()
    tag = buf.tag("TList")
    buf.raw(_streamers({}, infos, keylen=len(buf.data)))
    buf.end(tag)
    return bytes(buf.data)


@lru_cache(maxsize=32)
def _layouts(infos: tuple[bytes, ...]) -> dict[str, Any]:
    from ...streamers import FULL

    classes = {**FULL, "TList": lambda buf: buf.tlist(FULL)}
    return {
        name: _layout(layout[2])
        for raw in infos
        for name, layout in Buffer(raw).any(classes)
    }


def unpack(name: str, data: Any) -> Any:
    """Read using the member order on disk before applying the current dictionary."""
    catalogue = catalogue_for(name, warn=False)
    source: Any = DescribedSource(catalogue, _layouts(data.infos), DescribedSource(catalogue))
    return _streamed(_members(name, source))(Buffer(data))
