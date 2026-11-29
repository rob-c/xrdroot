"""How much of ROOT's primitive API `core` answers, class by class.

    $ python tools/core_survey.py --include ~/.local/root-oracle/include
    $ python tools/core_survey.py --missing --top 20
    $ python tools/core_survey.py --manifest tools/core_api.json        # regenerate the spec
    $ python tools/core_survey.py --ratchet tools/core_baseline.json    # exits 1 on a loss

`core` owns the primitives the engines build on: the ROOT random generators, the numeric
integrators and root finders, the k-d tree and Delaunay triangulation, the smoothing algorithms,
the buffer, and the `TMath` probability functions. This survey holds that ownership to ROOT's
own headers: for each class in `SURFACES` it reads the class's public member names out of the
oracle's header and asks whether the object this project exposes under ROOT's name has them -
`ROOT.TRandom3.RndmArray`, `ROOT.Math.RootFinder.SetMethod`, `ROOT.TMath.Prob`.

The manifest (`tools/core_api.json`) is the extracted spec, so the survey runs without ROOT's
sources; `--manifest` regenerates it from an installed ROOT's headers. A name is *satisfied* when
the Python object has it under ROOT's spelling, or under the snake_case spelling this project
writes its own code in. `--ratchet` fails when a satisfied name disappears or a missing one
appears, the same way `tools/std_survey.py` holds the standard library.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: One entry: the ROOT class, the header it is declared in, and the object this project exposes.
#: ``owner`` is ``""`` for ``ROOT.<root>``, ``"Math"`` for ``ROOT.Math.<root>``.
#:
#: ``TKDTree`` and ``ROOT::Math::KDTree`` are left out on purpose: both are class templates
#: that PyROOT has no instantiation of, so ``ROOT.TKDTree`` answers no member at all and there
#: is nothing a primitive of *this* project could stand in for. A translated macro that writes
#: ``TKDTree<int, int>`` needs the translator's template support, not an API parity here.
SURFACES: tuple[tuple[str, str, str, str], ...] = (
    ("TMath", "TMath.h", "", ""),
    ("TRandom", "TRandom.h", "", ""),
    ("TRandom1", "TRandom1.h", "", ""),
    ("TRandom2", "TRandom2.h", "", ""),
    ("TRandom3", "TRandom3.h", "", ""),
    ("RootFinder", "Math/RootFinder.h", "Math", ""),
    ("Integrator", "Math/Integrator.h", "Math", ""),
    ("GaussIntegrator", "Math/GaussIntegrator.h", "Math", ""),
    ("GaussLegendreIntegrator", "Math/GaussLegendreIntegrator.h", "Math", ""),
    ("AdaptiveIntegratorMultiDim", "Math/AdaptiveIntegratorMultiDim.h", "Math", ""),
    ("BrentMinimizer1D", "Math/BrentMinimizer1D.h", "Math", ""),
    ("Delaunay2D", "Math/Delaunay2D.h", "Math", ""),
    ("ChebyshevApprox", "Math/ChebyshevApprox.h", "Math", ""),
    ("TGraphSmooth", "TGraphSmooth.h", "", ""),
    ("TGraphDelaunay2D", "TGraphDelaunay2D.h", "", ""),
    ("TSpline3", "TSpline3.h", "", ""),
    ("TSpline5", "TSpline5.h", "", ""),
    #: ``ROOT::Math``'s free functions: the four MathCore headers declare them, and a name is
    #: answered when ``ROOT.Math`` has it. A surface with an empty name measures the namespace
    #: object itself, and a header joined by ``+`` is several headers.
    (
        "",
        "Math/PdfFuncMathCore.h+Math/ProbFuncMathCore.h+Math/QuantFuncMathCore.h"
        "+Math/SpecFuncMathCore.h+Math/SpecFuncMathMore.h",
        "Math",
        "",
    ),
)

#: Words a C++ member declaration starts with and which are never the member's name.
NOT_NAMES = frozenset(
    "if for while switch return sizeof static_cast dynamic_cast reinterpret_cast const_cast "
    "decltype alignof throw new delete operator template typename".split()
)

#: Names that belong to a *nested* class or a macro inside the header, not to the class the
#: survey asks about: ``TMath::Limits<T>::Epsilon``, ``fdlibm``'s ``EXTRACT_WORDS``, and
#: ``std::numeric_limits``' ``quiet_NaN``, which a header body mentions without inheriting.
NOT_MEMBERS = frozenset("Epsilon EXTRACT_WORDS GET_FLOAT_WORD quiet_NaN signaling_NaN".split())

#: TObject plumbing and iterator pairs: real C++ members, but not what a primitive *does* -
#: Python has ``repr``, ``copy`` and iteration for them, and none is an algorithm to port.
PLUMBING = frozenset(
    "begin end cbegin cend Clone Copy Print Draw Write Read IsA InheritsFrom ClassName "
    "Class_Version DeclFileName ImplFileName Streamer StreamerNVirtual SetName GetName "
    "SetTitle GetTitle GetUniqueID Error ErrorHandler SysError Warning Info".split()
)

#: A declaration's return type holds no bracket and no semicolon; requiring that keeps a
#: parameter's name (``Double_t beta=1`` in a multi-line declaration, whose text before the next
#: name holds ``);``) out of the names, while a default argument of the declaration's own - which
#: comes after the name - is no obstacle.
DECLARATION = re.compile(
    r"^[ \t]*(?:template[^\n]*\n[ \t]*)?"
    r"(?:static\s+|virtual\s+|inline\s+|constexpr\s+|explicit\s+|friend\s+)*"
    r"[\w:<>,*&\s]*?\b([A-Za-z_]\w*)\s*\(",
    re.M,
)


@dataclass(frozen=True)
class Surface:
    """One ROOT class, its header, and the Python object that stands in for it."""

    name: str
    header: str
    owner: str
    members: tuple[str, ...]

    @property
    def attribute(self) -> str:
        """``Math.RootFinder``: where this project keeps the stand-in.

        An empty ``name`` means the surface *is* the namespace: ``ROOT.Math``'s own functions.
        """
        if not self.name:
            return self.owner
        return f"{self.owner}.{self.name}" if self.owner else self.name


def strip_comments(text: str) -> str:
    """Header text with its comments taken out, so a name in prose is no member."""
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def class_body(text: str, name: str) -> str | None:
    """The body of ``class name`` in ``text``, braces balanced, or ``None`` if it is not there."""
    found = re.search(rf"\bclass\s+{name}\b[^;{{]*\{{", text)
    if found is None:
        return None
    depth, at = 0, found.end() - 1
    while at < len(text):
        if text[at] == "{":
            depth += 1
        elif text[at] == "}":
            depth -= 1
            if depth == 0:
                return text[found.end() : at]
        at += 1
    return None


def public_members(body: str, name: str = "") -> tuple[str, ...]:
    """The member names a class body declares publicly, in the order they are written."""
    names: list[str] = []
    for declaration in DECLARATION.findall(_public_text(body)):
        if declaration in NOT_NAMES or declaration in PLUMBING or declaration in names:
            continue
        if declaration.startswith("ClassDef") or declaration == name:  # the macro, the constructor
            continue
        if declaration in NOT_MEMBERS:
            continue
        if declaration == declaration.lower():  # ``asin``, ``pow``: a parameter or <math.h>
            continue
        names.append(declaration)
    return tuple(names)


def _public_text(body: str) -> str:
    """The lines of a class body a ``public:`` label makes visible, and no others."""
    visible: list[str] = []
    access = "public"
    for line in body.split("\n"):
        stripped = line.strip()
        if stripped in ("public:", "private:", "protected:"):
            access = stripped.rstrip(":")
        elif access == "public" and stripped and not stripped.startswith("#"):
            visible.append(stripped)
    return "\n".join(visible)


FREE_FUNCTION = re.compile(r"^\s*(?:inline\s+)?double\s+([a-zA-Z_]\w*)\s*\(", re.M)


def free_functions(text: str) -> tuple[str, ...]:
    """Every ``double name(...)`` a header declares, in the order it writes them."""
    names: list[str] = []
    for found in FREE_FUNCTION.findall(strip_comments(text)):
        if found not in names:
            names.append(found)
    return tuple(names)


def extracting(header: Path, name: str) -> tuple[str, ...]:
    """The public members of ``name`` in ``header`` - a namespace's functions too, for ``TMath``.

    A ``header`` written with ``+`` is that many headers: it is how ``ROOT::Math``'s free
    functions are gathered, and an empty ``name`` asks for the free functions themselves.
    """
    text = strip_comments(header.read_text(errors="replace"))
    body = class_body(text, name)
    if body is None and name == "TMath":
        found = re.search(r"\bnamespace\s+TMath\s*\{", text)
        if found is None:
            return ()
        body = text[found.end() :]
    return public_members(body, name) if body is not None else ()


def extracting_surface(include: Path, header: str, name: str) -> tuple[str, ...]:
    """A surface's members: one header, or the free functions of several joined by ``+``."""
    if "+" not in header:
        where = include / header
        return extracting(where, name) if where.is_file() else ()
    gathered: list[str] = []
    for one in header.split("+"):
        where = include / one
        if where.is_file():
            gathered.extend(free_functions(where.read_text(errors="replace")))
    return tuple(dict.fromkeys(gathered))


