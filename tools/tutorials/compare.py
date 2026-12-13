"""Whether xrdroot's run of a tutorial says and writes what ROOT's did.

Standard output is compared after both sides are normalised: addresses,
dates, times, and the paths of the two runs' directories say nothing about
the tutorial, lines reporting how long something took differ run to run, and
``Processing x.C...`` is the driver's line, not the tutorial's. What is left
is compared line by line, text exactly (runs of blanks as one) and numbers
within a relative tolerance, and the first line that differs is reported.

One difference is not one: a file says which program wrote it - ROOT writes
``"ROOT v6.40.04"`` into an RNTuple's header, and xrdroot writes its own name and
release there - so :class:`Writers` masks that name on both sides, and lets the
header's size move by what the name's length moves it, and nothing else.

Files are compared by kind: ROOT files key by key and value by value with
``xrdroot diff``'s own comparison, in process; images by a similarity score
against a threshold; text files as standard output is; anything else by
checksum.
"""

from __future__ import annotations

import ast
import importlib
import math
import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, NamedTuple, cast

__all__ = [
    "Tolerance",
    "Writers",
    "normalise",
    "first_difference",
    "compare_streams",
    "compare_root_files",
    "image_similarity",
    "strict_comparer",
    "compare_files",
    "ImageScore",
]


@dataclass(frozen=True)
class Tolerance:
    """How near two numbers are to be equal, and how near two images."""

    rtol: float = 1e-6
    atol: float = 1e-12
    last_digit_rtol: float = 1e-5
    edm_rtol: float = 1e-2
    image_threshold: float = 0.95


#: What a writer name becomes before lines are compared.
WRITER_PLACEHOLDER = "<writer>"


@dataclass(frozen=True)
class Writers:
    """What each side calls the program that wrote a file, where a file records it.

    An RNTuple header says which program wrote the RNTuple - ROOT writes
    ``"ROOT v6.40.04"`` there, and xrdroot writes ``"xrdroot 0.1.0"`` - so the two
    runs' files name different programs, as they should. Only that name may differ:
    the string itself, and the header's size, which counts the name's bytes.
    """

    ours: str
    theirs: str

    @property
    def shift(self) -> int:
        """How many bytes longer ROOT's name is than xrdroot's, for one mention of it."""
        return len(self.theirs) - len(self.ours)

    def mask(self, line: str) -> str:
        """``line`` with either program's name replaced by one placeholder."""
        for name in sorted((self.theirs, self.ours), key=len, reverse=True):
            line = line.replace(name, WRITER_PLACEHOLDER)
        return line


