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
from collections.abc import Callable, Mapping
from typing import Any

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

#: Unary operators permitted inside safe expression-based ``#pragma read`` code blocks.
_UNOPS: dict[type[ast.unaryop], Callable[[Any], Any]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

#: One simple assignment statement inside a ``#pragma read`` C++ code block.
_ASSIGN = re.compile(r"^\s*(?:newObj->)?([A-Za-z_]\w*)\s*=\s*(.+?)\s*$")
#: ``onfile.member`` reference inside a ``#pragma read`` code block.
_ONFILE = re.compile(r"\bonfile\.([A-Za-z_]\w*)")
#: Key-value attribute pair in a ``TSchemaRule`` string specification.
_ATTR = re.compile(r'(\w+)\s*=\s*"([^"]*)"')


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
    raise ValueError(f"unsupported schema-rule expression node: {type(node).__name__}")


def _eval_expr(expr: str, row: Mapping[str, Any], target_obj: Any) -> Any:
    """Evaluate a C++ expression referencing ``onfile.<m>`` or target attributes."""
    env: dict[str, Any] = dict(vars(target_obj)) if hasattr(target_obj, "__dict__") else {}

    def _bind(match: re.Match[str]) -> str:
        field = match.group(1)
        key = f"__onfile_{field}"
        env[key] = row[field]
        return key

    rewritten = _ONFILE.sub(_bind, expr.strip())
    tree = ast.parse(rewritten, mode="eval")
    return _safe_eval(tree.body, env)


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
            lo = int(lo_s) if lo_s.strip() else -10**9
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
            names.append(parts[-1].lstrip("*&"))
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
        """Apply this rule's ``code`` assignments to ``target_obj`` from ``onfile``."""
        body = self._code.strip().strip("{}").strip()
        if not body:
            return False
        needed = _member_names(self._source)
        if any(name not in onfile for name in needed):
            return False
        applied = False
        for stmt in body.split(";"):
            text = stmt.strip()
            if not text:
                continue
            match = _ASSIGN.match(text)
            if match is None:
                continue
            lhs, rhs = match.group(1), match.group(2)
            try:
                setattr(target_obj, lhs, _eval_expr(rhs, onfile, target_obj))
                applied = True
            except (KeyError, ValueError, SyntaxError, TypeError, ZeroDivisionError):
                continue
        return applied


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
            if rule.GetSourceClass() == wanted
            and (version is None or rule.TestVersion(version))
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
