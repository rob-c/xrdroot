"""Schema evolution rules: ``TSchemaRule``, ``TSchemaRuleSet``, and rule evaluation.

ROOT dictionaries and ``#pragma read`` directives attach schema-evolution rules to
``TClass`` instances, even before the target ``TClass`` has been instantiated. Keeping a
registry indexed by target class name preserves delayed registration semantics (such as
``roottest/root/io/evolution/rules/CheckRuleRegistration``) and lets object deserialisation
apply both rename rules and arithmetic/expression ``code="..."`` read rules.
"""

from __future__ import annotations

import ast
import operator
import re
import sys
from collections.abc import Callable, Mapping
from typing import Any

import numpy as np

from .objects import TObject

__all__ = [
    "TSchemaRule",
    "TSchemaRuleSet",
    "apply_code_rules",
    "register_rule",
    "rules_for",
]

#: Binary operators permitted inside safe expression-based ``#pragma read`` code blocks.
_BINOPS: dict[type[ast.operator], Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}

#: Comparisons permitted inside safe expression-based ``#pragma read`` code blocks: a counted
#: loop's condition is written as one, ``i < onfile.fN``.
_COMPARES: dict[type[ast.cmpop], Callable[[Any, Any], Any]] = {
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
}

#: Unary operators permitted inside safe expression-based ``#pragma read`` code blocks.
_UNOPS: dict[type[ast.unaryop], Callable[[Any], Any]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

#: One simple assignment statement inside a ``#pragma read`` C++ code block.
_ASSIGN = re.compile(r"^\s*(?:newObj->)?([A-Za-z_]\w*)\s*=\s*(.+?)\s*$")
#: Local variable declaration such as ``int i = 0`` or ``Char_t* gtc = fArray``: the type,
#: which a rule spells as ROOT's typedefs do, and the name it gives the value.
_LOCAL_DECL = re.compile(
    r"^\s*(?:const\s+|static\s+)*(?:[A-Za-z_]\w*::)*[A-Za-z_]\w*\s*\**\s+([A-Za-z_]\w*)\s*=\s*(.+?)\s*$"
)
#: Indexed member assignment such as ``fArray[i++] = cont``.
_INDEX_ASSIGN = re.compile(
    r"^\s*(?:newObj->)?([A-Za-z_]\w*)\s*\[\s*([A-Za-z_]\w*)(\+\+)?\s*\]\s*=\s*(.+?)\s*$"
)
#: A call of a member's method, such as ``all->Delete()`` or ``all->AddAll(onfile.persist)``:
#: the member on the left, the method's name, and its arguments as C++ writes them.
_MEMBER_CALL = re.compile(
    r"^\s*(?:newObj->)?([A-Za-z_]\w*)\s*->\s*([A-Za-z_]\w*)\s*\((.*)\)\s*$", re.S
)
#: The words C++ spells a non-number value with, which a rule's code may assign.
_KEYWORDS: dict[str, Any] = {"true": True, "false": False, "nullptr": None}
#: Range-based ``for`` loop inside a schema-evolution rule code block.
_RANGE_FOR = re.compile(
    r"^\s*for\s*\(\s*(?:const\s+)?(?:[\w:<>]+\s*[&*]?\s+)?([A-Za-z_]\w*)\s*:\s*([^)]+?)\)\s*(.+)$",
    re.S,
)
#: A counted ``for`` loop, ``for (int i = 0; i < 3; i++)``: the loop a rule walks an array
#: with, saying element by element what the class now holds there.
_COUNTED_FOR = re.compile(
    r"^\s*for\s*\(\s*(?P<init>[^;]*);\s*(?P<cond>[^;]*);\s*(?P<step>[^);]*)\)\s*(?P<body>.+)$",
    re.S,
)
#: How a counted loop moves its counter on: ``i++``, ``++i``, ``i--``, ``i += 2``.
_STEPS = re.compile(
    r"^\s*(?:(?P<post>[A-Za-z_]\w*)\s*(?P<op>\+\+|--)|(?P<pre>\+\+|--)\s*(?P<before>[A-Za-z_]\w*)"
    r"|(?P<add>[A-Za-z_]\w*)\s*(?P<sign>[+-])=\s*(?P<amount>.+?))\s*$"
)
#: How many times a rule's loop may turn over before it is taken to be one that never ends.
_LOOP_LIMIT = 1 << 20
#: The array a rule's code makes with ``new``, which a NumPy buffer stands in for.
_NEW_ARRAY = re.compile(r"\bnew\s+([A-Za-z_]\w*)\s*\[\s*([^\]]+?)\s*\]")
#: What an array of each C++ type holds, in NumPy's words: a rule converting an ``int`` array
#: to ``char`` writes each element through the narrower type, as C++ does.
_DTYPES: dict[str, Any] = {
    "Char_t": np.int8,
    "UChar_t": np.uint8,
    "char": np.int8,
    "Short_t": np.int16,
    "UShort_t": np.uint16,
    "short": np.int16,
    "Int_t": np.int32,
    "UInt_t": np.uint32,
    "int": np.int32,
    "unsigned": np.uint32,
    "Long_t": np.int64,
    "ULong_t": np.uint64,
    "long": np.int64,
    "size_t": np.uint64,
    "Float_t": np.float32,
    "float": np.float32,
    "Double_t": np.float64,
    "double": np.float64,
}
#: A pointer's element, ``*(gtc + i)``, which is C++ for the ``i``th value of an array.
_DEREF = re.compile(r"\*\s*\(\s*([A-Za-z_]\w*)\s*\+\s*([^()]+?)\s*\)")
#: A write through a pointer, ``*(gtc + i) = value``, which is how a rule fills an array.
_DEREF_ASSIGN = re.compile(r"^\s*\*\s*\(\s*([A-Za-z_]\w*)\s*\+\s*([^()]+?)\s*\)\s*=\s*(.+?)\s*$")

#: ``std::cout << ...`` stream output inside a schema-evolution rule code block.
_COUT = re.compile(r"^\s*(?:std::)?cout\s*<<\s*(.+)$", re.S)
#: ``onfile.member`` reference inside a ``#pragma read`` code block.
_ONFILE = re.compile(r"\bonfile\.([A-Za-z_]\w*)")
#: Key-value attribute pair in a ``TSchemaRule`` string specification.
_ATTR = re.compile(r'(\w+)\s*=\s*"([^"]*)"')
#: Basic C++ string-literal escape table.
_ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}