#: Rewrites applied to every line before comparison, in order.
REWRITES = [
    (re.compile(r"\x1b\[[0-9;]*[A-Za-z]"), ""),
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "0x<addr>"),
    # An address a macro printed straight after its own text, ``"ctor X" << this``: no word
    # boundary goes before it, so the rule above passes it by. Only a pointer's width of digits
    # is one - eight and more - so a short hex number glued to a word stays compared.
    (re.compile(r"(?<=[A-Za-z_])0x[0-9a-fA-F]{8,}\b"), "0x<addr>"),
    # Where the object a member points at is, as ``TTree::Show`` prints it: no ``0x`` at all.
    (re.compile(r"(?<=\*\))[0-9a-fA-F]{8,}\b"), "0x<addr>"),
    (re.compile(r"\b\d{4}-\d{2}-\d{2}([ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?)?\b"), "<date>"),
    (
        re.compile(r"\b(Mon|Tue|Wed|Thu|Fri|Sat|Sun) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|"
                   r"Nov|Dec) +\d+ \d{2}:\d{2}:\d{2} \d{4}\b"),
        "<date>",
    ),
    # The day a run was made, in Pythia's banner. Only there: a date any other program prints in
    # these words may be what it worked out.
    (re.compile(r"\bNow is \d{2} [A-Z][a-z]{2} \d{4} at\b"), "Now is <date> at"),
    (re.compile(r"\b\d{1,2}:\d{2}:\d{2}\b"), "<time>"),
    # TStopwatch's times as the fitting tutorials print them: "RT=  0.902 s, Cpu=  0.460 s".
    (re.compile(r"\bRT= *\d+\.\d+ s, Cpu= *\d+\.\d+ s\b"), "RT=<time>, Cpu=<time>"),
    # An RNTuple reader's metrics, "name|unit|description|value": the times its reads took
    # and the bandwidths worked out from them, which ROOT's own two runs never share.
    (re.compile(r"^(\S+\|(?:ns|MB/s)\|[^|]*\|)\S+$"), r"\1<time>"),
    # A benchmark's speed, worked out from how long it took: "*  ROOTMARKS =3334.5   *".
    (re.compile(r"\bROOTMARKS *= *\d+(\.\d+)?"), "ROOTMARKS = <speed>"),
    (re.compile(r"(/private)?/(var/folders|tmp)/\S*?tutorial-[^/\s]+"), "<workdir>"),
    # TTree::Print's compressed sizes: zlib builds (ROOT's ARM-tuned one among them) pack the
    # same bytes differently. The uncompressed "Total" beside them stays exact.
    (re.compile(r"\bFile +Size *= *\d+"), "File Size = <compressed>"),
    (re.compile(r"\b(Tree compression factor|Compression) *= *\d+\.\d+"), r"\1 = <ratio>"),
    # The process a file's references are of, named in its list of keys by an identifier made
    # new for every process: "KEY: TProcessID ProcessID0;1 75ffc25d-f325-11f1-aaf9-1b01a8c0beef".
    (re.compile(r"(\bTProcessID\s+ProcessID\d+;\d+\s+)[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}\b"),
     r"\1<uuid>"),
    # The computer ROOT was built on (TSystem::GetBuildNode), which TMVA writes into the weights
    # and the class it makes of a method: "uname -a" of whoever packaged the ROOT being compared.
    (re.compile(r'(<Info name="Host" value=")[^"]*"'), r'\1<build host>"'),
    (re.compile(r"^(\W*Host +: ).+$"), r"\1<build host>"),
    # How long TMVA took to train the method, which it writes there too.
    (re.compile(r'(<Info name="TrainingTime" value=")[^"]*"'), r'\1<time>"'),
    (re.compile(r"[ \t]+"), " "),
    # How long a step took, as mathcoreVectorIO.C and mathmoreIntegration.C print it: "Time for
    # new Vector 0.185266 0.17", "Time using TF1::Integral : 0.209013".
    (re.compile(r"(\bTime (?:for|using) \S.*?)(?: \d+(?:\.\d+)?(?:e[-+]\d+)?){1,2} ?$"),
     r"\1 <time>"),
    # How long TMVA searched for RuleFit's path: "Best path found with tau = 0.0800 after 0.7 sec".
    (re.compile(r"(\bafter) \d+(?:\.\d+)?(?:e[-+]\d+)? sec ?$"), r"\1 <time> sec"),
    # An epoch of TMVA's deep networks: its two errors, then the seconds it took, the seconds its
    # loss took and the events trained on in a second, then the epochs since the best of them.
    (re.compile(r"^( ?: \d+ \|(?: \S+){2})(?: \S+){3}( \d+) ?$"), r"\1 <time> <time> <rate>\2"),
]  # fmt: skip

#: Lines that are about the run rather than the tutorial, dropped from both sides.
DROPPED = re.compile(
    r"(?i)^\s*(processing .*\.\.\.$|info in <tunixsystem::aclic|.*\b(real|cpu|cp) ?time\b"
    r"|.*\belapsed\b|.*\btook \d|.*\bruntime\b.*\d)"
)

#: A tutorial's execution duration on the line after its benchmark announcement.
SPLIT_TIMING = re.compile(
    r"(?im)(\bwas performed in[ \t]*:[ \t]*\r?\n[ \t]*)"
    r"\d+(?:\.\d+)?(?:[eE][-+]?\d+)?(?=[ \t]+seconds\.[ \t]*$)"
)

#: A number: integer, decimal or scientific, NaN or infinity.
NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?|nan|inf)")


