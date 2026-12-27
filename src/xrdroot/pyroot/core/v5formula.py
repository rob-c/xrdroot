"""``ROOT::v5::TFormula``: the legacy formula class, including string comparisons.

ROOT keeps the version-5 formula compiler beside the modern one, and old macros
reach it as ``ROOT::v5::TFormula``.  Its string expressions compare literals
with ``==``/``!=`` and test substrings with ``strstr``; a mixed string and
number in arithmetic is a compile error that leaves the numeric operand as the
result.  Numeric formulas are handed to this kit's modern :class:`TFormula`,
while a string formula is evaluated as the Python expression it spells.
"""

from __future__ import annotations

import ast
from typing import Any

from ...errors import UnsupportedFeatureError
from .messages import message
from .objects import TNamed

__all__ = ["TFormulaV5"]

#: The four variables a version-5 formula knows, by their one-based dimension.
_VARIABLES = {"x": 1, "y": 2, "z": 3, "t": 4}

_OPERATOR_SYMBOLS: dict[type[ast.operator], str] = {
    ast.Add: "+",
    ast.Sub: "-",
    ast.Mult: "*",
    ast.Div: "/",
    ast.Mod: "%",
}


def _string_test(haystack: Any, needle: Any) -> int:
    """C ``strstr`` as the version-5 formula evaluates it: one when found, else zero."""
    return 1 if str(needle) in str(haystack) else 0


def _is_string_formula(text: str) -> bool:
    """Whether ``text`` uses a string literal or ``strstr``, which the modern parser refuses."""
    return '"' in text or "'" in text or "strstr" in text


def _numeric_constant(node: ast.expr) -> float | None:
    """The value of a numeric literal node, or ``None`` for anything else."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    return None


class _StringCompiler:
    """Rewrite a string formula's Python AST and note the version-5 compile errors."""

    def __init__(self) -> None:
        self.failed = False
        self.dimension = 1

    def compile(self, text: str) -> ast.Expression:
        """The expression rewriting a version-5 string formula, with its dimension noted."""
        try:
            tree = ast.parse(text, mode="eval")
        except SyntaxError as why:
            raise UnsupportedFeatureError(
                f"ROOT::v5::TFormula cannot parse the formula {text!r}: {why.msg}. Write the "
                "formula as a C++ expression with string literals, comparisons and strstr."
            ) from None
        found = max(
            (
                _VARIABLES[node.id]
                for node in ast.walk(tree)
                if isinstance(node, ast.Name) and node.id in _VARIABLES
            ),
            default=0,
        )
        self.dimension = found or 1
        body, _kind = self._rewrite(tree.body)
        tree.body = body
        if self.failed:
            self.dimension = 0
        ast.fix_missing_locations(tree)
        return tree

    def _rewrite(self, node: ast.expr) -> tuple[ast.expr, str]:
        """Rewrite one expression and say whether it is a string, a number or other."""
        if isinstance(node, ast.Constant):
            return self._rewrite_constant(node)
        if isinstance(node, ast.Name):
            return self._rewrite_name(node)
        if isinstance(node, ast.UnaryOp):
            return self._rewrite_unary(node)
        if isinstance(node, ast.BinOp):
            return self._rewrite_binary(node)
        if isinstance(node, ast.Compare):
            return self._rewrite_compare(node)
        if isinstance(node, ast.Call):
            return self._rewrite_call(node)
        raise UnsupportedFeatureError(
            "ROOT::v5::TFormula understands only literals, variables, strstr, comparisons "
            f"and arithmetic; it cannot evaluate {type(node).__name__}. Write the formula "
            "without that construct, or use ROOT.TFormula for a modern formula."
        )

    def _rewrite_constant(self, node: ast.Constant) -> tuple[ast.expr, str]:
        """A literal is a string when it holds text and a number otherwise."""
        return node, "string" if isinstance(node.value, str) else "number"

    def _rewrite_name(self, node: ast.Name) -> tuple[ast.expr, str]:
        """A known variable is a number; another identifier is outside the legacy formulas."""
        return node, "number" if node.id in _VARIABLES else "other"

    def _rewrite_unary(self, node: ast.UnaryOp) -> tuple[ast.expr, str]:
        """A unary operator keeps a numeric operand numeric and anything else other."""
        operand, kind = self._rewrite(node.operand)
        node.operand = operand
        return node, "number" if kind == "number" else "other"

    def _rewrite_compare(self, node: ast.Compare) -> tuple[ast.expr, str]:
        """A comparison of strings or numbers produces a number."""
        node.left, _ = self._rewrite(node.left)
        node.comparators = [self._rewrite(each)[0] for each in node.comparators]
        return node, "number"

    def _rewrite_binary(self, node: ast.BinOp) -> tuple[ast.expr, str]:
        """Rewrite an arithmetic expression, reporting the version-5 operand error."""
        left, left_kind = self._rewrite(node.left)
        right, right_kind = self._rewrite(node.right)
        node.left, node.right = left, right
        if left_kind == "number" and right_kind == "number":
            return node, "number"
        symbol = _OPERATOR_SYMBOLS.get(type(node.op), "operator")
        message(
            "Error",
            "ROOT::v5::TFormula::Compile",
            f'"{symbol}" requires two numerical operands.',
        )
        self.failed = True
        recovered: float | None = None
        if isinstance(node.op, ast.Add):
            recovered = _numeric_constant(left)
            if recovered is None:
                recovered = _numeric_constant(right)
        return ast.Constant(value=0.0 if recovered is None else recovered), "number"

    def _rewrite_call(self, node: ast.Call) -> tuple[ast.expr, str]:
        """Rewrite a call: only ``strstr`` is a string formula's numeric function."""
        if not isinstance(node.func, ast.Name) or node.func.id != "strstr":
            raise UnsupportedFeatureError(
                "ROOT::v5::TFormula's string evaluator knows only strstr; write the formula "
                "without another string function, or use ROOT.TFormula for a modern formula."
            )
        if len(node.args) != 2 or node.keywords:
            raise UnsupportedFeatureError(
                "ROOT::v5::TFormula's strstr takes two string arguments; pass exactly two "
                "string arguments, as strstr(haystack, needle)."
            )
        node.args = [self._rewrite(each)[0] for each in node.args]
        return node, "number"