def _safe_eval(node: ast.AST, env: Mapping[str, Any]) -> Any:
    """Evaluate a restricted arithmetic AST node against ``env``."""
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return env[node.id]
    if isinstance(node, ast.UnaryOp):
        return _UNOPS[type(node.op)](_safe_eval(node.operand, env))
    if isinstance(node, ast.BinOp):
        left = _safe_eval(node.left, env)
        right = _safe_eval(node.right, env)
        return _BINOPS[type(node.op)](left, right)
    if isinstance(node, ast.Subscript):
        return _safe_eval(node.value, env)[int(_safe_eval(node.slice, env))]
    if isinstance(node, ast.Compare):
        left = _safe_eval(node.left, env)
        for op, right in zip(node.ops, node.comparators, strict=True):
            held = _safe_eval(right, env)
            if not _COMPARES[type(op)](left, held):
                return False
            left = held
        return True
    raise ValueError(f"unsupported schema-rule expression node: {type(node).__name__}")


def _eval_expr(
    expr: str,
    row: Mapping[str, Any],
    target_obj: Any,
    locals_env: Mapping[str, Any] | None = None,
) -> Any:
    """Evaluate a C++ expression referencing ``onfile.<m>``, locals, or target attributes."""
    env: dict[str, Any] = dict(_KEYWORDS)
    env.update(vars(target_obj) if hasattr(target_obj, "__dict__") else {})
    if locals_env:
        env.update(locals_env)
    held = _cpp_expression(expr, row, env)
    return _safe_eval(ast.parse(held, mode="eval").body, env)