def normalise(
    text: str,
    paths: Mapping[str, str] = (),  # type: ignore[assignment]
    writers: Writers | None = None,
) -> list[str]:
    """The lines worth comparing: rewritten, stripped, the run's own lines dropped.

    ``paths`` maps directories that differ between runs (the working directory,
    the tutorials) to the placeholder each becomes. ``writers`` names the program
    each side says wrote its files, so that a line naming it compares equal.
    """
    lines = []
    for line in SPLIT_TIMING.sub(r"\1<time>", text).splitlines():
        for path, placeholder in sorted(dict(paths).items(), key=lambda item: -len(item[0])):
            if path:
                line = line.replace(path, placeholder)
        if writers is not None:
            line = writers.mask(line)
        for pattern, replacement in REWRITES:
            line = pattern.sub(replacement, line)
        line = line.strip()
        if line and not DROPPED.match(line):
            lines.append(line)
    return lines


def _close(one: str, two: str, tolerance: Tolerance) -> bool:
    try:
        a, b = float(one), float(two)
    except ValueError:
        return one == two
    if math.isnan(a) or math.isnan(b):
        return math.isnan(a) and math.isnan(b)
    if math.isclose(a, b, rel_tol=tolerance.rtol, abs_tol=tolerance.atol):
        return True
    return _last_digit(one, two, a, b, tolerance.last_digit_rtol)


def _last_digit(one: str, two: str, a: float, b: float, rtol: float) -> bool:
    """One unit apart in the last digit both print, and no further apart than ``rtol``.

    Decimals only: an integer is a count and stays exact. This is the rounding a
    different libm or fused multiply-add leaves in a printed fit result, as between
    ROOT on Linux x86-64 and on macOS ARM64.
    """
    if not (_decimal(one) and _decimal(two)):
        return False
    unit = max(_last_unit(one), _last_unit(two))
    return abs(a - b) <= unit * (1 + 1e-9) and math.isclose(a, b, rel_tol=rtol)


def _decimal(text: str) -> bool:
    return "." in text or "e" in text.lower()


def _last_unit(text: str) -> float:
    """The value of one unit in the last digit ``text`` prints: 0.001 for ``1.234``."""
    mantissa, _, exponent = text.lower().partition("e")
    places = len(mantissa.partition(".")[2])
    return 10.0 ** (int(exponent or 0) - places)


#: Minuit's estimated distance to the minimum, a convergence measure rather than a result:
#: rounding in the last gradient step moves it by far more than the fitted values move.
EDM_LABEL = re.compile(r"(?i)(\bedm|estimated distance to minimum)\s*[=:]\s*$")


def same_line(one: str, two: str, tolerance: Tolerance, shift: int = 0) -> bool:
    """Equal text between the numbers, and numbers equal within the tolerance.

    ``shift`` is how many bytes longer ROOT's name for the program that wrote a file
    is than xrdroot's: the one number that name moves - the header's size - may be
    that far out on either side, as :func:`_a_writer_apart` reads it.
    """
    if one == two:
        return True
    if NUMBER.split(one) != NUMBER.split(two):
        return False
    first, second = list(NUMBER.finditer(one)), NUMBER.findall(two)
    return len(first) == len(second) and all(
        _close_at(one, a, b, tolerance, shift) for a, b in zip(first, second, strict=False)
    )


def _close_at(line: str, found: re.Match[str], other: str, tolerance: Tolerance,
              shift: int = 0) -> bool:  # fmt: skip
    if EDM_LABEL.search(line[: found.start()]):
        loose = Tolerance(tolerance.edm_rtol, tolerance.atol, tolerance.edm_rtol)
        return _close(found.group(), other, loose)
    return _close(found.group(), other, tolerance) or _a_writer_apart(line, found, other, shift)


#: The label on the one number a writer's name moves: the size of the block that holds it.
#: Only an RNTuple header says which program wrote the file, so only its size moves.
WRITER_SIZED = re.compile(r"(?i)\bheader\b[^:=]*[:=]\s*$")