class TFormulaV5(TNamed):
    """``ROOT::v5::TFormula``: a legacy formula, with its string comparisons and ``strstr``."""

    def __init__(self, name: Any = "", formula: Any = "", addToGlobals: bool = False) -> None:
        del addToGlobals
        text = str(formula)
        super().__init__(str(name), text)
        self._modern: Any = None
        self._code: Any = None
        self._ndim = 1
        if not _is_string_formula(text):
            from .funcs import TFormula as ModernFormula

            self._modern = ModernFormula(str(name), text)
            return
        compiler = _StringCompiler()
        tree = compiler.compile(text)
        self._ndim = compiler.dimension
        self._code = compile(tree, "<ROOT::v5::TFormula>", "eval")

    def ClassName(self) -> str:
        """``ClassName``: the version-5 class keeps ROOT's ``TFormula`` spelling."""
        return "TFormula"

    def GetNdim(self) -> int:
        """``GetNdim``: how many variables the formula uses, at least one for a plain literal."""
        if self._modern is not None:
            return int(self._modern.GetNdim())
        return int(self._ndim)

    def Eval(self, x: Any = 0.0, y: Any = 0.0, z: Any = 0.0, t: Any = 0.0) -> float:
        """``Eval``: the formula's numeric value at ``(x, y, z, t)``."""
        if self._modern is not None:
            return float(self._modern.Eval(x, y, z, t))
        scope = {
            "x": float(x),
            "y": float(y),
            "z": float(z),
            "t": float(t),
            "strstr": _string_test,
        }
        value = eval(self._code, {"__builtins__": {}}, scope)
        if isinstance(value, str):
            return 0.0
        return float(value)