def _cpp_expression(expr: str, row: Mapping[str, Any], env: dict[str, Any]) -> str:
    """``expr`` in Python's spelling: what the file's members hold, the array a rule makes,
    and the element a pointer reaches.

    A rule's code is C++ written for a dictionary: ``onfile.fN`` is a member of the file's
    layout, ``new Char_t[n]`` an array to fill element by element, and ``*(gtc + i)`` the
    ``i``th of them. Each is bound to a name in ``env`` - or rewritten as the subscript it
    means - so the arithmetic itself is evaluated as an expression.
    """

    def member(found: re.Match[str]) -> str:
        key = f"__onfile_{found.group(1)}"
        env[key] = row[found.group(1)]
        return key

    def made(found: re.Match[str]) -> str:
        key = f"__new_{len(env)}"
        spelled = _ONFILE.sub(member, found.group(2).strip())
        count = int(_safe_eval(ast.parse(spelled, mode="eval").body, env))
        env[key] = np.zeros(count, _DTYPES.get(found.group(1), np.float64))
        return key

    spelled = _ONFILE.sub(member, expr.strip())
    spelled = _NEW_ARRAY.sub(made, spelled)
    return _DEREF.sub(r"\1[\2]", spelled)


def _split_top_level(text: str, sep: str) -> list[str]:
    """Split ``text`` on ``sep`` outside double quotes and braces."""
    parts: list[str] = []
    depth, in_str, esc, start, idx = 0, False, False, 0, 0
    step = len(sep)
    while idx < len(text):
        ch = text[idx]
        if in_str:
            in_str, esc = (in_str, False) if esc else (ch != '"', ch == "\\")
        elif ch == '"':
            in_str = True
        elif ch in "{}()":
            depth += 1 if ch in "{(" else -1
        elif depth == 0 and text.startswith(sep, idx):
            parts.append(text[start:idx])
            idx += step
            start = idx
            continue
        idx += 1
    parts.append(text[start:])
    return parts


def _decode_cpp_string(token: str) -> str:
    """Unquote a C++ string literal, decoding common backslash escapes."""
    inner = token[1:-1]
    return re.sub(r"\\([ntr\"\\])", lambda m: _ESCAPES[m.group(1)], inner)


def _format_cout_part(
    part: str,
    onfile: Mapping[str, Any],
    target_obj: Any,
    locals_env: Mapping[str, Any],
) -> str:
    """Format one ``<<`` operand for ``std::cout`` inside a schema rule."""
    token = part.strip()
    if token in ("std::endl", "endl"):
        return "\n"
    if len(token) >= 2 and token[0] == '"' and token[-1] == '"':
        return _decode_cpp_string(token)
    return str(_eval_expr(token, onfile, target_obj, locals_env))


def _apply_deref_assign(
    match: re.Match[str],
    onfile: Mapping[str, Any],
    target_obj: Any,
    locals_env: dict[str, Any],
) -> bool:
    """Apply ``*(gtc + i) = value``: the element a rule's own array holds at ``i``."""
    name, where, rhs = match.groups()
    held = locals_env.get(name)
    if held is None:
        raise KeyError(name)
    held[int(_eval_expr(where, onfile, target_obj, locals_env))] = _eval_expr(
        rhs, onfile, target_obj, locals_env
    )
    return True


def _apply_index_assign(
    match: re.Match[str],
    onfile: Mapping[str, Any],
    target_obj: Any,
    locals_env: dict[str, Any],
) -> bool:
    """Apply ``arr[idx] = expr`` (with optional ``idx++`` post-increment)."""
    arr_name, idx_name, post_inc, rhs = match.groups()
    idx = int(locals_env[idx_name])
    value = _eval_expr(rhs, onfile, target_obj, locals_env)
    arr = getattr(target_obj, arr_name)
    arr[idx] = value
    if post_inc:
        locals_env[idx_name] = idx + 1
    return True