def _a_writer_apart(line: str, found: re.Match[str], other: str, shift: int) -> bool:
    """A header's size, moved by no more than the writer's name inside it can move it.

    ROOT's header says ``"ROOT v6.40.04"`` wrote the file and xrdroot's says
    ``"xrdroot 0.1.0"``, so the two blocks hold names of different lengths and
    measure differently: a byte per byte of name, and, the block being compressed,
    up to that again. No other number counts those bytes - a footer holds no name,
    and a count of fields, entries or columns is about the data - so no other number
    may move, and a line whose header size is further out is still a difference.
    """
    if not shift or not (found.group().isdigit() and other.isdigit()):
        return False
    if not WRITER_SIZED.search(line[: found.start()]):
        return False
    return abs(int(found.group()) - int(other)) <= 2 * abs(shift)


def first_difference(
    expected: Sequence[str], actual: Sequence[str], tolerance: Tolerance, shift: int = 0
) -> str | None:
    """The first line that differs, said with its number and both sides; None if none.

    ``shift`` is what a writer name's length moves a size by, as :func:`same_line`
    reads it.
    """
    for number, (one, two) in enumerate(zip(expected, actual, strict=False), start=1):
        if not same_line(one, two, tolerance, shift):
            return f"line {number}: ROOT {one!r}, xrdroot {two!r}"
    if len(expected) != len(actual):
        shorter = min(len(expected), len(actual))
        side, extra = ("ROOT", expected) if len(expected) > shorter else ("xrdroot", actual)
        return (
            f"line {shorter + 1}: only {side} goes on, with {extra[shorter]!r} "
            f"({len(expected)} lines and {len(actual)})"
        )
    return None


#: RooFit's lists of the variables a plot integrates, projects or averages over, in a set's order.
PLOTTED_OVER = re.compile(
    r"(\) (?:plot on \S+ (?:integrates over|projects|averages using data) variables"
    r"|only the following components of the projection data will be used:) \()([^)]*)\)"
)


def _sorted_sets(line: str) -> str:
    """A plot's integrated and projected variables by name, whatever order the set had.

    A PyROOT script's ``{dt, mixState, tagFlav}`` is a Python set, which
    orders ROOT's proxies by their addresses: ROOT itself lists the
    variables in a different order from one run to the next. A C++ macro's
    order is fixed, and is compared as it is.
    """
    return PLOTTED_OVER.sub(lambda m: m[1] + ",".join(sorted(m[2].split(","))) + ")", line)


def compare_streams(
    expected: str,
    actual: str,
    paths: tuple[Mapping[str, str], Mapping[str, str]],
    tolerance: Tolerance,
    python: bool = False,
    writers: Writers | None = None,
) -> str | None:
    """The first difference between two runs' output, each normalised by its own paths.

    ``python`` says the runs were a PyROOT script's, whose sets have no order;
    ``writers`` names the program each side says wrote its files, which only a
    line that prints that name, or a size its length moves, may differ by.
    """
    if ELIDED.search(expected) or ELIDED.search(actual):
        return _clipped_difference((expected, actual), paths, tolerance, python, writers)
    return first_difference(_lines(expected, paths[0], python, writers),
                            _lines(actual, paths[1], python, writers),
                            tolerance, writers.shift if writers else 0)  # fmt: skip


#: What a run keeps of a long stream in place of its middle (``runner``'s clipping).
ELIDED = re.compile(r"\n\[\.\.\. \d+ characters elided \.\.\.\]\n")


def _lines(text: str, paths: Mapping[str, str], python: bool,
           writers: Writers | None = None) -> list[str]:  # fmt: skip
    lines = normalise(text, paths, writers)
    return [_sorted_sets(line) for line in lines] if python else lines


def _kept(text: str, paths: Mapping[str, str], python: bool,
          writers: Writers | None = None) -> tuple[list[str], list[str]]:  # fmt: skip
    """The whole lines a stream kept at its start and at its end: a clipped one's head without
    the line it was cut in, and its tail likewise; all of one that was not clipped, twice."""
    parts = ELIDED.split(text, maxsplit=1)
    if len(parts) == 1:
        lines = _lines(text, paths, python, writers)
        return lines, lines
    return (_lines(parts[0], paths, python, writers)[:-1],
            _lines(parts[1], paths, python, writers)[1:])  # fmt: skip


