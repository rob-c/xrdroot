"""The host: where a translation finds every name it did not declare, looked up late.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Each name is read off the engine's module and assigned here, so the re-export is exact
and a type checker sees a definition; the alias at the end is what a caller gets.
"""

from __future__ import annotations

from pycxx.runtime import namespace as _engine
from pycxx.runtime.namespace import (
    CXX as CXX,
)
from pycxx.runtime.namespace import (
    DECLARED as DECLARED,
)
from pycxx.runtime.namespace import (
    REFUSED as REFUSED,
)
from pycxx.runtime.namespace import (
    HostNamespace as HostNamespace,
)
from pycxx.runtime.namespace import (
    _empty as _empty,
)
from pycxx.runtime.namespace import (
    _member as _member,
)
from pycxx.runtime.namespace import (
    _standard as _standard,
)
from pycxx.runtime.namespace import (
    _testing as _testing,
)
from pycxx.runtime.namespace import (
    contextmanager as contextmanager,
)
from pycxx.runtime.namespace import (
    open_namespace as open_namespace,
)
from pycxx.runtime.namespace import (
    refused_by as refused_by,
)
from pycxx.runtime.namespace import (
    use_namespace as use_namespace,
)

__all__ = [
    "CXX",
    "DECLARED",
    "HostNamespace",
    "REFUSED",
    "contextmanager",
    "open_namespace",
    "refused_by",
    "use_namespace",
]

import sys as _sys

_sys.modules[__name__] = _engine