#: One statement's body without the braces a rule may put round it.
def _unbraced(body: str) -> str:
    """The statements of ``body``: a block's braces are how C++ groups them, not their text."""
    inner = body.strip()
    if inner.startswith("{") and inner.endswith("}"):
        inner = inner[1:-1].strip()
    return inner


def _apply_range_for(
    match: re.Match[str],
    onfile: Mapping[str, Any],
    target_obj: Any,
    locals_env: dict[str, Any],
) -> bool:
    """Execute ``for (T var : iterable) { ... }`` inside a schema rule."""
    var, iterable_expr, raw_body = match.groups()
    inner = _unbraced(raw_body)
    seq = _eval_expr(iterable_expr, onfile, target_obj, locals_env)
    applied = False
    for item in seq:
        locals_env[var] = item
        if _apply_block(inner, onfile, target_obj, locals_env):
            applied = True
    return applied


def _apply_counted_for(
    match: re.Match[str],
    onfile: Mapping[str, Any],
    target_obj: Any,
    locals_env: dict[str, Any],
) -> bool:
    """Execute ``for (int i = 0; i < 3; i++) { ... }`` inside a schema rule.

    This is the loop a conversion rule walks an array with, saying for each element what the
    class now holds there - ``fValues[i] = 1 + onfile.fValues[i]`` for a member the file kept
    as floats and the class holds as doubles. The counter is a local the loop itself moves on,
    so the same body runs until the condition says stop, or until the loop is taken to be one
    that never ends.
    """
    inner = _unbraced(match.group("body"))
    if match.group("init").strip():
        _apply_stmt(match.group("init").strip(), onfile, target_obj, locals_env)
    applied = False
    for _turn in range(_LOOP_LIMIT):
        if not _eval_expr(match.group("cond"), onfile, target_obj, locals_env):
            return applied
        if _apply_block(inner, onfile, target_obj, locals_env):
            applied = True
        _step_once(match.group("step"), onfile, target_obj, locals_env)
    raise ValueError(f"the loop {' '.join(match.group('step').split())} never ends")


def _step_once(
    step: str,
    onfile: Mapping[str, Any],
    target_obj: Any,
    locals_env: dict[str, Any],
) -> None:
    """Move a counted loop's counter on as ``i++``, ``++i``, ``i--`` or ``i += 2`` says."""
    found = _STEPS.match(step)
    if found is None:
        _apply_stmt(step, onfile, target_obj, locals_env)
        return
    name = found.group("post") or found.group("before") or found.group("add")
    held = locals_env.get(name)
    if held is None:
        raise KeyError(name)
    sign = found.group("op") or found.group("pre")
    if sign is not None:
        locals_env[name] = int(held) + (-1 if sign == "--" else 1)
        return
    amount = int(_eval_expr(found.group("amount"), onfile, target_obj, locals_env))
    locals_env[name] = int(held) + (amount if found.group("sign") == "+" else -amount)


def _apply_stmt(
    stmt: str,
    onfile: Mapping[str, Any],
    target_obj: Any,
    locals_env: dict[str, Any],
) -> bool:
    """Execute one C++ statement inside a schema-evolution rule code block.

    The forms are tried in the order a C++ parser settles them - a loop before the assignment its
    header looks like, a member call last - so a rule's code costs one pass over this table and
    each form is a function of its own.
    """
    for pattern, handler in _STATEMENTS:
        found = pattern.match(stmt)
        if found is not None:
            return handler(found, onfile, target_obj, locals_env)
    return False


def _apply_cout(
    found: re.Match[str],
    onfile: Mapping[str, Any],
    target_obj: Any,
    locals_env: dict[str, Any],
) -> bool:
    """``std::cout << a << b``: every operand set out for the reader, as the rule's code prints."""
    chunks = [
        _format_cout_part(part, onfile, target_obj, locals_env)
        for part in _split_top_level(found.group(1), "<<")
    ]
    sys.stdout.write("".join(chunks))
    return True


