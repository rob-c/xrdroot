"""What a unit of C++ declares at its top, typed as cling prints the types.

An interactive prompt translates everything typed so far as one unit, and
prints an expression's value as cling does - ``(int) 4``, ``(TH1F *)
0x...`` - which needs the type the translator worked out, not the Python
value's: an ``int`` and a ``long long`` are one Python ``int``. The
translation runs in ROOT's dialect, as every macro here does, so ROOT's
typedefs and names mean at the prompt what they mean in a macro.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from ..pycxx.ctype import CType
from ..pycxx.dialect import using
from ..pycxx.emit_module import Translator
from ..pycxx.parse_decl import parse
from ..pycxx.preprocessor import preprocess
from ..pycxx.program import KnownCall, Program, by_reference
from ..pycxx.runtime.namespace import DECLARED
from ..pycxx.translation import Translation, template_parameters
from .dialect import ROOT as DIALECT

__all__ = ["translate_declaring", "declared_functions", "forget"]


def translate_declaring(
    source: str,
    file: str = "<macro>",
    directories: list[Path] | None = None,
    dialect: Any = None,
    addressed: frozenset[str] = frozenset(),
    known: Mapping[str, tuple[str, Sequence[tuple[str, bool]]]] = {},
) -> tuple[Translation, dict[str, tuple[str, str | None]]]:
    """``source`` translated, with each variable it declares at its top: Python name and C++ type.

    Each type is spelled as cling prints it, ``const char *`` or
    ``std::vector<int>``, or is ``None`` where the translator does not know it
    (``auto`` of a call into ROOT). ``dialect`` is ROOT's unless given: the session's,
    with the macros defined so far.
    """
    with using(dialect or DIALECT):
        tokens, included = preprocess(source, file, directories)
        unit = parse(tokens)
        program = Program(unit)
        #: The names this session has already taken the address of somewhere - a line that has
        #: run and is not part of ``source`` any more. They live in cells from then on.
        program.global_cells |= set(addressed)
        #: Functions a ``.L`` loaded outside this ``source``: a call of one is converted as C++
        #: converts it, and its value is printed as the type it returns.
        for name, (returns, params) in known.items():
            program.known_calls[name] = KnownCall(
                CType(returns), tuple(CType(each) for each, _ in params),
                tuple([written for _, written in params]))  # fmt: skip
        translator = Translator(program, file, Path(file).stem)
        out = translator.translate()
        declared: dict[str, tuple[str, str | None]] = {}
        for name in program.globals:
            symbol = translator.lookup(name)
            assert symbol is not None  # every global is declared before any is translated
            declared[name] = symbol.py, _spelled(symbol.ctype)
    made = Translation(out.text(), file, out.source_map(), translator.entry,
                       [str(path) for path in included], unit.unnamed is not None,
                       translator.entry_returns, None, template_parameters(program))  # fmt: skip
    made.functions = declared_functions(program)
    return made, declared


def declared_functions(
    program: Any,
) -> dict[str, tuple[str, tuple[tuple[str, bool], ...]]]:
    """The functions ``program`` declares, each one's return type and its parameters.

    ``.L f.C`` runs its macro in a translation of its own, and the prompt afterwards calls what
    it declared; this is what :func:`translate_declaring`'s ``known`` wants handed back, so a
    later line's ``sq(3)`` is ``double`` and its argument converted. A ``void`` function's
    return type alone tells the prompt to print nothing.
    """
    found: dict[str, tuple[str, tuple[tuple[str, bool], ...]]] = {}
    for name, overloads in program.functions.items():
        chosen = next((func for func in overloads if func.body is not None), overloads[0])
        if chosen.template is not None:
            continue
        found[name] = (
            _called_spelling(chosen.returns),
            tuple((_called_spelling(param.ctype), by_reference(param.ctype))
                  for param in chosen.params),
        )  # fmt: skip
    return found


def _called_spelling(ctype: Any) -> str:
    """A type as the prompt's own spellings write it, ``void`` when a function has none."""
    return _spelled(ctype) or "void"


def _spelled(ctype: Any) -> str | None:
    """A C++ type as cling prints it: ``const char *``, ``std::vector<double>``, ``int[3]``."""
    if ctype is None or ctype.is_auto:
        return None
    const = "const " if ctype.const else ""
    stars = f" {'*' * ctype.pointer}" if ctype.pointer else ""
    dims = "".join(f"[{'' if dim is None else dim}]" for dim in ctype.dims)
    return f"{const}{_named(ctype)}{stars}{dims}"


def _named(ctype: Any) -> str:
    """A type's name with its template arguments: ``std::map<int, std::string>``."""
    # A non-type argument, ``std::array<int, 3>``'s ``3``, is a literal: its value is its spelling.
    args = [_spelled(arg) if hasattr(arg, "pointer") else str(getattr(arg, "value", arg))
            for arg in ctype.args]  # fmt: skip
    name: str = ctype.name
    if not args:
        return name
    inside = ", ".join(map(str, args))
    # clang writes ``> >`` where two template argument lists close together, as C++03's
    # lexer had to: cling prints the type that way and so does this.
    return f"{name}<{inside}{' ' if inside.endswith('>') else ''}>"


def forget(names: Sequence[str]) -> None:
    """``.U file``: what an unloaded macro declared is no longer found by lines run later."""
    for name in names:
        DECLARED.pop(name, None)