def manifest(include: Path) -> list[dict[str, Any]]:
    """The spec: every surface with the members its header declares."""
    made = []
    for name, header, owner, _ in SURFACES:
        members = extracting_surface(include, header, name)
        made.append({"name": name, "header": header, "owner": owner, "members": list(members)})
    return made


def surfaces(spec: list[dict[str, Any]]) -> list[Surface]:
    """The manifest's entries as :class:`Surface`s."""
    return [
        Surface(each["name"], each["header"], each["owner"], tuple(each["members"]))
        for each in spec
    ]


def snake(name: str) -> str:
    """ROOT's ``RndmArray`` as this project writes its own members: ``rndm_array``."""
    step = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name)
    return step.replace("__", "_").lower()


def stand_in(surface: Surface) -> Any:
    """The Python object this project exposes under the surface's ROOT name, or ``None``."""
    import xrdroot.pyroot as root

    obj: Any = root
    for part in surface.attribute.split("."):
        obj = getattr(obj, part, None)
        if obj is None:
            return None
    return obj


def satisfied(obj: Any, name: str) -> bool:
    """Does ``obj`` answer ROOT's ``name``, spelled as ROOT spells it or as this project does?"""
    return obj is not None and (hasattr(obj, name) or hasattr(obj, snake(name)))


