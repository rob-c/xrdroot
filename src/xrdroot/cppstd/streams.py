"""``std::cout << x`` in Python, printing what C++'s iostreams print.

The implementation is the pycppstd project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycppstd import streams as _engine
from pycppstd.streams import (
    FORMATTERS as FORMATTERS,
)
from pycppstd.streams import (
    IOS_MODES as IOS_MODES,
)
from pycppstd.streams import (
    TEXTLESS as TEXTLESS,
)
from pycppstd.streams import (
    Manipulator as Manipulator,
)
from pycppstd.streams import (
    _dereferenced as _dereferenced,
)
from pycppstd.streams import (
    _formatter as _formatter,
)
from pycppstd.streams import (
    _is_floating as _is_floating,
)
from pycppstd.streams import (
    _is_integer as _is_integer,
)
from pycppstd.streams import (
    _object_text as _object_text,
)
from pycppstd.streams import (
    _OpenMode as _OpenMode,
)
from pycppstd.streams import (
    _OpenMode2 as _OpenMode2,
)
from pycppstd.streams import (
    _StandardInput as _StandardInput,
)
from pycppstd.streams import (
    _stream_text as _stream_text,
)
from pycppstd.streams import (
    boolalpha as boolalpha,
)
from pycppstd.streams import (
    cerr as cerr,
)
from pycppstd.streams import (
    cin as cin,
)
from pycppstd.streams import (
    clog as clog,
)
from pycppstd.streams import (
    cout as cout,
)
from pycppstd.streams import (
    dec as dec,
)
from pycppstd.streams import (
    defaultfloat as defaultfloat,
)
from pycppstd.streams import (
    endl as endl,
)
from pycppstd.streams import (
    ends as ends,
)
from pycppstd.streams import (
    fixed as fixed,
)
from pycppstd.streams import (
    flush as flush,
)
from pycppstd.streams import (
    fstream as fstream,
)
from pycppstd.streams import (
    hex as hex,
)
from pycppstd.streams import (
    hexfloat as hexfloat,
)
from pycppstd.streams import (
    ios as ios,
)
from pycppstd.streams import (
    ios_base as ios_base,
)
from pycppstd.streams import (
    iostream as iostream,
)
from pycppstd.streams import (
    istreambuf_iterator as istreambuf_iterator,
)
from pycppstd.streams import (
    left as left,
)
from pycppstd.streams import (
    noboolalpha as noboolalpha,
)
from pycppstd.streams import (
    noshowpos as noshowpos,
)
from pycppstd.streams import (
    oct as oct,
)
from pycppstd.streams import (
    ofstream as ofstream,
)
from pycppstd.streams import (
    ostream as ostream,
)
from pycppstd.streams import (
    ostringstream as ostringstream,
)
from pycppstd.streams import (
    quoted as quoted,
)
from pycppstd.streams import (
    quoted_type as quoted_type,
)
from pycppstd.streams import (
    right as right,
)
from pycppstd.streams import (
    scientific as scientific,
)
from pycppstd.streams import (
    setfill as setfill,
)
from pycppstd.streams import (
    setprecision as setprecision,
)
from pycppstd.streams import (
    setw as setw,
)
from pycppstd.streams import (
    showpos as showpos,
)
from pycppstd.streams import (
    stream_formatter as stream_formatter,
)
from pycppstd.streams import (
    streambuf as streambuf,
)
from pycppstd.streams import (
    streampos as streampos,
)
from pycppstd.streams import (
    streamsize as streamsize,
)
from pycppstd.streams import (
    ws as ws,
)
from pycppstd.streams import (
    ws_type as ws_type,
)

__all__ = [
    "FORMATTERS",
    "IOS_MODES",
    "Manipulator",
    "boolalpha",
    "cerr",
    "cin",
    "clog",
    "cout",
    "dec",
    "defaultfloat",
    "endl",
    "ends",
    "fixed",
    "flush",
    "fstream",
    "hex",
    "hexfloat",
    "ios",
    "ios_base",
    "iostream",
    "istreambuf_iterator",
    "left",
    "noboolalpha",
    "noshowpos",
    "oct",
    "ofstream",
    "ostream",
    "ostringstream",
    "quoted",
    "quoted_type",
    "right",
    "scientific",
    "setfill",
    "setprecision",
    "setw",
    "showpos",
    "stream_formatter",
    "streambuf",
    "streampos",
    "streamsize",
    "ws",
    "ws_type",
    "TEXTLESS",
]


# This module *is* the engine's, from the first import onwards: the host's callers reach the
# same module object, so a table monkeypatched through either name is seen by both, and a
# function's ``__globals__`` are one dict. The names above are the surface a type checker
# reads; the alias is what a caller gets.
import sys as _sys

_sys.modules[__name__] = _engine
