"""What a translated program runs on: ``from xrdroot.pycxx.runtime import *``.

The implementation is the pycxx project, which knows nothing of ROOT; this module re-exports it
and aliases itself to it, so a caller here and a caller there share one module object and one set
of globals.

Every module of this package is imported here first, so each wrapper registers its
alias before anything can ask for a submodule by name.
"""

from __future__ import annotations

from importlib import import_module as _import_module

from pycxx.std.chrono import chrono as _chrono_value
from pycxx.std.printf import printf as _printf_value

from pycxx import runtime as _engine

from . import (
    arith,
    callrefs,
    cells,
    chrono,
    cmath,
    contraction,
    cstdio,
    gtest,
    istreams,
    linkage,
    namespace,
    objects,
    overloads,
    references,
    streams,
    strings,
    threads,
    typeinfo,
    unistd,
    units,
)
from . import printf as _printf_module  # noqa: F401 - registers the leaf's alias
from . import sincos as _sincos_module  # noqa: F401 - the same
from .cstdio import (  # the star the runtime gathers, made visible to a type checker
    EOF as EOF,
)
from .cstdio import (
    FILE as FILE,
)
from .cstdio import (
    SEEK_CUR as SEEK_CUR,
)
from .cstdio import (
    SEEK_END as SEEK_END,
)
from .cstdio import (
    SEEK_SET as SEEK_SET,
)
from .cstdio import (
    fclose as fclose,
)
from .cstdio import (
    feof as feof,
)
from .cstdio import (
    fflush as fflush,
)
from .cstdio import (
    fgetc as fgetc,
)
from .cstdio import (
    fgets as fgets,
)
from .cstdio import (
    fopen as fopen,
)
from .cstdio import (
    fputs as fputs,
)
from .cstdio import (
    fread as fread,
)
from .cstdio import (
    fseek as fseek,
)
from .cstdio import (
    ftell as ftell,
)
from .cstdio import (
    fwrite as fwrite,
)
from .cstdio import (
    rewind as rewind,
)
from .cstdio import (
    sscanf as sscanf,
)
from .cstdio import (
    standard as standard,
)
from .cstdio import (
    written_after as written_after,
)
from .printf import printf as printf

# Importing the `chrono` and `printf` leaves claims their names on the engine
# package; the clock and the call that the stars put there are what translated
# code reaches for, so they keep the names.
_engine.chrono = _chrono_value
_engine.printf = _printf_value

AN_OBJECT = _engine.AN_OBJECT
AttrRef = _engine.AttrRef
CXX = _engine.CXX
CallRef = _engine.CallRef
Cell = _engine.Cell
CppException = _engine.CppException
DURATIONS = _engine.DURATIONS
Dangling = _engine.Dangling
Duration = _engine.Duration
HeldRef = _engine.HeldRef
IGNORE = _engine.IGNORE
INTEGRAL = _engine.INTEGRAL
ItemRef = _engine.ItemRef
LIBRARY = _engine.LIBRARY
M_1_PI = _engine.M_1_PI
M_2_PI = _engine.M_2_PI
M_2_SQRTPI = _engine.M_2_SQRTPI
M_E = _engine.M_E
M_LN10 = _engine.M_LN10
M_LN2 = _engine.M_LN2
M_LOG10E = _engine.M_LOG10E
HUGE_VAL = _engine.HUGE_VAL
INFINITY = _engine.INFINITY
NAN = _engine.NAN
M_LOG2E = _engine.M_LOG2E
M_PI = _engine.M_PI
M_PI_2 = _engine.M_PI_2
M_PI_4 = _engine.M_PI_4
M_SQRT1_2 = _engine.M_SQRT1_2
M_SQRT2 = _engine.M_SQRT2
Manipulator = _engine.Manipulator
ObjectAddress = _engine.ObjectAddress
Overloaded = _engine.Overloaded
Pair = _engine.Pair
RAND_MAX = _engine.RAND_MAX
REAL = _engine.REAL
Static = _engine.Static
Tie = _engine.Tie
TimePoint = _engine.TimePoint
UNGIVEN = _engine.UNGIVEN
accumulate_op = _engine.accumulate_op
acos = _engine.acos
acosh = _engine.acosh
address_of = _engine.address_of
address_order = _engine.address_order
advance = _engine.advance
array = _engine.array
asin = _engine.asin
asinh = _engine.asinh
assign_call = _engine.assign_call
assign_into = _engine.assign_into
assign_method = _engine.assign_method
assign_vector = _engine.assign_vector
atan = _engine.atan
atan2 = _engine.atan2
atanh = _engine.atanh
atof = _engine.atof
atoi = _engine.atoi
atol = _engine.atol
atomic = _engine.atomic
bad_typeid = _engine.bad_typeid
base_member = _engine.base_member
boolalpha = _engine.boolalpha
byte_offset = _engine.byte_offset
c_exit = _engine.c_exit
c_time = _engine.c_time
cabs = _engine.cabs
cassert = _engine.cassert
cbrt = _engine.cbrt
ceil = _engine.ceil
cerr = _engine.cerr
cformat = _engine.cformat
char_array = _engine.char_array
char_at = _engine.char_at
char_joined = _engine.char_joined
char_pointer = _engine.char_pointer