def _apply_local_decl(
    found: re.Match[str],
    onfile: Mapping[str, Any],
    target_obj: Any,
    locals_env: dict[str, Any],
) -> bool:
    """``int total = 0``: a name the rule's own code goes on to use, held for the rest of it.

    A declaration stands in for no statement of the class being read, so nothing is answered to
    the file: the write is the local's own.
    """
    locals_env[found.group(1)] = _eval_expr(found.group(2), onfile, target_obj, locals_env)
    return False


def _apply_assign(
    found: re.Match[str],
    onfile: Mapping[str, Any],
    target_obj: Any,
    locals_env: dict[str, Any],
) -> bool:
    """``fArray[0] = 1`` or ``fN = 2``: a member of the object being read, set."""
    setattr(target_obj, found.group(1), _eval_expr(found.group(2), onfile, target_obj, locals_env))
    return True


def _apply_member_call(
    found: re.Match[str],
    onfile: Mapping[str, Any],
    target_obj: Any,
    locals_env: Mapping[str, Any],
) -> bool:
    """``all->Delete()``: the method ``found`` names, called on the member the rule addresses.

    A rule may work on what the target already holds - ``{ all->Delete(); all->AddAll(
    onfile.persist); }`` empties a transient cache and fills it from what the file kept -
    so the member named on the left is the object the call is made on, and each argument
    is a whole expression of the rule's own.
    """
    held = getattr(target_obj, found.group(1), None)
    method = getattr(held, found.group(2), None)
    if not callable(method):
        return False
    arguments = [
        _eval_expr(each, onfile, target_obj, locals_env)
        for each in _split_top_level(found.group(3), ",")
        if each.strip()
    ]
    method(*arguments)
    return True


def _apply_block(
    body: str,
    onfile: Mapping[str, Any],
    target_obj: Any,
    locals_env: dict[str, Any],
) -> bool:
    """Execute every top-level statement in ``body``, tolerating unsupported statements."""
    applied = False
    for stmt in _split_top_level(body, ";"):
        text = stmt.strip()
        if not text:
            continue
        try:
            if _apply_stmt(text, onfile, target_obj, locals_env):
                applied = True
        except (
            AttributeError,
            IndexError,
            KeyError,
            ValueError,
            SyntaxError,
            TypeError,
            ZeroDivisionError,
        ):
            continue
    return applied


def _version_matches(spec: str, version: int) -> bool:
    """Whether ``version`` satisfies a ROOT schema version range such as ``[1-3]`` or ``[2]``."""
    cleaned = spec.strip()
    if not cleaned:
        return True
    inner = cleaned.strip("[]")
    for part in inner.split(","):
        token = part.strip()
        if "-" in token:
            lo_s, _, hi_s = token.partition("-")
            lo = int(lo_s) if lo_s.strip() else -(10**9)
            hi = int(hi_s) if hi_s.strip() else 10**9
            if lo <= version <= hi:
                return True
        elif token and int(token) == version:
            return True
    return False


def _member_names(spec: str) -> tuple[str, ...]:
    """Extract member names from a ``source`` or ``target`` specification."""
    names: list[str] = []
    for item in spec.split(";"):
        parts = item.strip().split()
        if parts:
            names.append(parts[-1].partition("[")[0].lstrip("*&"))
    return tuple(names)


