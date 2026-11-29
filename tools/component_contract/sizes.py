"""How large each component is: its files, its lines, and its share of the package.

The component map in ``pyproject.toml`` says what each component owns; this turns that into a
size, so the documentation's map can say how much code sits behind each box. Lines are counted
from the owned modules only: a component's declared test files are counted beside them, not
mixed in, because a test line is not a line a component ships.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .model import ContractError, Policy

#: What a line of Python is when it counts as code: not blank, and not a whole-line comment.
_CODE = "code"
_COMMENT = "#"


@dataclass(frozen=True)
class Size:
    """One component's footprint, and the share of the package it is."""

    component: str
    packages: int
    files: int
    lines: int
    code: int
    tests: int
    test_lines: int


def _inside(module: str, base: Path) -> Path:
    """``xrdroot.core.buffer`` as the file or package it is: ``core/buffer.py`` or ``core/``."""
    relative = module.split(".", 1)[1].replace(".", "/") if "." in module else module
    module_file = base / f"{relative}.py"
    if module_file.is_file():
        return module_file
    package = base / relative
    if package.is_dir():
        return package
    raise ContractError(f"the contract owns {module!r}, which is neither a module nor a package")


def python_files(where: Path) -> list[Path]:
    """Every ``.py`` file at ``where`` - all of them, if it is a package directory."""
    if where.is_file():
        return [where]
    if where.is_dir():
        return sorted(where.rglob("*.py"))
    return []


def counted(paths: list[Path]) -> tuple[int, int, int]:
    """``(files, lines, code lines)`` over a list of files and package directories."""
    files = [one for path in paths for one in python_files(path)]
    lines = code = 0
    for path in files:
        texts = path.read_text(errors="replace").splitlines()
        lines += len(texts)
        code += sum(1 for text in texts if text.strip() and not text.strip().startswith(_COMMENT))
    return len(files), lines, code


def measure(policy: Policy) -> list[Size]:
    """One :class:`Size` per component, in the contract's own order."""
    base = policy.root / policy.source
    sizes = []
    for name, component in policy.components.items():
        paths = [_inside(module, base) for module in component.modules]
        files, lines, code = counted(paths)
        scope = policy.test_scopes.get(name)
        test_paths = [policy.root / one for one in scope.paths] if scope else []
        tests, test_lines, _ = counted(test_paths)
        sizes.append(Size(name, len(component.modules), files, lines, code, tests, test_lines))
    return sizes


def markdown(sizes: list[Size]) -> str:
    """The sizes as a Markdown table, largest first, with a bar and a share per component."""
    shipped = sum(size.code for size in sizes)
    order = sorted(sizes, key=lambda one: -one.code)
    rows = [
        "| Component | Modules | Files | Lines | Code | Share | Tests | Test lines |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    rows.extend(_row(size, shipped) for size in order)
    rows.append(_totals(sizes, shipped))
    return "\n".join(rows)


def _row(size: Size, shipped: int) -> str:
    """One component's row: its counts, and a bar as long as its share of the code."""
    share = 100.0 * size.code / (shipped or 1)
    bar = "▉" * max(1, round(share / 2)) if shipped else ""
    return (
        f"| {size.component} | {size.packages} | {size.files} | {size.lines} "
        f"| {size.code} | {bar} {share:.1f}% | {size.tests} | {size.test_lines} |"
    )


def _totals(sizes: list[Size], shipped: int) -> str:
    """The table's last row: each column summed, and the whole as one hundred per cent."""
    modules = sum(size.packages for size in sizes)
    files = sum(size.files for size in sizes)
    lines = sum(size.lines for size in sizes)
    tests = sum(size.tests for size in sizes)
    test_lines = sum(size.test_lines for size in sizes)
    return (
        f"| **total** | {modules} | {files} | {lines} | {shipped} | 100% | {tests} | {test_lines} |"
    )


def plain(sizes: list[Size]) -> str:
    """The sizes as aligned text, for a terminal."""
    width = max((len(size.component) for size in sizes), default=9)
    rows = [f"{'component':{width}}  modules  files   lines    code   tests"]
    for size in sorted(sizes, key=lambda one: -one.code):
        rows.append(
            f"{size.component:{width}}  {size.packages:7d}  {size.files:5d}"
            f"  {size.lines:6d}  {size.code:6d}  {size.tests:5d}"
        )
    return "\n".join(rows)