clog = _engine.clog
comma = _engine.comma
condition_variable = _engine.condition_variable
construct_at = _engine.construct_at
convertible = _engine.convertible
copysign = _engine.copysign
cos = _engine.cos
cosh = _engine.cosh
count_if_range = _engine.count_if_range
cout = _engine.cout
cref = _engine.cref
cround = _engine.cround
cstr = _engine.cstr
dec = _engine.dec
default_filled = _engine.default_filled
moved_in = _engine.moved_in
defaultfloat = _engine.defaultfloat
delete = _engine.delete
deref = _engine.deref
div = _engine.div
dynamic_cast = _engine.dynamic_cast
endl = _engine.endl
equal_ranges = _engine.equal_ranges
erf = _engine.erf
erfc = _engine.erfc
exit_process = _engine.exit_process
exp = _engine.exp
exp2 = _engine.exp2
expm1 = _engine.expm1
extracted = _engine.extracted
f32 = _engine.f32
fabs = _engine.fabs
fast_acos = _engine.fast_acos
fast_asin = _engine.fast_asin
fast_atan = _engine.fast_atan
fast_cos = _engine.fast_cos
fast_exp = _engine.fast_exp
fast_log = _engine.fast_log
fast_sin = _engine.fast_sin
fast_tan = _engine.fast_tan
fdiv = _engine.fdiv
fill_n_at = _engine.fill_n_at
fill_range = _engine.fill_range
moved_at_once = _engine.moved_at_once
find = _engine.find
find_first_not_of = _engine.find_first_not_of
find_first_of = _engine.find_first_of
find_if = _engine.find_if
find_last_not_of = _engine.find_last_not_of
find_last_of = _engine.find_last_of
find_range = _engine.find_range
fixed = _engine.fixed
floor = _engine.floor
flush = _engine.flush
fmax = _engine.fmax
fmin = _engine.fmin
fmod = _engine.fmod
for_each_range = _engine.for_each_range
fork = _engine.fork
formatted_time = _engine.formatted_time
fprintf = _engine.fprintf
function_template = _engine.function_template
generate_range = _engine.generate_range
getpid = _engine.getpid
gmtime = _engine.gmtime
hex = _engine.hex
hypot = _engine.hypot
i16 = _engine.i16
i32 = _engine.i32
i64 = _engine.i64
i8 = _engine.i8
idiv = _engine.idiv
ifstream = _engine.ifstream
imod = _engine.imod
increment_reference = _engine.increment_reference
inherited = _engine.inherited
integer_cast = _engine.integer_cast
ios = _engine.ios
iota_range = _engine.iota_range
isalnum = _engine.isalnum
isalpha = _engine.isalpha
isblank = _engine.isblank
iscntrl = _engine.iscntrl
isdigit = _engine.isdigit
isfinite = _engine.isfinite
isgraph = _engine.isgraph
isinf = _engine.isinf
islower = _engine.islower
isnan = _engine.isnan
isprint = _engine.isprint
ispunct = _engine.ispunct
isspace = _engine.isspace
istream = _engine.istream
istringstream = _engine.istringstream
isupper = _engine.isupper
isxdigit = _engine.isxdigit
iterate = _engine.iterate
left = _engine.left
lgamma = _engine.lgamma
load = _engine.load
localtime = _engine.localtime
lock_guard = _engine.lock_guard
log = _engine.log
log10 = _engine.log10
log1p = _engine.log1p
log2 = _engine.log2
mark_child = _engine.mark_child
mkstemp = _engine.mkstemp
mkstemp_name = _engine.mkstemp_name
mod = _engine.mod
mutex = _engine.mutex
noboolalpha = _engine.noboolalpha
noshowpos = _engine.noshowpos
npos = _engine.npos
oct = _engine.oct
ofstream = _engine.ofstream
ostream = _engine.ostream
ostringstream = _engine.ostringstream
pointee = _engine.pointee
pointer_at = _engine.pointer_at
pointer_diff = _engine.pointer_diff
pointer_moved = _engine.pointer_moved
pointer_order = _engine.pointer_order
same_pointer = _engine.same_pointer
pointer_now = _engine.pointer_now
postinc = _engine.postinc
pow = _engine.pow
preinc = _engine.preinc

