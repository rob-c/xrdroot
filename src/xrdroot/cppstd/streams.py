"""``std::cout << x`` in Python, printing what C++'s iostreams print.

The implementation is the pycxx.std project, which knows nothing of ROOT.

Each name is read off the engine's module of the same name and assigned here, so a
re-export is exact - the object a caller here had is the object the engine has, private
helpers included - and a type checker sees a definition rather than an unchecked import.
"""

from __future__ import annotations

from pycxx.std import streams as _engine
from pycxx.std.streams import (
    FORMATTERS as FORMATTERS,
)
from pycxx.std.streams import (
    IOS_MODES as IOS_MODES,
)
from pycxx.std.streams import (
    TEXTLESS as TEXTLESS,
)
from pycxx.std.streams import (
    Manipulator as Manipulator,
)
from pycxx.std.streams import (
    _dereferenced as _dereferenced,
)
from pycxx.std.streams import (
    _formatter as _formatter,
)
from pycxx.std.streams import (
    _is_floating as _is_floating,
)
from pycxx.std.streams import (
    _is_integer as _is_integer,
)
from pycxx.std.streams import (
    _object_text as _object_text,
)
from pycxx.std.streams import (
    _OpenMode as _OpenMode,
)
from pycxx.std.streams import (
    _OpenMode2 as _OpenMode2,
)
from pycxx.std.streams import (
    _StandardInput as _StandardInput,
)
from pycxx.std.streams import (
    _stream_text as _stream_text,
)
from pycxx.std.streams import (
    boolalpha as boolalpha,
)
from pycxx.std.streams import (
    cerr as cerr,
)
from pycxx.std.streams import (
    cin as cin,
)
from pycxx.std.streams import (
    clog as clog,
)
from pycxx.std.streams import (
    cout as cout,
)
from pycxx.std.streams import (
    dec as dec,
)
from pycxx.std.streams import (
    defaultfloat as defaultfloat,
)
from pycxx.std.streams import (
    endl as endl,
)
from pycxx.std.streams import (
    ends as ends,
)
from pycxx.std.streams import (
    fixed as fixed,
)
from pycxx.std.streams import (
    flush as flush,
)
from pycxx.std.streams import (
    fstream as fstream,
)
from pycxx.std.streams import (
    hex as hex,
)
from pycxx.std.streams import (
    hexfloat as hexfloat,
)
from pycxx.std.streams import (
    ios as ios,
)
from pycxx.std.streams import (
    ios_base as ios_base,
)
from pycxx.std.streams import (
    iostream as iostream,
)
from pycxx.std.streams import (
    istreambuf_iterator as istreambuf_iterator,
)
from pycxx.std.streams import (
    left as left,
)
from pycxx.std.streams import (
    noboolalpha as noboolalpha,
)
from pycxx.std.streams import (
    noshowpos as noshowpos,
)
from pycxx.std.streams import (
    oct as oct,
)
from pycxx.std.streams import (
    ofstream as ofstream,
)
from pycxx.std.streams import (
    ostream as ostream,
)
from pycxx.std.streams import (
    ostringstream as ostringstream,
)
from pycxx.std.streams import (
    quoted as quoted,
)
from pycxx.std.streams import (
    quoted_type as quoted_type,
)
from pycxx.std.streams import (
    right as right,
)
from pycxx.std.streams import (
    scientific as scientific,
)
from pycxx.std.streams import (
    setfill as setfill,
)
from pycxx.std.streams import (
    setprecision as setprecision,
)
from pycxx.std.streams import (
    setw as setw,
)
from pycxx.std.streams import (
    showpos as showpos,
)
from pycxx.std.streams import (
    stream_formatter as stream_formatter,
)
from pycxx.std.streams import (
    streambuf as streambuf,
)
from pycxx.std.streams import (
    streampos as streampos,
)
from pycxx.std.streams import (
    streamsize as streamsize,
)
from pycxx.std.streams import (
    ws as ws,
)
from pycxx.std.streams import (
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
