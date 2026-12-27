"""C++ interpreter reflection handles: ``TInterpreterValue``, ``CallFunc_t``, ``TDictAttributeMap``,
and ``TMethodCall``.

ROOT exposes Cling's runtime reflection through ``gInterpreter``'s factory functions
(``ClassInfo_Factory``, ``CallFunc_Factory``, ``CreateTemporary``, ``Evaluate``),
class dictionary properties (``TDictAttributeMap``), and bound method invokers
(``TMethodCall``). Keeping these cohesive types and registries in one module keeps
:mod:`.troot` and :mod:`.reflection` small and avoids circular imports.
"""

from __future__ import annotations

import ast
import re
import sys
from types import FrameType, SimpleNamespace
from typing import Any

from ...cppstd.cells import Cell
from .objects import TNamed, TObject

__all__ = [
    "TInterpreterValue",
    "TDictAttributeMap",
    "TMethodCall",
    "CallFunc",
]

#: Raw C++ source recorded from ``gInterpreter->Declare`` keyed by function name, so
#: ``gInterpreter->Evaluate(fname, val)`` and ``val.ToString()`` can hand the body back.
DECLARED_SOURCES: dict[str, str] = {}

#: Manual ``classname -> shared-library`` entries installed by ``SetClassSharedLibs``.
CLASS_SHARED_LIBS: dict[str, str] = {}

#: The libraries ROOT's own class autoloading knows for library classes no dictionary in this
#: session has described, keyed by the exact spelling ROOT's autoloader matches. The trailing
#: space on a template spelling is significant, as it is in ROOT's non-modules lookup.
ROOT_CLASS_LIBS: dict[str, str] = {
    "TLorentzVector": "libPhysics.so",
    "ROOT::Math::PxPyPzE4D<float>": "libGenVector.so",
    "ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<float> >": "libGenVector.so",
    "vector<ROOT::Math::LorentzVector<ROOT::Math::PxPyPzE4D<double> > >": "libGenVector.so",
}

#: The dependencies ROOT reports for the libraries its own dictionaries name, as the
#: space-separated names ``GetSharedLibDeps`` gives them. A library's answer starts with
#: itself, as ROOT's own list does.
SHARED_LIB_DEPS: dict[str, str] = {
    "libGenVector.so": "libGenVector.so",
    "libTreePlayer.so": (
        "libTreePlayer.so libGpad.so libGraf.so libGraf3d.so libHist.so libImt.so "
        "libMathCore.so libMultiProc.so libNet.so libTree.so libtbb.so"
    ),
}

#: Dictionary attribute maps attached to classes (from genreflex XML or ``CreateAttributeMap``).
CLASS_ATTRIBUTES: dict[str, TDictAttributeMap] = {}
#: Dictionary attribute maps attached to class data members (from genreflex ``<field>`` XML).
MEMBER_ATTRIBUTES: dict[tuple[str, str], TDictAttributeMap] = {}

#: Matches a top-level C++ function definition head: ``ret name(params) { ...``.
_FUNC_DEF = re.compile(
    r"^\s*(?:[\w:*&<>]+\s+)+(?P<name>[A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?:const\s*)?\{",
    re.M,
)


def _namespace() -> dict[str, Any]:
    """The active ``xrdroot.pyroot`` namespace dictionary."""
    return sys.modules["xrdroot.pyroot"].__dict__


def record_declared_sources(code: str) -> None:
    """Remember C++ function source strings declared via ``gInterpreter->Declare``."""
    stripped = code.strip()
    for match in _FUNC_DEF.finditer(stripped):
        DECLARED_SOURCES[match.group("name")] = stripped


def set_class_shared_libs(classname: Any, libs: Any) -> None:
    """``gInterpreter->SetClassSharedLibs``: record the library providing ``classname``."""
    CLASS_SHARED_LIBS[str(classname).strip()] = str(libs).strip()