def _clipped_difference(texts: tuple[str, str], paths: tuple[Mapping[str, str], Mapping[str, str]],
                        tolerance: Tolerance, python: bool,
                        writers: Writers | None = None) -> str | None:  # fmt: skip
    """Streams one of which was clipped, compared on what both kept of their starts and ends.

    Two runs' streams are clipped at the same length, not at the same line -
    ROOT's has the driver's ``Processing`` line, for one - so only the lines
    both kept whole are compared: the heads' first, the tails' last.
    """
    pairs = zip(texts, paths, strict=False)
    (head_one, tail_one), (head_two, tail_two) = (_kept(text, where, python, writers)
                                                  for text, where in pairs)  # fmt: skip
    shift = writers.shift if writers is not None else 0
    size = min(len(head_one), len(head_two))
    found = first_difference(head_one[:size], head_two[:size], tolerance, shift)
    if found is not None:
        return found
    size = min(len(tail_one), len(tail_two))
    found = first_difference(tail_one[len(tail_one) - size:], tail_two[len(tail_two) - size:],
                             tolerance, shift)  # fmt: skip
    return None if found is None else f"in the last {size} lines kept, {found}"


# --- ROOT files ------------------------------------------------------------


def compare_root_files(expected: Path, actual: Path, tolerance: Tolerance) -> list[str]:
    """Every difference ``xrdroot diff`` finds between ROOT's file and xrdroot's."""
    try:
        from xrdroot import open_root
        from xrdroot.cli.diff import Tolerance as DiffTolerance
        from xrdroot.cli.diff import compare
    except ImportError as why:
        return [f"cannot compare ROOT files: {why}"]
    names = DiffTolerance(tolerance.atol, tolerance.rtol, "ROOT's", "xrdroot's")
    try:
        with open_root(str(expected)) as one, open_root(str(actual)) as two:
            return list(compare(one, two, names))
    except Exception as why:  # a reader failing is itself the finding
        return [f"cannot read: {type(why).__name__}: {why}"]


# --- images ----------------------------------------------------------------


class ImageScore(NamedTuple):
    """How alike two pictures are, from 0 to 1, and how that was measured."""

    score: float
    method: str
    note: str = ""


#: The graphics layer's comparison, which is the only judge of a picture there is.
COMPARER = "xrdroot.pyroot.graphics.compare_images"


def strict_comparer() -> Callable[..., Any]:
    """:data:`COMPARER`, or a refusal to judge any picture at all where it cannot be had.

    There is no stand-in. A gentler score passes pictures this one fails - one tutorial's
    was 0.99 by blocks of grey and 0.93 by this - and a run that quietly used it would
    record as passing what is not. A run asks for this before its first tutorial.
    """
    module, _, name = COMPARER.rpartition(".")
    try:
        found = getattr(importlib.import_module(module), name)
    except Exception as why:
        raise ValueError(
            f"Pictures cannot be compared, so nothing was judged: {COMPARER} could not be "
            f"loaded into the harness's own Python ({type(why).__name__}: {why}). Run the "
            f"harness with an xrdroot and engines that import, and that nobody is editing."
        ) from why
    return cast("Callable[..., Any]", found)


def _grey(path: Path) -> Any:
    import numpy as np
    from matplotlib import image

    pixels = np.asarray(image.imread(str(path)), dtype=float)
    if pixels.max(initial=0.0) > 1.0:
        pixels = pixels / 255.0
    if pixels.ndim == 3:
        pixels = pixels[..., :3].mean(axis=2)
    return pixels


def _size_note(expected: Path, actual: Path) -> str:
    """What to say about two pictures' sizes: nothing when they are the same."""
    one, two = _grey(expected), _grey(actual)
    return "" if one.shape == two.shape else f"sizes {one.shape[::-1]} and {two.shape[::-1]}"


