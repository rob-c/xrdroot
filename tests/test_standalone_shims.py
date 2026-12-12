"""Every leaf compatibility alias under ``xrdroot`` resolves to its standalone engine module.

Extracting standalone packages leaves thin leaf-module aliases behind so callers importing
the historical ``xrdroot.*`` module paths keep receiving the exact same module object.
Checking every alias together keeps those entry points tested and stops a stale target
name from slipping in unnoticed.
"""

from __future__ import annotations

import importlib
import pathlib
import re

import xrdroot

#: Pattern matching leaf compatibility alias assignments in ``src/xrdroot``.
_ALIAS = re.compile(
    r'^_sys\.modules\[__name__\]\s*=\s*_importlib\.import_module\("([^"]+)"\)\s*$',
    re.MULTILINE,
)


def _alias_pairs() -> list[tuple[str, str]]:
    """Collect every ``(xrdroot_module, target_module)`` leaf alias under ``xrdroot``."""
    package_root = pathlib.Path(xrdroot.__file__).parent
    found: list[tuple[str, str]] = []
    for path in sorted(package_root.rglob("*.py")):
        if path.name == "__init__.py":
            continue
        match = _ALIAS.search(path.read_text(encoding="utf-8"))
        if match is None:
            continue
        relative = path.relative_to(package_root.parent).with_suffix("")
        found.append((".".join(relative.parts), match.group(1)))
    return found


def test_every_standalone_leaf_alias_resolves_to_its_target_module() -> None:
    pairs = _alias_pairs()
    assert pairs
    for alias, target in pairs:
        assert importlib.import_module(alias) is importlib.import_module(target), (
            f"{alias} did not resolve to {target}"
        )
