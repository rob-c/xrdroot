"""ROOT's own programs, for the shell commands a macro runs: ``hist2workspace``, ``hadd``...

A macro that writes ``.! hist2workspace config/example.xml``, or hands ``hadd``
to ``gSystem->Exec``, takes ROOT's ``bin`` to be on ``PATH``. Where it is not,
each of those names starts the subcommand of ``xrdroot`` that stands in for it:
a directory of launchers is put after everything on the ``PATH`` the command is
given - the command's alone, so ``gSystem->Getenv("PATH")`` is what it was - and
a program that is installed is always found before its stand-in.
"""

from __future__ import annotations

import atexit
import os
import shutil
import subprocess
import sys
import tempfile
from functools import cache
from pathlib import Path
from shlex import quote

__all__ = ["PROGRAMS", "captured", "execute"]

#: Each of ROOT's programs, and the ``xrdroot`` subcommand that stands in for it.
PROGRAMS = {
    "hadd": "hadd",
    "hist2workspace": "hist2workspace",
    "prepareHistFactory": "prepareHistFactory",
    "root": "root",
    "root.exe": "root",
    "rootcp": "cp",
    "rootls": "ls",
    "rootmkdir": "mkdir",
    "rootmv": "mv",
    "rootprint": "print",
    "rootrm": "rm",
}


@cache
def _launchers() -> Path:
    """The directory of launchers, made when the first command is run and gone at the end.

    Each starts this interpreter and this copy of xrdroot, whichever others are installed.
    """
    made = Path(tempfile.mkdtemp(prefix="xrdroot-programs-"))
    atexit.register(shutil.rmtree, made, ignore_errors=True)
    source = quote(str(Path(__file__).parents[3]))
    for name, subcommand in PROGRAMS.items():
        launcher = made / name
        launcher.write_text(
            f"#!/bin/sh\nPYTHONPATH={source}${{PYTHONPATH:+:$PYTHONPATH}}\nexport PYTHONPATH\n"
            f'exec {quote(sys.executable)} -m xrdroot {subcommand} "$@"\n',
            encoding="utf-8",
        )
        launcher.chmod(0o755)
    return made


def _environment() -> dict[str, str]:
    """This process's environment, the launchers last on its ``PATH``."""
    path = os.environ.get("PATH", os.defpath)
    return {**os.environ, "PATH": f"{path}{os.pathsep}{_launchers()}"}


def execute(command: str) -> int:
    """Run ``command`` in the shell, and hand back ``system()``'s status: the exit code
    shifted up by eight bits, or the number of the signal that ended it."""
    code = subprocess.run(command, shell=True, env=_environment(), check=False).returncode
    return code << 8 if code >= 0 else -code


def captured(command: str) -> subprocess.CompletedProcess[str]:
    """Run ``command`` in the shell, and hand back what it printed on either stream."""
    return subprocess.run(command, shell=True, env=_environment(), capture_output=True,
                          text=True, check=False)  # fmt: skip