def image_similarity(expected: Path, actual: Path) -> ImageScore:
    """The graphics layer's comparison, by :func:`strict_comparer`.

    Both pictures are decoded here first, so that a picture that is not one,
    or two of different sizes, is said - the graphics layer's score resizes
    silently, and a canvas saved at the wrong size is a difference worth
    reporting in its own right.
    """
    comparer = strict_comparer()
    try:
        note = _size_note(expected, actual)
    except Exception as why:
        return ImageScore(0.0, COMPARER, f"cannot decode: {why}")
    try:
        found = comparer(str(expected), str(actual))
    except Exception as why:
        return ImageScore(0.0, COMPARER, f"failed: {why}")
    score = found[0] if isinstance(found, tuple) else getattr(found, "score", found)
    return ImageScore(round(float(score), 4), COMPARER, note)


# --- every output ----------------------------------------------------------

#: The extensions compared as pictures.
IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tiff"}
#: The extensions compared as text, like standard output.
TEXT = {".txt", ".csv", ".dat", ".json", ".xml", ".tex", ".C", ".cxx", ".py", ".log", ".out",
        ".html", ".svg", ".eps", ".ps", ".md", ".h"}  # fmt: skip
#: Vector pictures, whose text holds creation dates and object addresses: only there, or not.
PRESENCE_ONLY = {".pdf", ".svg", ".eps", ".ps"}
#: Text whose lines come in an order the objects' addresses set - RooFit's ``graphVizTree``
#: keeps a graph's edges in a set of pointer pairs - compared as the same lines in any order.
UNORDERED = {".dot"}


class FileComparison(NamedTuple):
    """One output compared: its name, the kind of comparison, what differed, and any score
    with what gave it."""

    name: str
    kind: str
    differences: list[str]
    score: float | None = None
    method: str = ""


def _text_file(expected: Path, actual: Path, tolerance: Tolerance,
               writers: Writers | None = None) -> list[str]:  # fmt: skip
    read = [path.read_text(encoding="utf-8", errors="replace") for path in (expected, actual)]
    shift = writers.shift if writers is not None else 0
    found = first_difference(normalise(read[0], (), writers), normalise(read[1], (), writers),
                             tolerance, shift)  # fmt: skip
    return [] if found is None else [found]


def _kind(name: str) -> str:
    suffix = PurePosixPath(name).suffix
    if suffix == ".root":
        return "root"
    if suffix.lower() in IMAGES:
        return "image"
    if suffix in PRESENCE_ONLY:
        return "presence"
    if suffix in UNORDERED:
        return "unordered"
    return "text" if suffix in TEXT else "bytes"


def _is_root(path: Path) -> bool:
    """Whether a file is a ROOT file by what it begins with, whatever it is called: its dates
    and its UUID are each run's own, so two that hold the same are never the same bytes."""
    with path.open("rb") as stream:
        return stream.read(4) == b"root"


def compare_file(
    name: str,
    expected: Path,
    actual: Path,
    sums: tuple[str, str],
    tolerance: Tolerance,
    paths: PathMasks = ({}, {}),
    writers: Writers | None = None,
) -> FileComparison:
    """One output both runs made, compared the way its kind is.

    ``writers`` is what each run says wrote a file, as :func:`compare_streams` takes it.
    """
    kind = _kind(name)
    if sums[0] == sums[1] or kind == "presence":
        return FileComparison(name, kind, [])
    if not (expected.is_file() and actual.is_file()):
        return FileComparison(name, kind, [f"{name}: too large to keep, and checksums differ"])
    if kind == "bytes" and _is_root(expected) and _is_root(actual):
        kind = "root"
    if kind == "root":
        return _root_file(name, expected, actual, tolerance, writers, paths)
    return _BY_KIND[kind](name, expected, actual, tolerance, writers)


def _root_file(
    name: str,
    expected: Path,
    actual: Path,
    tolerance: Tolerance,
    writers: Writers | None = None,
    paths: PathMasks = ({}, {}),
) -> FileComparison:
    found = [
        line
        for line in compare_root_files(expected, actual, tolerance)
        if not same_once_masked(line, paths)
    ]
    return FileComparison(name, "root", [f"{name}: {line}" for line in found[:20]])


