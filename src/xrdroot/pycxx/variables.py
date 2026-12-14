"""The variables programs declared outside any function, which a line run later reads and writes.

An interpreter has one translation unit, so a line ``running = false;`` ends a program run before
it that says ``while (running)`` of a global of its own. Here a program is a Python module and
its variables are that module's, so what is kept is where each one is, not what it is worth -
which is all that :data:`~.runtime.namespace.DECLARED`, made for functions and classes, could
say: a line asks for a name and is given what it holds now, and what a line writes the program
reads next.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .ctype import FLOATING, INTEGRAL
from .runtime.arith import f32, wrap
from .runtime.cells import Cell

__all__ = ["VARIABLES", "Variable", "keep_variables"]


@dataclass
class Variable:
    """One variable of a program: the module it is in, its name, and the number it is, if one."""

    module: dict[str, Any]
    name: str
    ctype: str = ""

    def read(self) -> Any:
        held = self.module[self.name]
        return held.value if isinstance(held, Cell) else held

    def write(self, value: Any) -> None:
        """``n = 7.9``: the variable is an ``int`` whoever writes to it, and takes 7."""
        held, value = self.module[self.name], stored(value, self.ctype)
        if isinstance(held, Cell):
            held.value = value
        else:
            self.module[self.name] = value


#: The variables of the programs run so far, by name: the last to declare a name has it.
VARIABLES: dict[str, Variable] = {}


def keep_variables(module: dict[str, Any], declared: dict[str, str]) -> None:
    """Note where the variables a program ``declared``, each with its type, are found."""
    VARIABLES.update({name: Variable(module, name, ctype) for name, ctype in declared.items()
                      if name in module})  # fmt: skip


def stored(value: Any, ctype: str) -> Any:
    """``value`` as a variable of the arithmetic type ``ctype`` holds it, or else as it is."""
    if ctype == "bool":
        return bool(value)
    if ctype in INTEGRAL:
        return wrap(value, INTEGRAL[ctype], not ctype.startswith("unsigned"))
    if ctype in FLOATING:
        return f32(value) if ctype == "float" else float(value)
    return value