def get_class_shared_libs(classname: Any, *, skip_core: bool = True) -> str | None:
    """``gInterpreter->GetClassSharedLibs``: the recorded or built-in library name, or ``None``.

    ``skip_core`` is ROOT's second argument, which drops ``libCore.so`` from the libraries
    a class needs; a class registered by hand with no core dependency answers the same
    either way."""
    text = str(classname)
    libs = CLASS_SHARED_LIBS.get(text.strip())
    if libs is None:
        libs = ROOT_CLASS_LIBS.get(text)
    if libs is None or not skip_core:
        return libs
    return " ".join(part for part in libs.split() if part != "libCore.so")


def get_shared_lib_deps(libname: Any) -> str | None:
    """``gInterpreter->GetSharedLibDeps``: the library's dependencies, or ``None`` when ROOT
    does not know the library - reporting the same error ROOT's dependency lookup does."""
    text = str(libname)
    deps = SHARED_LIB_DEPS.get(text)
    if deps is not None:
        return deps
    from .messages import message

    message("Error", "TCling__GetSharedLibImmediateDepsSlow", "Cannot find library '%s'", text)
    return None


def _store_attributes(target: TDictAttributeMap, mapping: dict[str, str]) -> None:
    for key, value in mapping.items():
        target.AddProperty(key, value)


def note_class_attributes(attributes: dict[str, dict[str, str]]) -> None:
    """Install genreflex XML class and field attributes onto their :class:`TDictAttributeMap`."""
    for classname, mapping in attributes.items():
        if not mapping:
            continue
        if classname.startswith("__member__:"):
            cls_name, field_name = classname.removeprefix("__member__:").rsplit(":", 1)
            target = MEMBER_ATTRIBUTES.setdefault((cls_name, field_name), TDictAttributeMap())
        elif classname.startswith("__"):
            continue
        else:
            target = CLASS_ATTRIBUTES.setdefault(classname, TDictAttributeMap())
        _store_attributes(target, mapping)


def class_attributes(classname: str, *, create: bool = False) -> TDictAttributeMap | None:
    """Return a class's :class:`TDictAttributeMap`, creating one if ``create`` is set."""
    found = CLASS_ATTRIBUTES.get(classname)
    if found is None and create:
        found = CLASS_ATTRIBUTES[classname] = TDictAttributeMap()
    return found


def member_attributes(
    classname: str, membername: str, *, create: bool = False
) -> TDictAttributeMap | None:
    """Return a data member's :class:`TDictAttributeMap`, creating one if ``create`` is set."""
    key = (classname, membername)
    found = MEMBER_ATTRIBUTES.get(key)
    if found is None and create:
        found = MEMBER_ATTRIBUTES[key] = TDictAttributeMap()
    return found


class TDictAttributeMap(TObject):
    """``TDictAttributeMap``: key-value metadata attached to a class or member dictionary."""

    def __init__(self) -> None:
        super().__init__()
        self._properties: dict[str, str] = {}

    def AddProperty(self, key: Any, value: Any) -> None:
        self._properties[str(key)] = str(value)

    def HasKey(self, key: Any) -> bool:
        return str(key) in self._properties

    def GetPropertyAsString(self, key: Any) -> str:
        return self._properties.get(str(key), "")

    def RemovePropertyString(self, key: Any) -> str:
        return self._properties.pop(str(key), "")

    def GetPropertySize(self) -> int:
        return len(self._properties)

    def Clear(self, option: Any = "") -> None:
        self._properties.clear()


class TInterpreterValue:
    """``TInterpreterValue``: a value held by the interpreter from ``Evaluate`` or ``CallFunc``."""

    def __init__(self) -> None:
        self._valid = False
        self._value: Any = None
        self._text = ""
        self._type_name = ""

    def set_value(self, value: Any, *, text: str = "", type_name: str = "") -> None:
        self._valid = True
        self._value = value
        self._text = text or str(value)
        self._type_name = type_name or type(value).__name__

    def IsValid(self) -> bool:
        return self._valid

    def GetAsPointer(self) -> Any:
        return self._value

    def GetAsLong(self) -> int:
        return int(self._value)

    def GetAsDouble(self) -> float:
        return float(self._value)

    def ToString(self) -> str:
        return self._text

    def ToTypeAndValueString(self) -> str:
        return f"({self._type_name}) {self._text}"

    def GetTypeName(self) -> str:
        return self._type_name

    def _destruct(self) -> None:
        """Destroy an owned C++ value when ``delete val`` runs in translated C++."""
        held = self._value
        self._value = None
        self._valid = False
        destruct = getattr(held, "_destruct", None)
        if callable(destruct):
            destruct()

    def __del__(self) -> None:
        self._destruct()