put_char = _engine.put_char
putchar = _engine.putchar
puts = _engine.puts
rand = _engine.rand
recursive_mutex = _engine.recursive_mutex
ref = _engine.ref
release = _engine.release
reinterpreted = _engine.reinterpreted
replace_range = _engine.replace_range
require_concrete = _engine.require_concrete
resize = _engine.resize
reverse_range = _engine.reverse_range
rfind = _engine.rfind
right = _engine.right
scientific = _engine.scientific
scoped_lock = _engine.scoped_lock
set_attr = _engine.set_attr
set_heuristic = _engine.set_heuristic
set_item = _engine.set_item
setfill = _engine.setfill
setprecision = _engine.setprecision
setw = _engine.setw
showpos = _engine.showpos
sin = _engine.sin
sinh = _engine.sinh
size_of = _engine.size_of
sort_range = _engine.sort_range
sorted_range = _engine.sorted_range
sprintf = _engine.sprintf
sqrt = _engine.sqrt
srand = _engine.srand
std_member = _engine.std_member
stod = _engine.stod
stoi = _engine.stoi
store = _engine.store
store_reference = _engine.store_reference
store_through = _engine.store_through
strcasecmp = _engine.strcasecmp
strchr = _engine.strchr
strcmp = _engine.strcmp
stream_after = _engine.stream_after
stream_formatter = _engine.stream_formatter
stream_rest = _engine.stream_rest
strftime = _engine.strftime
strlen = _engine.strlen
strncmp = _engine.strncmp
strrchr = _engine.strrchr
strstr = _engine.strstr
substr = _engine.substr
symlink = _engine.symlink
tan = _engine.tan
tanh = _engine.tanh
text_into = _engine.text_into
tgamma = _engine.tgamma
this_thread = _engine.this_thread
thread = _engine.thread
throw = _engine.throw
tie = _engine.tie
tm = _engine.tm
to_int = _engine.to_int
to_string = _engine.to_string
tolower = _engine.tolower
toupper = _engine.toupper
transformed = _engine.transformed
trunc = _engine.trunc
type_info = _engine.type_info
typeid_dynamic = _engine.typeid_dynamic
typeid_of = _engine.typeid_of
u16 = _engine.u16
u32 = _engine.u32
u64 = _engine.u64
u8 = _engine.u8
uninstantiated = _engine.uninstantiated
unique_lock = _engine.unique_lock
open_namespace = _engine.open_namespace
use_namespace = _engine.use_namespace
namespace_member = _engine.namespace_member
user_literal = _engine.user_literal
usleep = _engine.usleep
value_copy = _engine.value_copy
waitpid = _engine.waitpid
what_of = _engine.what_of
with_char = _engine.with_char
wrap = _engine.wrap
arith = _import_module("pycxx.runtime.arith")  # the engine's own object  # noqa: F811 - the engine's own binding
callrefs = _import_module("pycxx.runtime.callrefs")  # the engine's own object  # noqa: F811 - the engine's own binding
cells = _import_module("pycxx.runtime.cells")  # the engine's own object  # noqa: F811 - the engine's own binding
cmath = _import_module("pycxx.runtime.cmath")  # the engine's own object  # noqa: F811 - the engine's own binding
cstdio = _import_module("pycxx.runtime.cstdio")  # the engine's own object  # noqa: F811 - the engine's own binding
istreams = _import_module("pycxx.runtime.istreams")  # the engine's own object  # noqa: F811 - the engine's own binding
linkage = _import_module("pycxx.runtime.linkage")  # the engine's own object  # noqa: F811 - the engine's own binding
namespace = _import_module("pycxx.runtime.namespace")  # the engine's own object  # noqa: F811 - the engine's own binding
objects = _import_module("pycxx.runtime.objects")  # the engine's own object  # noqa: F811 - the engine's own binding
overloads = _import_module("pycxx.runtime.overloads")  # the engine's own object  # noqa: F811 - the engine's own binding
references = _import_module("pycxx.runtime.references")  # the engine's own object  # noqa: F811 - the engine's own binding
streams = _import_module("pycxx.runtime.streams")  # the engine's own object  # noqa: F811 - the engine's own binding
strings = _import_module("pycxx.runtime.strings")  # the engine's own object  # noqa: F811 - the engine's own binding
threads = _import_module("pycxx.runtime.threads")  # the engine's own object  # noqa: F811 - the engine's own binding
typeinfo = _import_module("pycxx.runtime.typeinfo")  # the engine's own object  # noqa: F811 - the engine's own binding
unistd = _import_module("pycxx.runtime.unistd")  # the engine's own object  # noqa: F811 - the engine's own binding
units = _import_module("pycxx.runtime.units")  # the engine's own object  # noqa: F811 - the engine's own binding
gtest = _import_module("pycxx.runtime.gtest")  # the engine's own object  # noqa: F811 - the engine's own binding