class TSchemaRule(TObject):
    """``ROOT::TSchemaRule``: one schema-evolution read rule between source and target classes."""

    kReadRule = 0
    kReadRawRule = 1
    kNone = 99999

    def __init__(self) -> None:
        super().__init__()
        self._source_class = ""
        self._target_class = ""
        self._source = ""
        self._target = ""
        self._version = ""
        self._checksum = ""
        self._code = ""
        self._include = ""
        self._embed = True
        self._rule_type = self.kReadRule
        self._attributes = ""

    def SetSourceClass(self, classname: Any) -> None:
        self._source_class = str(classname)

    def GetSourceClass(self) -> str:
        return self._source_class

    def SetTargetClass(self, classname: Any) -> None:
        self._target_class = str(classname)

    def GetTargetClass(self) -> str:
        return self._target_class

    def SetSource(self, source: Any) -> None:
        self._source = str(source)

    def GetSource(self) -> str:
        return self._source

    def SetTarget(self, target: Any) -> None:
        self._target = str(target)

    def GetTarget(self) -> str:
        return self._target

    def SetVersion(self, version: Any) -> bool:
        self._version = str(version)
        return True

    def GetVersion(self) -> str:
        return self._version

    def SetChecksum(self, checksum: Any) -> bool:
        self._checksum = str(checksum)
        return True

    def GetChecksum(self) -> str:
        return self._checksum

    def SetCode(self, code: Any) -> None:
        self._code = str(code)

    def GetCode(self) -> str:
        return self._code

    def SetInclude(self, include: Any) -> None:
        self._include = str(include)

    def GetInclude(self) -> str:
        return self._include

    def SetEmbed(self, embed: bool) -> None:
        self._embed = bool(embed)

    def GetEmbed(self) -> bool:
        return self._embed

    def SetRuleType(self, kind: int) -> None:
        self._rule_type = int(kind)

    def GetRuleType(self) -> int:
        return self._rule_type

    def SetAttributes(self, attrs: Any) -> None:
        self._attributes = str(attrs)

    def GetAttributes(self) -> str:
        return self._attributes

    def IsValid(self) -> bool:
        """Whether this rule names at least a source class and a target class."""
        return bool(self._source_class and self._target_class)

    def IsRenameRule(self) -> bool:
        """Whether this rule renames one class into another with no member body."""
        return (
            self.IsValid()
            and self._source_class != self._target_class
            and not self._code
            and not self._source
        )

    def IsAliasRule(self) -> bool:
        """Alias rules are rename rules whose source class differs from target."""
        return self.IsRenameRule()

    def TestVersion(self, version: int) -> bool:
        """Whether ``version`` matches this rule's version specification."""
        return _version_matches(self._version, int(version))

    def AsString(self) -> str:
        """Format this rule as a ROOT ``#pragma read``-style specification string."""
        pairs = [
            ("sourceClass", self._source_class),
            ("targetClass", self._target_class),
            ("version", self._version),
            ("source", self._source),
            ("target", self._target),
            ("code", self._code),
        ]
        return " ".join(f'{k}="{v}"' for k, v in pairs if v)

    def Apply(self, onfile: Mapping[str, Any], target_obj: Any) -> bool:
        """Apply this rule's ``code`` statements to ``target_obj`` from ``onfile``."""
        body = self._code.strip()
        if body.startswith("{") and body.endswith("}"):
            body = body[1:-1].strip()
        if not body:
            return False
        needed = _member_names(self._source)
        if any(name not in onfile for name in needed):
            return False
        return _apply_block(body, onfile, target_obj, {})


class TSchemaRuleSet(TObject):
    """``ROOT::TSchemaRuleSet``: collection of schema-evolution rules for one target class."""

    def __init__(self, classname: str = "") -> None:
        super().__init__()
        self._classname = str(classname)
        self._class: Any = None
        self._rules: list[TSchemaRule] = []

    def GetClassName(self) -> str:
        return self._classname

    def GetClass(self) -> Any:
        return self._class

    def SetClass(self, cl: Any) -> None:
        self._class = cl
        if hasattr(cl, "GetName"):
            self._classname = str(cl.GetName())

    def AddRule(self, rule: TSchemaRule, checkConsistency: int = 2) -> bool:
        """Register ``rule`` in this rule set."""
        del checkConsistency
        if not rule.IsValid():
            return False
        self._rules.append(rule)
        return True

    def AddRules(self, ruleset: TSchemaRuleSet, checkConsistency: int = 2) -> bool:
        """Copy every rule from ``ruleset`` into this rule set."""
        return all(self.AddRule(rule, checkConsistency) for rule in ruleset._rules)

    def HasRuleWithSourceClass(self, source: Any) -> bool:
        """Whether any rule in this set has ``source`` as its source class."""
        wanted = str(source).strip()
        return any(rule.GetSourceClass() == wanted for rule in self._rules)

    def FindRules(self, source: Any, version: int | None = None) -> list[TSchemaRule]:
        """Return rules matching ``source`` (and ``version``, when provided)."""
        wanted = str(source).strip()
        return [
            rule
            for rule in self._rules
            if rule.GetSourceClass() == wanted and (version is None or rule.TestVersion(version))
        ]

    def GetRules(self) -> Any:
        """Return a :class:`TObjArray` of all rules in this set."""
        from .collections import TObjArray

        out = TObjArray()
        for rule in self._rules:
            out.Add(rule)
        return out

    def RemoveRule(self, rule: TSchemaRule) -> None:
        """Remove ``rule`` if present."""
        if rule in self._rules:
            self._rules.remove(rule)