#: Each run's directories and what they are masked as: ROOT's run's, then xrdroot's.
PathMasks = tuple[Mapping[str, str], Mapping[str, str]]

#: A string ``xrdroot diff`` says differs: where, then the two values as Python writes them.
_STRING = r"'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\""
_TWO_STRINGS = re.compile(rf"(?P<where>.*?): (?P<one>{_STRING}) and (?P<two>{_STRING})")


def masked(text: str, paths: Mapping[str, str]) -> str:
    """``text`` with each run's directories written as what they are, the longest first."""
    for path, placeholder in sorted(paths.items(), key=lambda item: -len(item[0])):
        text = text.replace(path, placeholder)
    return text


def same_once_masked(line: str, paths: PathMasks) -> bool:
    """Whether a difference is only two runs' directories: a string a file holds that names
    a path under each run's own tutorials or working directory - ``importCode.C`` titles
    every file it stores with its full path - and is the same once each is masked."""
    found = _TWO_STRINGS.fullmatch(line)
    if found is None:
        return False
    one, two = (ast.literal_eval(found[part]) for part in ("one", "two"))
    return bool(paths[0] or paths[1]) and masked(one, paths[0]) == masked(two, paths[1])


def _image(name: str, expected: Path, actual: Path, tolerance: Tolerance,
           writers: Writers | None = None) -> FileComparison:  # fmt: skip
    score = image_similarity(expected, actual)
    low = score.score < tolerance.image_threshold
    said = f"{name}: similarity {score.score} < {tolerance.image_threshold}"
    note = f" ({score.note})" if score.note else ""
    return FileComparison(name, "image", [said + note] if low else [], score.score,
                          score.method)  # fmt: skip


def _text(name: str, expected: Path, actual: Path, tolerance: Tolerance,
          writers: Writers | None = None) -> FileComparison:  # fmt: skip
    found = _text_file(expected, actual, tolerance, writers)
    return FileComparison(name, "text", [f"{name}: {line}" for line in found])


def _unordered(name: str, expected: Path, actual: Path, tolerance: Tolerance,
               writers: Writers | None = None) -> FileComparison:  # fmt: skip
    read = [path.read_text(encoding="utf-8", errors="replace") for path in (expected, actual)]
    shift = writers.shift if writers is not None else 0
    found = first_difference(sorted(normalise(read[0], (), writers)),
                             sorted(normalise(read[1], (), writers)), tolerance, shift)  # fmt: skip
    return FileComparison(name, "unordered", [] if found is None else [f"{name}: {found}"])


def _bytes(name: str, expected: Path, actual: Path, tolerance: Tolerance,
           writers: Writers | None = None) -> FileComparison:  # fmt: skip
    return FileComparison(name, "bytes", [f"{name}: contents differ"])


#: How each kind of output with differing checksums is compared.
_BY_KIND: dict[str, Callable[[str, Path, Path, Tolerance, Writers | None], FileComparison]] = {
    "root": _root_file,
    "image": _image,
    "text": _text,
    "unordered": _unordered,
    "bytes": _bytes,
}


def compare_files(
    expected: Mapping[str, str],
    actual: Mapping[str, str],
    dirs: tuple[Path, Path],
    tolerance: Tolerance,
    paths: PathMasks = ({}, {}),
    writers: Writers | None = None,
) -> Iterator[FileComparison]:
    """Every output ROOT made, compared with xrdroot's; one ROOT made and it did not, said."""
    for name in sorted(expected):
        if name not in actual:
            yield FileComparison(name, _kind(name), [f"{name}: ROOT wrote it, xrdroot did not"])
            continue
        sums = (expected[name], actual[name])
        yield compare_file(name, dirs[0] / name, dirs[1] / name, sums, tolerance, paths, writers)


def extra_files(expected: Iterable[str], actual: Iterable[str]) -> list[str]:
    """What xrdroot wrote that ROOT did not - noted, not held against it."""
    mine = set(expected)
    return sorted(name for name in actual if name not in mine)