__all__ = [
    "AN_OBJECT",
    "AttrRef",
    "CXX",
    "CallRef",
    "Cell",
    "CppException",
    "DURATIONS",
    "Dangling",
    "Duration",
    "EOF",
    "FILE",
    "HeldRef",
    "IGNORE",
    "INTEGRAL",
    "ItemRef",
    "LIBRARY",
    "M_1_PI",
    "M_2_PI",
    "M_2_SQRTPI",
    "M_E",
    "M_LN10",
    "M_LN2",
    "M_LOG10E",
    "HUGE_VAL",
    "INFINITY",
    "NAN",
    "M_LOG2E",
    "M_PI",
    "M_PI_2",
    "M_PI_4",
    "M_SQRT1_2",
    "M_SQRT2",
    "Manipulator",
    "ObjectAddress",
    "Overloaded",
    "Pair",
    "RAND_MAX",
    "REAL",
    "SEEK_CUR",
    "SEEK_END",
    "SEEK_SET",
    "Static",
    "Tie",
    "TimePoint",
    "UNGIVEN",
    "Unconstructed",
    "accumulate_op",
    "acos",
    "acosh",
    "address_of",
    "address_order",
    "advance",
    "arith",
    "array",
    "asin",
    "asinh",
    "assign_call",
    "assign_into",
    "assign_method",
    "assign_vector",
    "atan",
    "atan2",
    "atanh",
    "atof",
    "atoi",
    "atol",
    "atomic",
    "bad_typeid",
    "base_member",
    "boolalpha",
    "byte_offset",
    "c_exit",
    "c_time",
    "cabs",
    "callrefs",
    "cassert",
    "cbrt",
    "ceil",
    "cells",
    "cerr",
    "cformat",
    "char_array",
    "char_at",
    "char_joined",
    "char_pointer",
    "chrono",
    "clog",
    "cmath",
    "comma",
    "condition_variable",
    "construct_at",
    "contraction",
    "convertible",
    "copysign",
    "cos",
    "cosh",
    "count_if_range",
    "cout",
    "cref",
    "cround",
    "cstdio",
    "cstr",
    "dec",
    "default_filled",
    "moved_in",
    "defaultfloat",
    "delete",
    "deref",
    "div",
    "dynamic_cast",
    "endl",
    "equal_ranges",
    "erf",
    "erfc",
    "exit_process",
    "exp",
    "exp2",
    "expm1",
    "extracted",
    "f32",
    "fabs",
    "fast_acos",
    "fast_asin",
    "fast_atan",
    "fast_cos",
    "fast_exp",
    "fast_log",
    "fast_sin",
    "fast_tan",
    "fclose",
    "fdiv",
    "feof",
    "fflush",
    "fgetc",
    "fgets",
    "fill_n_at",
    "fill_range",
    "moved_at_once",
    "find",
    "find_first_not_of",
    "find_first_of",
    "find_if",
    "find_last_not_of",
    "find_last_of",
    "find_range",
    "fixed",
    "floor",
    "flush",
    "fmuladd",
    "fmuladd_any",
    "fmuladdf",
    "fmax",
    "fmin",
    "fmod",
    "fopen",
    "for_each_range",
    "fork",
    "formatted_time",
    "fprintf",
    "fputs",
    "fread",
    "fseek",
    "ftell",
    "function_template",
    "fwrite",
    "generate_range",
    "getpid",
    "gmtime",
    "gtest",
    "hex",
    "hypot",
    "i16",
    "i32",
    "i64",
    "i8",
    "idiv",
    "ifstream",
    "imod",
    "increment_reference",
    "inherited",
    "integer_cast",
    "ios",
    "iota_range",
    "isalnum",
    "isalpha",
    "isblank",
    "iscntrl",
    "isdigit",
    "isfinite",
    "isgraph",
    "isinf",
    "islower",
    "isnan",
    "isprint",
    "ispunct",
    "isspace",
    "istream",
    "istreams",
    "linkage",
    "istringstream",
    "isupper",
    "isxdigit",
    "iterate",
    "left",
    "lgamma",
    "load",
    "localtime",
    "lock_guard",
    "log",
    "log10",
    "log1p",
    "log2",
    "mark_child",
    "mkstemp",
    "mkstemp_name",
    "mod",
    "mutex",
    "namespace",
    "noboolalpha",
    "noshowpos",
    "npos",
    "objects",
    "overloads",
    "oct",
    "ofstream",
    "ostream",
    "ostringstream",
    "paired_sin",
    "pointee",
    "pointer_at",
    "pointer_diff",
    "pointer_moved",
    "pointer_order",
    "same_pointer",
    "pointer_now",
    "postinc",
    "pow",
    "preinc",
    "printf",
    "put_char",
    "putchar",
    "puts",
    "rand",
    "recursive_mutex",
    "ref",
    "references",
    "release",
    "reinterpreted",
    "replace_range",
    "require_concrete",
    "resize",
    "reverse_range",
    "rewind",
    "rfind",
    "right",
    "scientific",
    "scoped_lock",
    "set_attr",
    "set_heuristic",
    "set_item",
    "setfill",
    "setprecision",
    "setw",
    "showpos",
    "sin",
    "sinh",
    "size_of",
    "sort_range",
    "sorted_range",
    "sprintf",
    "sqrt",
    "srand",
    "sscanf",
    "standard",
    "std_member",
    "stod",
    "stoi",
    "store",
    "store_reference",
    "store_through",
    "strcasecmp",
    "strchr",
    "strcmp",
    "stream_after",
    "stream_formatter",
    "stream_rest",
    "streams",
    "strftime",
    "strings",
    "strlen",
    "strncmp",
    "strrchr",
    "strstr",
    "substr",
    "symlink",
    "tan",
    "tanh",
    "text_into",
    "tgamma",
    "this_thread",
    "thread",
    "threads",
    "throw",
    "tie",
    "tm",
    "to_int",
    "to_string",
    "tolower",
    "toupper",
    "transformed",
    "trunc",
    "type_info",
    "typeid_dynamic",
    "typeid_of",
    "typeinfo",
    "u16",
    "u32",
    "u64",
    "u8",
    "uninstantiated",
    "unique_lock",
    "unistd",
    "units",
    "open_namespace",
    "use_namespace",
    "namespace_member",
    "user_literal",
    "usleep",
    "value_copy",
    "waitpid",
    "what_of",
    "with_char",
    "wrap",
    "written_after",
]

import sys as _sys  # noqa: E402 - the alias is last

# The runtime is one module object under both its names: translated code reaches for
# its values through a star import, which reads this entry, and the engine package
# is where the values live after its leaves' aliases register.
_sys.modules[__name__] = _engine
