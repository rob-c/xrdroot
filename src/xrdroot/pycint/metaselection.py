"""Dictionary selection declarations describe templates without replacing their definitions."""

from __future__ import annotations

import re
from typing import Any

from ..pycxx.ctype import CType
from ..pycxx.nodes import ClassDecl, Namespace, Typedef
from ..pycxx.typeids import spelled


def _collect(decls: list[Any], scope: str, classes: dict[str, ClassDecl],
             rules: dict[str, int]) -> None:
    """Selection classes occupy a parallel namespace and must never shadow the real class."""
    for decl in decls[:]:
        if isinstance(decl, Namespace):
            prefix = scope + (decl.name + "::" if decl.name else "")
            _collect(decl.body, prefix, classes, rules)
        elif isinstance(decl, ClassDecl) and decl.template and decl.specialises is None:
            name = scope + decl.name
            if name.startswith("ROOT::Meta::Selection::"):
                _selection(decl, name.removeprefix("ROOT::Meta::Selection::"), rules)
                decls.remove(decl)
            else:
                classes[name] = decl


def _selection(decl: ClassDecl, name: str, rules: dict[str, int]) -> None:
    for base in decl.bases:
        match = re.search(r"\bKeepFirstTemplateArguments<(\d+)>", spelled(base.ctype, {}) or "")
        if match:
            rules[name] = int(match[1])


def _resolved(default: Any, classes: dict[str, ClassDecl]) -> Any:
    """Resolve a dependent default when the traits class supplies a fixed typedef."""
    if not isinstance(default, CType) or not default.scope_args:
        return default
    owner, _, name = default.name.rpartition("::")
    traits = classes.get(owner)
    if traits is not None:
        for item in traits.members:
            if isinstance(item, Typedef) and item.name == name and item.ctype.name not in (
                traits.template or ()
            ):
                return item.ctype
    return default


def selections(decls: list[Any]) -> list[dict[str, Any]]:
    classes: dict[str, ClassDecl] = {}
    rules: dict[str, int] = {}
    _collect(decls, "", classes, rules)
    notes = []
    for name, keep in rules.items():
        defaults = []
        if name in classes:
            decl = classes[name]
            decl.defaults = [_resolved(arg, classes) for arg in decl.defaults]
            defaults = [
                spelled(arg, {}) if isinstance(arg, CType) else None for arg in decl.defaults
            ]
        notes.append({"name": name, "keep": keep, "defaults": defaults})
    return notes
