"""``std::filesystem``: a path as the parts it is made of, and the few queries over one.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import filesystem as _engine
from pycppstd.filesystem import (
    create_directories as create_directories,
)
from pycppstd.filesystem import (
    current_path as current_path,
)
from pycppstd.filesystem import (
    exists as exists,
)
from pycppstd.filesystem import (
    file_size as file_size,
)
from pycppstd.filesystem import (
    is_directory as is_directory,
)
from pycppstd.filesystem import (
    is_regular_file as is_regular_file,
)
from pycppstd.filesystem import (
    path as path,
)
from pycppstd.filesystem import (
    remove as remove,
)
from pycppstd.filesystem import (
    temp_directory_path as temp_directory_path,
)

__all__ = [
    "create_directories",
    "current_path",
    "exists",
    "file_size",
    "is_directory",
    "is_regular_file",
    "path",
    "remove",
    "temp_directory_path",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