#: Tokenises a C++ argument list preserving quoted strings and nested brackets.
_ARG_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|[()\[\]{},]|[^"\'()\[\]{},]+')


def _parse_arg_string(text: str) -> tuple[Any, ...]:
    """Parse a C++ call argument string such as ``'"hello", 42'`` into Python values."""
    stripped = text.strip()
    if not stripped:
        return ()
    parts: list[str] = []
    current: list[str] = []
    depth = 0
    for token in _ARG_TOKEN.findall(stripped):
        if token == "," and depth == 0:
            parts.append("".join(current).strip())
            current = []
        else:
            depth += (token in "([{") - (token in ")]}")
            current.append(token)
    parts.append("".join(current).strip())
    return tuple(_eval_arg(part) for part in parts if part)


def _eval_arg(token: str) -> Any:
    """Convert one C++ argument token into a Python literal or looked-up symbol."""
    if token == "true":
        return True
    if token == "false":
        return False
    if token in ("nullptr", "NULL"):
        return None
    try:
        return ast.literal_eval(token)
    except (SyntaxError, ValueError):
        return _namespace().get(token, token)


def _write_out(target: Any, value: Any) -> None:
    """Store a call result into a translated C++ ``Cell`` or reference box."""
    if hasattr(target, "value"):
        target.value = value


def _find_global(name: str) -> Any:
    """Locate a C++ function or variable in ``pyroot``, ``DECLARED``, or a caller frame."""
    found = _namespace().get(name)
    if found is not None:
        return found
    from ...pycxx.runtime.namespace import DECLARED

    found = DECLARED.get(name)
    if found is not None:
        return found
    if "<" in name:
        base = name.split("<", 1)[0].strip()
        found = _namespace().get(base) or DECLARED.get(base)
        if found is not None:
            return found
    frame: FrameType | None = sys._getframe(1)
    while frame is not None:
        found = frame.f_globals.get(name)
        if found is not None:
            return found
        frame = frame.f_back
    return None


def _resolve_callable(klass: Any, method_name: str) -> Any:
    """Locate ``method_name`` on ``klass`` (a ``TClass`` or Python class) or the global scope."""
    if klass is None:
        return _find_global(method_name)
    described = hasattr(klass, "_class")
    py_cls = klass._class() if described else klass
    if py_cls is None:
        return None
    short = klass.GetName().rsplit("::", 1)[-1] if described else py_cls.__name__
    if method_name in (py_cls.__name__, short):
        return py_cls
    return getattr(py_cls, method_name, None)


def _match_string_ctor(method_name: str, proto: str) -> bool:
    """Match ``std::string`` / ``basic_string<...>`` constructors per ROOT's ``CallFunc`` rules."""
    if method_name.startswith("std::"):
        return False
    compact = method_name.replace(" ", "")
    valid_names = ("string", "basic_string<char,char_traits<char>,allocator<char>>")
    if compact not in valid_names:
        return False
    p = proto.replace(" ", "")
    return p in (
        "",
        "conststring&",
        "conststd::string&",
        "constbasic_string<char,char_traits<char>,allocator<char>>&",
        "conststd::basic_string<char,char_traits<char>,allocator<char>>&",
    )


def _match_vector_at(proto: str) -> bool:
    """Match ``std::vector<T>::at`` prototypes, rejecting uninstantiated template parameters."""
    p = proto.strip()
    if not p or "_Tp" in p or "_Alloc" in p:
        return False
    return p.endswith("::size_type") or p in ("unsigned int", "unsigned long", "size_t")


def _match_stl_proto(cname: str, method_name: str, proto: str) -> bool | None:
    """Resolve STL ``std::string`` ctors and ``std::vector::at``, else return ``None``."""
    compact = cname.replace(" ", "")
    if compact in ("string", "std::string") or compact.startswith(
        ("basic_string<", "std::basic_string<")
    ):
        return _match_string_ctor(method_name, proto)
    if cname.startswith(("vector<", "std::vector<")) and method_name == "at":
        return _match_vector_at(proto)
    return None


#: Counter for the names of generated ``__cf_N`` call wrappers, as ROOT's own counter is.
_WRAPPER_COUNT = 0


def _next_wrapper_name() -> str:
    """The next unique C-linkage wrapper name."""
    global _WRAPPER_COUNT
    _WRAPPER_COUNT += 1
    return f"__cf_{_WRAPPER_COUNT - 1}"


def _format_parameter(part: str) -> str:
    """A C++ parameter type as ROOT prints it in a wrapper's function-pointer cast."""
    text = re.sub(r"\s*\*", " *", part.strip())
    text = re.sub(r"\s*&&", " &&", text)
    return " ".join(text.split())


def _format_parameters(proto: str) -> list[str]:
    """Split and spell a comma-separated prototype's parameter types."""
    return [_format_parameter(part) for part in proto.split(",") if part.strip()]


def _argument_expression(ctype: str, index: int) -> str:
    """The dereferenced ``args[index]`` expression for a wrapper call argument."""
    if ctype.endswith("&&"):
        base = ctype[:-2].strip()
        return f"({ctype.replace(' ', '')})*({base}*)args[{index}]"
    if ctype.endswith("*"):
        base = ctype.rstrip("*").strip()
        return f"*({base}**)args[{index}]"
    return f"*({ctype}*)args[{index}]"


def _arguments(params: list[str]) -> str:
    """The comma-separated argument expressions for a wrapper's parameter list."""
    return ", ".join(
        _argument_expression(param, index)
        for index, param in enumerate(params)
        if param != "..."
    )


def _cast(returns: str, params: list[str], name: str) -> str:
    """A function-pointer cast with ROOT's spelling of a function's signature."""
    return f"({returns} (&)({', '.join(params)})){name}"


def _member_wrapper_shape(cf: CallFunc) -> tuple[str, str] | None:
    """The return type and call expression for a member method's wrapper."""
    method = cf.klass.GetMethodWithPrototype(cf.method_name, cf.proto, False, 1)
    if method is None:
        return None
    params = _format_parameters(cf.proto)
    call = f"((({cf.klass.GetName()}*)obj)->{cf.method_name}({_arguments(params)}))"
    return str(method.GetReturnTypeName() or "void"), call


def _template_wrapper_shape(cf: CallFunc, target: Any) -> tuple[str, str]:
    """The return type and call expression for a function template instantiation."""
    returns = str(getattr(target, "__cxx_returns__", "void"))
    params = _format_parameters(cf.proto)
    name = f"{cf.method_name}<{', '.join(params)}>"
    return returns, f"({_cast(returns, params, name)})({_arguments(params)})"


def _function_wrapper_shape(cf: CallFunc, target: Any) -> tuple[str, str] | None:
    """The return type and call expression for a free function's wrapper."""
    sig = getattr(target, "__cpp_signature__", None)
    if sig is None:
        return None
    returns = str(sig.returns)
    params = _format_parameters(cf.proto or sig.prototype)
    if sig.most == 255:
        params.append("...")
    if sig.fewest == 0 and not cf.proto and sig.most > 0:
        return returns, f"{cf.method_name}()"
    return returns, f"({_cast(returns, params, cf.method_name)})({_arguments(params)})"


def _wrapper_shape(cf: CallFunc) -> tuple[str, str] | None:
    """The return type and a call expression for a generated call wrapper, if resolvable."""
    if cf.klass is not None:
        return _member_wrapper_shape(cf)
    target = _resolve_callable(None, cf.method_name)
    if target is None:
        return None
    if hasattr(target, "function"):
        return _template_wrapper_shape(cf, target)
    return _function_wrapper_shape(cf, target)


def wrapper_code(cf: CallFunc) -> str:
    """The C++ wrapper ROOT generates to call ``cf`` through its C interface."""
    name = _next_wrapper_name()
    shape = _wrapper_shape(cf)
    if shape is None:
        body = ["   return;"]
    else:
        returns, call = shape
        statement = call if returns == "void" else f"(void)({call})"
        body = [f"   {statement};", f"   {statement};", "   return;"]
    return "\n".join(
        [f'extern "C" void {name}(void* obj, int nargs, void** args, void* ret)', "{", *body, "}"]
    )


def _declared_types(
    klass: Any, target: Any, method_name: str, count: int, proto: str = ""
) -> tuple[Any, ...]:
    """The declared parameter types of a function or constructor being called."""
    if klass is None:
        sig = getattr(target, "__cpp_signature__", None)
        if sig is not None:
            return tuple(sig.declared)
        return tuple(_format_parameters(proto)) if hasattr(target, "function") else ()
    py_cls = klass._class() if hasattr(klass, "_class") else None
    for row in getattr(py_cls, "_cxx_methods_", ()):
        if row[0] == method_name and len(row[2]) == count:
            return tuple(row[2])
    return ()


def _bind_argument(value: Any, declared: tuple[Any, ...], index: int) -> Any:
    """Make a raw pointer argument into the declared class it points at, as C++ does."""
    if index >= len(declared):
        return value
    from ...pycxx.runtime.namespace import DECLARED

    spelling = str(declared[index])
    cls = DECLARED.get(spelling.split("<", 1)[0])
    if not isinstance(cls, type) or not hasattr(value, "value"):
        return value
    if "<" in spelling:
        return SimpleNamespace(fMember=value.value)
    return cls(value.value)


class CallFuncIFacePtr:
    """``CallFunc_IFacePtr``'s interface: ``fGeneric`` invokes the configured ``CallFunc``."""

    def __init__(self, func: CallFunc) -> None:
        self._func = func
        self.fGeneric = self._generic

    def _generic(self, obj: Any, nargs: Any, args: Any, result: Any) -> Any:
        """Call the method ``fGeneric`` was configured with, writing a result if asked."""
        method = self._func._method
        if method is None:
            return None
        owner = getattr(method, "_owner", None)
        cls = owner._class() if owner is not None else None
        values = [args[index].value if isinstance(args[index], Cell) else args[index]
                  for index in range(int(nargs))]
        signature = getattr(method, "_signature", None)
        if cls is not None and self._constructs(signature):
            _write_out(result, cls(*values))
            return None
        return self._invoke(method, cls, obj, values, result)

    @staticmethod
    def _constructs(signature: Any) -> bool:
        """Whether the configured method is a constructor."""
        return signature is not None and signature[8] == "constructor"

    @staticmethod
    def _invoke(method: Any, cls: Any, obj: Any, values: list[Any], result: Any) -> Any:
        """Invoke the configured method on an object, or on the class when there is none."""
        target = obj.value if isinstance(obj, Cell) else obj
        name = str(method.GetName())
        if target is not None:
            returned = getattr(target, name)(*values)
        elif cls is not None:
            returned = getattr(cls, name)(*values)
        else:
            return None
        _write_out(result, returned)
        return returned


def execute_with_args_and_return(
    method: Any, address: Any, args: Any, nargs: int, ret: Any
) -> None:
    """``TInterpreter::ExecuteWithArgsAndReturn``: invoke a ``TMethod`` on an address."""
    target = getattr(address, "value", address)
    values = [getattr(args[i], "value", args[i]) for i in range(int(nargs))]
    returned = getattr(target, str(method.GetName()))(*values)
    _write_out(ret, returned)


class CallFunc:
    """``CallFunc_t``: an interpreter handle for calling a C++ function or method."""

    def __init__(self) -> None:
        self.klass: Any = None
        self.method_name = ""
        self.proto = ""
        self.args: list[Any] = []
        self.valid = False
        self._method: Any = None

    def set_func_method(self, method: Any) -> None:
        """Set the call from a ``TMethod`` reflection handle."""
        self._method = method
        self.klass = getattr(method, "_owner", None)
        self.method_name = str(method.GetName())
        signature = getattr(method, "_signature", None)
        self.proto = ", ".join(signature[2]) if signature is not None else ""
        self.args = []
        self.valid = True

    def set_func(self, class_info: Any, method: Any, params: Any = "") -> None:
        self.klass = class_info._klass if hasattr(class_info, "_klass") else None
        self.method_name = str(method).strip()
        self.proto = str(params).strip()
        self.args = list(_parse_arg_string(str(params)))
        self.valid = _resolve_callable(self.klass, self.method_name) is not None

    def set_func_proto(
        self, class_info: Any, method: Any, proto: Any = "", mode: Any = 1
    ) -> None:
        """Resolve ``method`` on ``class_info`` matching C++ parameter prototype ``proto``."""
        self.klass = class_info._klass if hasattr(class_info, "_klass") else None
        self.method_name = str(method).strip()
        self.proto = str(proto).strip()
        self.args = []
        text = self.proto
        cname = self.klass.GetName() if self.klass is not None else ""
        stl_match = _match_stl_proto(cname, self.method_name, text)
        if stl_match is not None:
            self.valid = stl_match
            return
        if self.klass is not None and text:
            found = self.klass.GetMethodWithPrototype(self.method_name, text, False, int(mode))
            self.valid = found is not None
            return
        self.valid = _resolve_callable(self.klass, self.method_name) is not None

    def set_args(self, params: Any) -> None:
        self.args = list(_parse_arg_string(str(params)))

    def reset_arg(self) -> None:
        self.args.clear()

    def set_arg(self, value: Any) -> None:
        self.args.append(value)

    def exec_on(self, address: Any = None, result: Any = None) -> Any:
        target = (
            getattr(address, self.method_name, None)
            if address is not None and address != 0
            else _resolve_callable(self.klass, self.method_name)
        )
        if not callable(target):
            raise AttributeError(f"CallFunc cannot resolve {self.method_name!r}")
        declared = _declared_types(self.klass, target, self.method_name, len(self.args), self.proto)
        args = [_bind_argument(value, declared, index) for index, value in enumerate(self.args)]
        returned = target(*args)
        if isinstance(result, TInterpreterValue):
            result.set_value(returned)
        elif result is not None:
            _write_out(result, returned)
        return returned

    def exec_with_return(self, address: Any = None, ret: Any = None) -> None:
        """Call through the handle and write the pointed-to result into ``ret``."""
        returned = self.exec_on(address)
        _write_out(ret, [getattr(returned, "fMember", returned)])


class TMethodCall(TNamed):
    """``TMethodCall``: a bound method call invoked through ROOT's reflection API."""

    def __init__(self, klass: Any = None, method: Any = "", params: Any = "") -> None:
        from .reflection import TMethod

        self._descriptor = klass if isinstance(klass, TMethod) else None
        if self._descriptor is not None:
            method, klass = klass.GetName(), klass.GetClass()
        super().__init__(str(method), str(params))
        self._klass = klass
        self._params = str(params)

    def InitWithPrototype(self, klass: Any, method: Any, proto: Any = "") -> None:
        self._descriptor = None
        self._klass = klass
        self._name = str(method)
        self._params = str(proto)

    def IsValid(self) -> bool:
        return self._descriptor is not None or (
            bool(self._name) and _resolve_callable(self._klass, self._name) is not None
        )

    def GetMethodName(self) -> str:
        return self._name

    def GetMethod(self) -> Any:
        if self._descriptor is not None:
            return self._descriptor
        if self._klass is not None and hasattr(self._klass, "GetMethodAny"):
            return self._klass.GetMethodAny(self._name)
        return None

    def Execute(self, *args: Any) -> Any:
        """Invoke the method across ROOT's ``Execute`` overloads.

        - ``Execute()``: call a static/class method with stored params.
        - ``Execute(ret_cell)``: call a static/class method and store its return value.
        - ``Execute(obj)``: call ``obj.<method>()``.
        - ``Execute(obj, params)``: parse C++ argument string ``params`` and call on ``obj``.
        - ``Execute(obj, params, ret_cell)``: call on ``obj`` and store the return value.
        """
        if self._descriptor is not None and not self._valid_call(args):
            return None
        if not args:
            return self._call_target(None, self._params, None)
        if len(args) == 1:
            arg0 = args[0]
            if self._klass is None:
                return self._call_target(None, self._params, arg0)
            target = arg0.value if hasattr(arg0, "value") else arg0
            if hasattr(target, self._name):
                return self._call_target(target, self._params, None)
            return self._call_target(None, self._params, arg0)
        ret = args[2] if len(args) >= 3 else None
        return self._call_target(args[0], str(args[1]), ret)

    def _valid_call(self, args: tuple[Any, ...]) -> bool:
        """Check a reflected instance call before dispatch to the Python binding."""
        from .messages import message
        from .reflection import kIsStatic

        method = self._descriptor
        assert method is not None
        if method.Property() & kIsStatic:
            return True
        if not args or args[0] is None:
            text = f"The method {self._name} is called without an object."
        else:
            minimum = method.GetNargs() - method.GetNargsOpt()
            given = len(_parse_arg_string(str(args[1]) if len(args) > 1 else self._params))
            if given >= minimum:
                return True
            text = (f"Not enough arguments provided for {self._name} "
                    f"({given} instead of the minimum {minimum})")
        message("Error", "TClingCallFunc::exec", text)
        return False

    def _call_target(self, obj: Any, params: str, ret: Any) -> Any:
        parsed = _parse_arg_string(params)
        if obj is not None:
            bound = getattr(obj, self._name)
            returned = bound(*parsed)
        elif (
            self._name == "Class_Name"
            and self._klass is not None
            and hasattr(self._klass, "GetName")
        ):
            returned = self._klass.GetName()
        else:
            func = _resolve_callable(self._klass, self._name)
            if func is None and self._klass is not None:
                func = getattr(self._klass, self._name, None)
            if not callable(func):
                raise AttributeError(f"TMethodCall cannot resolve {self._name!r}")
            returned = func(*parsed)
        if ret is not None:
            _write_out(ret, returned)
        return returned


def _unpack_obj_array(params: Any) -> list[Any]:
    """Convert a ``TObjArray`` of ``TObjString`` arguments (or null/0) to Python strings."""
    if params is None or params == 0:
        return []
    return [item.GetString() if hasattr(item, "GetString") else str(item) for item in params]


def _check_arity(name: str, got: int, low: int, high: int) -> bool:
    """Report ROOT's ``TInterpreter::Execute`` arity error and return whether ``got`` fits."""
    from .messages import message

    if got > high:
        message(
            "Error",
            "TInterpreter::Execute",
            "Too many parameters to call %s, got %d but expected at most %d.",
            name,
            got,
            high,
        )
        return False
    if got < low:
        if low == high:
            message(
                "Error",
                "TInterpreter::Execute",
                "Too few arguments to call %s, got only %d but expected %d.",
                name,
                got,
                low,
            )
        else:
            message(
                "Error",
                "TInterpreter::Execute",
                "Too few arguments to call %s, got only %d but expected "
                "at least %d and at most %d.",
                name,
                got,
                low,
                high,
            )
        return False
    return True


def execute_method(obj: Any, method: Any, params: Any = None, error: Any = None) -> None:
    """``TObject::Execute`` / ``TInterpreter::Execute``: invoke a method by name or ``TMethod``."""
    from .messages import message

    if isinstance(method, str):
        bound = getattr(obj, method, None)
        if callable(bound):
            bound(*_parse_arg_string("" if params is None else str(params)))
        _write_out(error, 0)
        return
    if method is None:
        message("Error", "TInterpreter::Execute", "No method was defined")
        _write_out(error, 1)
        return
    name = method.GetName()
    args = _unpack_obj_array(params)
    high = int(method.GetNargs())
    low = max(0, high - int(method.GetNargsOpt()))
    if not _check_arity(name, len(args), low, high):
        _write_out(error, 1)
        return
    bound = getattr(obj, name, None)
    if callable(bound):
        bound(*args)
    _write_out(error, 0)


def evaluate_into(expr: Any, value: TInterpreterValue) -> bool:
    """``gInterpreter->Evaluate(expr, val)``: populate ``value`` from a function or expression."""
    text = str(expr).strip()
    source = DECLARED_SOURCES.get(text)
    if source is not None:
        header = f"Function {text}\nCompiled at <Declare>:\n{source}\n"
        value.set_value(_namespace().get(text), text=header, type_name="function")
        return True
    from .troot import gInterpreter

    result = gInterpreter.Calc(text)
    value.set_value(result)
    return True


#: Extra ROOT typedefs outside ``wdeclared.ROOT_TYPEDEFS`` queried via ``GetListOfTypes``.
_EXTRA_TYPEDEFS: dict[str, str] = {
    "KeySym_t": "unsigned long",
    "TBuffer::CacheList_t": "vector<TVirtualArray*>",
}
#: Typedefs declared by loaded dictionaries and libraries.
REGISTERED_TYPEDEFS: dict[str, str] = {}


def note_typedefs(aliases: dict[str, str]) -> None:
    """Register typedef aliases from a loaded dictionary for ``gROOT->GetListOfTypes()``."""
    REGISTERED_TYPEDEFS.update(aliases)

#: Matches ``[std::]vector<T>::(value_type|reference)``.
_VEC_TYPEDEF = re.compile(r"^(?:std::)?vector<(.+)>::(value_type|reference)$")

#: Matches ``[std::]map<K, V>::(key_type|value_type)``.
_MAP_TYPEDEF = re.compile(r"^(?:std::)?map<([^,]+),(.+)>::(key_type|value_type)$")


def _clean_stl_type(name: str) -> str:
    """Normalise an STL element type to ROOT's short spelling (``std::string`` -> ``string``)."""
    text = name.strip()
    if text in ("std::string", "string"):
        return "string"
    return text.removeprefix("std::")


def _resolve_typedef(name: str) -> Any:
    """Resolve a fundamental type, ROOT typedef, or STL member typedef to a ``TDataType``."""
    from ...wdeclared import ROOT_TYPEDEFS
    from .reflection import DATA_TYPES, TDataType

    by_name = {tname: (code, size) for code, (tname, size) in DATA_TYPES.items()}
    if name in by_name:
        code, size = by_name[name]
        return TDataType(name, code, size)
    target = (
        ROOT_TYPEDEFS.get(name) or _EXTRA_TYPEDEFS.get(name) or REGISTERED_TYPEDEFS.get(name)
    )
    if target is not None:
        code, size = by_name.get(target, (0, 0))
        return TDataType(name, code, size, type_name=target)
    vec = _VEC_TYPEDEF.match(name)
    if vec:
        elem = _clean_stl_type(vec.group(1))
        code, size = by_name.get(elem, (0, 0))
        return TDataType(name, code, size, type_name=elem)
    mapped = _MAP_TYPEDEF.match(name)
    if mapped:
        key = _clean_stl_type(mapped.group(1))
        val = _clean_stl_type(mapped.group(2))
        resolved = key if mapped.group(3) == "key_type" else f"pair<const {key},{val}>"
        return TDataType(name, 0, 0, type_name=resolved)
    return None


def make_types_list() -> Any:
    """Construct the ``gROOT->GetListOfTypes()`` collection with lazy typedef resolution."""
    from .collections import TList
    from .reflection import DATA_TYPES, TDataType

    class _TListOfTypes(TList):
        def FindObject(self, name: Any) -> Any:
            found = super().FindObject(name)
            if found is not None or not isinstance(name, str):
                return found
            resolved = _resolve_typedef(name.strip())
            if resolved is not None:
                self.Add(resolved)
            return resolved

    types = _TListOfTypes()
    seen: set[str] = set()
    for code, (tname, size) in DATA_TYPES.items():
        if tname and tname not in seen:
            seen.add(tname)
            types.Add(TDataType(tname, code, size))
    return types
