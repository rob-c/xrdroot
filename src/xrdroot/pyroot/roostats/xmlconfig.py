"""``RooStats::HistFactory::ConfigParser``, whose elements are ``TXMLNode``s.

The engine reads its documents itself, so ``GetMeasurementsFromXML`` and
``ParseChannelXMLFile`` are the engine's as they are. A macro may also read a
document with ``TDOMParser`` and hand the parser one node of it; that node's own
element is what the engine is then given.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ...histfactory.configparser import ConfigParser as _Engine

__all__ = ["ConfigParser"]

#: The methods of ROOT's class that take a node.
OF_A_NODE = (
    "ActivateStatError",
    "CreateDataElement",
    "CreateMeasurementFromDriverNode",
    "CreateSampleElement",
    "CreateStatErrorConfigElement",
    "MakeHistoFactor",
    "MakeHistoSys",
    "MakeNormFactor",
    "MakeOverallSys",
    "MakeShapeFactor",
    "MakeShapeSys",
    "ParseFunctionConfig",
)


def _of_a_node(name: str) -> Callable[[Any, Any], Any]:
    """The engine's method ``name``, given a ``TXMLNode`` or - by the engine - an element."""
    method = getattr(_Engine, name)

    def call(self: Any, node: Any) -> Any:
        return method(self, getattr(node, "_node", node))

    call.__name__, call.__doc__ = name, method.__doc__
    return call


#: ``RooStats::HistFactory::ConfigParser``.
ConfigParser = type("ConfigParser", (_Engine,), {
    "__doc__": _Engine.__doc__, "__module__": __name__,
    **{name: _of_a_node(name) for name in OF_A_NODE},
})  # fmt: skip
