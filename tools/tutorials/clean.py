"""Two clean copies of ROOT's tutorials for one run: one xrdroot runs in, one ROOT does.

A tutorial that walks its own tutorials - ``io/importCode.C`` imports every file under
``gROOT->GetTutorialDir()`` - prints what that directory holds, so both sides must be
given the same one. Neither the checkout the harness is pointed at nor ROOT's installed
``tutorials`` will do: the installation's has the ``__pycache__`` directories its Python
tutorials left behind and lacks what was not installed, and a checkout gathers whatever
an earlier run left in it. So each run makes two fresh copies of the checkout, leaving
out Python's caches, with the files ROOT builds into its own tutorials as it is installed
(``hsimple.root``) beside them: xrdroot is pointed at the first, and ROOT at the second.

ROOT cannot be told where its tutorials are: it answers ``GetTutorialDir`` with the
``tutorials`` beside the prefix it finds itself in, from where its own executables and
libraries are, through any link to them. So ROOT is installed again for the run, as a
prefix whose ``bin`` and ``lib`` are copies of the installation's - cloned where the disk
can share their blocks, which costs neither space nor much time - whose other parts are
links to the installation's, and whose ``tutorials`` is the second clean copy.
"""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

__all__ = ["LOCATED", "SKIPPED", "clean_copy", "oracle_prefix"]

#: What a copy of the tutorials leaves out: what Python's imports wrote beside them, and
#: what an earlier run's builds left there - xrdroot's ``.xrdlib`` and ACLiC's library,
#: dependency file and dictionary - which a run must make for itself, not find.
SKIPPED = (
    "__pycache__",
    "*.pyc",
    "*.xrdlib",
    "*_C.so",
    "*_cxx.so",
    "*_C.d",
    "*_cxx.d",
    "*_ACLiC_dict_rdict.pcm",
)
#: What ROOT's CMake copies in among its tutorials from elsewhere in its sources, by where it
#: goes: the ``Event`` class of ROOT's own tests, which ``tree108_tree.C`` compiles and fills.
BROUGHT = {
    "io/tree/Event.h": "test/Event.h",
    "io/tree/Event.cxx": "test/Event.cxx",
}
#: The parts of an installation ROOT finds its prefix from: these are copied, not linked.
LOCATED = ("bin", "lib")


def clean_copy(source: Path, destination: Path, built: Sequence[Path] = ()) -> Path:
    """A fresh copy of the tutorials at ``source``, as ``destination/tutorials``.

    Whatever an earlier run left there is removed first. The files in ``built`` - what ROOT
    makes as it installs its tutorials - are copied in beside them, and so is what its build
    brings in from the rest of its sources (:data:`BROUGHT`), if ``source`` is among them.
    """
    target = destination / "tutorials"
    if target.exists():
        shutil.rmtree(target)
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, target, symlinks=True, ignore=_skipping(destination))
    for path in built:
        if path.is_file():
            shutil.copy2(path, target / path.name)
    for name, origin in BROUGHT.items():
        path, place = source.parent / origin, target / name
        if path.is_file() and place.parent.is_dir():
            shutil.copy2(path, place)
    return target


def _skipping(destination: Path) -> Callable[[str, list[str]], set[str]]:
    """What a copy leaves out: Python's caches, and the copy itself when it is made inside
    what it copies - a run whose results go under the tutorials it is given."""
    caches = shutil.ignore_patterns(*SKIPPED)
    inside = destination.resolve()

    def skipped(directory: str, names: list[str]) -> set[str]:
        own = {name for name in names if inside.is_relative_to(Path(directory, name).resolve())}
        return set(caches(directory, names)) | own

    return skipped


def oracle_prefix(rootsys: Path, destination: Path, tutorials: Path, built: Sequence[str]) -> Path:
    """ROOT at ``rootsys`` installed again at ``destination``, its tutorials a clean copy.

    ``built`` names the files ROOT's own ``tutorials`` has that the checkout does not,
    which are copied in from the installation.
    """
    destination.mkdir(parents=True, exist_ok=True)
    for entry in sorted(rootsys.iterdir()):
        target = destination / entry.name
        if entry.name == "tutorials" or target.exists() or target.is_symlink():
            continue
        if entry.name in LOCATED:
            _clone(entry, target)
        else:
            target.symlink_to(entry)
    found = [rootsys / "tutorials" / name for name in built]
    clean_copy(tutorials, destination, found)
    return destination


def _clone(source: Path, target: Path) -> None:
    """Copy a directory, sharing its blocks where the disk can (``cp -c`` on APFS).

    The copy is made beside the target and moved into place, so a copy stopped part-way
    never stands where a whole one is looked for.
    """
    partial = target.with_name(target.name + ".partial")
    if partial.exists():
        shutil.rmtree(partial)
    cloned = subprocess.run(
        ["cp", "-c", "-R", str(source), str(partial)], capture_output=True, check=False
    )
    if cloned.returncode != 0:
        if partial.exists():
            shutil.rmtree(partial)
        shutil.copytree(source, partial, symlinks=True)
    partial.rename(target)
