"""ROOT's command-line completer, ``TTabCom``.

ROOT's prompt completes its own class names through a live interpreter table,
rootmap entries and loaded dictionaries. xrdroot has one namespace of classes
and records which ROOT libraries were loaded, so completion reads those two
sources: every class in ``xrdroot.pyroot`` matching the prefix, with aliases
and xrdroot-only linking helpers left out, plus the class names that belong
to a ROOT library once that library is recorded as loaded.
"""

from __future__ import annotations

from typing import Any

__all__ = ["TTabCom", "gTabCom"]

#: The prompt's completer, null until ROOT's graphics session makes one. No
#: batch test creates one through this global, so it stays falsy as in batch ROOT.
gTabCom = None

#: Names that exist in xrdroot's namespace as implementation helpers only;
#: ROOT's completion does not list them as global class names.
_IMPLEMENTATION_NAMES = frozenset({"TObjLink", "TObjOptLink"})

#: Classes whose dictionaries a ROOT library registers when it is loaded.
#: xrdroot's GUI is Python and has no C++ dictionaries, but ``gSystem.Load``
#: records the ROOT library as loaded; the completer follows that record.
_LOADED_CLASSES = {"libGed": ("TH1Editor",)}


def _completion_names(prefix: str) -> list[str]:
    """The sorted class names the prompt completes for ``prefix``."""
    import xrdroot.pyroot as ROOT

    names: list[str] = []
    seen: set[int] = set()
    for name in sorted(dir(ROOT)):
        if not name.startswith(prefix) or name in _IMPLEMENTATION_NAMES:
            continue
        value = getattr(ROOT, name)
        if not isinstance(value, type) or id(value) in seen:
            continue
        seen.add(id(value))
        names.append(name)
    return sorted(set(names) | {name for name in _loaded_classes() if name.startswith(prefix)})


def _loaded_classes() -> tuple[str, ...]:
    """The class names registered by the ROOT libraries recorded as loaded."""
    from .system import gSystem

    loaded = set(str(gSystem.GetLibraries()).split())
    names: list[str] = []
    for library, classes in _LOADED_CLASSES.items():
        if library in loaded:
            names.extend(classes)
    return tuple(names)


def _prefix(line: Any, position: Any) -> str:
    """The part of ``line`` before the cursor at ``position``."""
    end = int(getattr(position, "value", position))
    return str(line)[:end]


class TTabCom:
    """ROOT's tab completer: ``Hook`` writes one class name per line."""

    def Hook(self, line: Any, position: Any, output: Any) -> int:
        """Write the completions of the word at ``position`` into ``output``."""
        prefix = _prefix(line, position)
        for name in _completion_names(prefix):
            output.write(name + "\n")
        return len(prefix)