def survey(spec: list[dict[str, Any]]) -> dict[str, list[str]]:
    """Each surface's missing member names, for the surfaces this project has at all."""
    missing: dict[str, list[str]] = {}
    for surface in surfaces(spec):
        obj = stand_in(surface)
        if obj is None:
            missing[surface.attribute] = list(surface.members) or ["(the class itself)"]
            continue
        gone = [name for name in surface.members if not satisfied(obj, name)]
        if gone:
            missing[surface.attribute] = gone
    return missing


def report(spec: list[dict[str, Any]], missing: dict[str, list[str]], top: int) -> str:
    """The survey as a table: each class, how many members it declares, and which are missing."""
    lines = [f"{'declared':>8} {'missing':>8}  class", f"{'--------':>8} {'-------':>8}  -----"]
    rows = []
    for surface in surfaces(spec):
        gone = missing.get(surface.attribute, [])
        rows.append((len(surface.members), len(gone), surface.attribute, gone))
    rows.sort(key=lambda row: (-row[1], row[2]))
    for declared, absent, attribute, gone in rows:
        lines.append(f"{declared:8d} {absent:8d}  {attribute}")
        if gone and top:
            lines.append("          " + " ".join(gone[:top]))
    total = sum(row[1] for row in rows)
    declared = sum(row[0] for row in rows)
    lines.append("")
    lines.append(f"surfaces: {len(rows)}, members declared: {declared}, missing: {total}")
    return "\n".join(lines)


def baseline(missing: dict[str, list[str]]) -> dict[str, list[str]]:
    """What is missing, as the spec a later run may not lose ground against."""
    return {attribute: sorted(gone) for attribute, gone in sorted(missing.items())}


def lost(before: dict[str, list[str]], after: dict[str, list[str]]) -> list[str]:
    """The names that stopped being answered, and the names that went missing since."""
    reasons = []
    for attribute, names in before.items():
        now = set(after.get(attribute, []))
        for name in names:
            if name not in now:
                reasons.append(f"{attribute}.{name}: answered now, so drop it from the baseline")
        for name in after.get(attribute, []):
            if name not in set(names):
                reasons.append(f"{attribute}.{name}: missing and new")
    return reasons


def _spec(args: Any) -> list[dict[str, Any]] | None:
    """The spec to survey: the headers read afresh with ``--include``, else the manifest.

    ``--include`` writes a new manifest, which is what keeps the spec honest as ROOT moves; a
    manifest that is not there at all is said and no survey is made.
    """
    if args.include is not None:
        spec = manifest(args.include)
        known = sum(1 for entry in spec if (args.include / entry["header"]).is_file())
        if known == 0:
            print(f"none of the {len(spec)} headers this survey reads are under {args.include}")
            return None
        args.manifest.write_text(json.dumps(spec, indent=1) + "\n")
        return spec
    if not args.manifest.is_file():
        print(f"{args.manifest} is not there: run this with --include <ROOT>/include first")
        return None
    return json.loads(args.manifest.read_text())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--include", type=Path, help="an installed ROOT's include directory")
    parser.add_argument(
        "--manifest", type=Path, default=Path(__file__).with_name("core_api.json"),
        help="the spec to read, or the file to write with --include",
    )  # fmt: skip
    parser.add_argument("--missing", action="store_true", help="list only the missing names")
    parser.add_argument("--top", type=int, default=12, help="how many names to show per class")
    parser.add_argument("--json", type=Path, help="write the survey here")
    parser.add_argument(
        "--ratchet",
        type=Path,
        help="compare against this baseline: fail when a name stopped being answered",
    )
    args = parser.parse_args(argv)
    spec = _spec(args)
    if spec is None:
        return 2
    missing = survey(spec)
    print(report(spec, missing, 0 if args.missing else args.top))
    now = baseline(missing)
    if args.json is not None:
        args.json.write_text(json.dumps(now, indent=1, sort_keys=True) + "\n")
    if args.ratchet is None:
        return 0
    reasons = lost(json.loads(args.ratchet.read_text()), now)
    if reasons:
        print("\nthe primitive surface lost ground:")
        for why in reasons:
            print(f"  {why}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