#: Global schema rule sets indexed by target class name, supporting delayed TClass loading.
RULES: dict[str, TSchemaRuleSet] = {}


def _rule_from_mapping(fields: Mapping[str, Any]) -> TSchemaRule:
    """Construct a :class:`TSchemaRule` from a parsed field mapping."""
    rule = TSchemaRule()
    target = fields.get("targetClass", "")
    rule.SetSourceClass(fields.get("sourceClass", "") or target)
    rule.SetTargetClass(target)
    rule.SetSource(fields.get("source", ""))
    rule.SetTarget(fields.get("target", ""))
    rule.SetVersion(fields.get("version", ""))
    rule.SetChecksum(fields.get("checksum", ""))
    rule.SetCode(fields.get("code", ""))
    rule.SetInclude(fields.get("include", ""))
    return rule


def register_rule(spec: TSchemaRule | Mapping[str, Any] | str) -> TSchemaRule | None:
    """Register a schema rule (object, field dict, or ROOT attribute string) by target class."""
    if isinstance(spec, str):
        rule = _rule_from_mapping(dict(_ATTR.findall(spec)))
    elif isinstance(spec, Mapping):
        rule = _rule_from_mapping(spec)
    else:
        rule = spec
    if not rule.IsValid():
        return None
    target = rule.GetTargetClass()
    ruleset = RULES.setdefault(target, TSchemaRuleSet(target))
    ruleset.AddRule(rule)
    return rule


def rules_for(classname: str, create: bool = True) -> TSchemaRuleSet | None:
    """Return the :class:`TSchemaRuleSet` for ``classname`` (creating an empty one if requested)."""
    name = str(classname).strip()
    found = RULES.get(name)
    if found is None and create:
        found = RULES[name] = TSchemaRuleSet(name)
    return found


def apply_code_rules(classname: str, onfile: Mapping[str, Any], target_obj: Any) -> bool:
    """Run every registered code rule targeting ``classname`` on ``onfile`` and ``target_obj``."""
    ruleset = RULES.get(str(classname).strip())
    if ruleset is None:
        return False
    applied = False
    for rule in ruleset._rules:
        if rule.Apply(onfile, target_obj):
            applied = True
    return applied


#: Every form a rule's code may take, against the function that applies it: a loop before the
#: assignment its own header looks like, and a member call last, as a C++ parser settles them.
#: It sits here, after every handler, because the table is built when the module is imported.
_STATEMENTS: tuple[tuple[re.Pattern[str], Callable[..., bool]], ...] = (
    (_RANGE_FOR, _apply_range_for),
    (_COUNTED_FOR, _apply_counted_for),
    (_COUT, _apply_cout),
    (_LOCAL_DECL, _apply_local_decl),
    (_DEREF_ASSIGN, _apply_deref_assign),
    (_INDEX_ASSIGN, _apply_index_assign),
    (_ASSIGN, _apply_assign),
    (_MEMBER_CALL, _apply_member_call),
)
