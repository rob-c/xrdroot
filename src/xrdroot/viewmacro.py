"""A tree viewer session written as the ROOT macro that replays it.

The viewer is where a selection is found; this is how it is kept. The macro re-applies
the enabled cuts as a cut flow, saves the entries that pass, and redoes every recorded
plot, peak fit, side-band study and subtraction under the selection and binning it was
made with. It is plain C++ that real ROOT and ``xrdroot run`` both execute, so the
analysis never depends on the viewer to get its numbers back.

The macro's layout is section 4 of
``docs/architecture/the-tree-viewer-is-the-analysis-workbench.md``.
"""

from __future__ import annotations

import itertools
import pathlib
from typing import Any

from .cutflow import _identifier
from .errors import UnsupportedFeatureError
from .viewsession import (
    MarkedShape,
    PeakStep,
    PlotStep,
    SaveStep,
    Session,
    SidebandStep,
    SplineStep,
    SubtractStep,
    SurfaceStep,
    refuse_to_write_over,
)

__all__ = ["macro_text", "write_macro"]

#: The tree the cut flow lands in, as ``cutflow.write_c`` names it.
CUT_RESULTS = "cut_results"

#: What the macro calls itself in ROOT's own diagnostics.
_TAG = "viewmacro"

#: The names a macro's entry function cannot take: C++'s keywords, and the standard
#: library's names that Cling's ``using namespace std`` makes ambiguous with a function of
#: the same name. ROOT refuses ``export.C`` and ``variant.C`` for exactly these reasons.
RESERVED = frozenset(
    "alignas alignof and and_eq asm auto bitand bitor bool break case catch char char8_t "
    "char16_t char32_t class compl concept const consteval constexpr constinit const_cast "
    "continue co_await co_return co_yield decltype default delete do double dynamic_cast "
    "else enum explicit export extern false float for friend goto if inline int long "
    "mutable namespace new noexcept not not_eq nullptr operator or or_eq private protected "
    "public register reinterpret_cast requires return short signed sizeof static "
    "static_assert static_cast struct switch template this thread_local throw true try "
    "typedef typeid typename union unsigned using virtual void volatile wchar_t while xor "
    "xor_eq any array bitset deque function list map optional pair queue set stack string "
    "tuple variant vector".split()
)

#: A region of one axis, ``(low, high)`` - the shape ``viewsession`` records one in.
Region = tuple[float, float]

#: The kind of shape that is a graphical cut and not a formula: ROOT's own ``TCutG``, by name.
_POLYGON = "polygon"


# -- the pieces of C++ text every emitter shares -------------------------------------------


def _c(text: str) -> str:
    """``text`` as the inside of a C string literal.

    A cut name or an expression is written by a person and may hold anything, so the
    backslash is escaped before the quote that escapes it, or a name ending in one
    would eat the closing quote and the macro would not compile.
    """
    escaped = text.replace("\\", "\\\\").replace('"', '\\"')
    return escaped.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def _literal(text: str) -> str:
    """``text`` as a C string literal, quotes and all."""
    return f'"{_c(text)}"'


def _number(value: float) -> str:
    """``value`` as C++ reads it: the shortest text that round-trips the double, so a
    binning reaches the macro exactly as the viewer used it."""
    return repr(float(value))


def _named(prefix: str, index: int, expression: str) -> str:
    """The name a booked object gets: its kind, the step's index, and the expression with
    everything that is not an ASCII letter or digit flattened to an underscore.

    A histogram's name is a C++ identifier and an expression is not, so the Greek letter a
    mass may be written with becomes an underscore rather than a name Cling refuses.
    """
    flattened = "".join(
        letter if letter.isalnum() and letter.isascii() else "_" for letter in expression
    )
    return f"{prefix}{index}_{flattened}"


def _joined(parts: list[str]) -> str:
    """The parts of a selection as one expression, as ``viewsession.join`` joins them:
    empty parts dropped, several each parenthesised and combined with ``&&``.

    Nothing left is ``"1"``, which every ROOT entry point accepts, so the macro never
    embeds an empty selection where ``CopyTree`` and ``GetEntries`` would read nothing.
    """
    kept = [part for part in parts if part]
    if not kept:
        return "1"
    return " && ".join(f"({part})" for part in kept)


def _enabled(session: Session) -> list[tuple[str, str]]:
    """The cuts that are switched on, in the order kept: what the flow applies.

    A session remembers the cuts a user switched off, and the macro replays the flow as
    it stood when the export was made, not as the list reads afterwards.
    """
    return [(cut.name, cut.expression) for cut in session.cuts if cut.enabled]


def _in_window(expression: str, window: Region) -> str:
    """The test that an entry's ``expression`` is in the signal window."""
    low, high = window
    return f"({expression} >= {_number(low)} && {expression} < {_number(high)})"


def _in_sidebands(
    expression: str, window: Region, sidebands: tuple[Region, ...] | None, span: Region
) -> str:
    """The test that an entry's ``expression`` is where the background is fitted.

    Named side bands are the regions themselves; unnamed ones are everything in the span
    outside the window, cut to the span so the entries counted are the entries the
    background's bins were filled from.
    """
    if sidebands is not None:
        return "(" + " || ".join(_in_window(expression, one) for one in sidebands) + ")"
    low, high = span
    below = f"({expression} >= {_number(low)} && {expression} < {_number(window[0])})"
    above = f"({expression} >= {_number(window[1])} && {expression} < {_number(high)})"
    return f"({below} || {above})"


def _side_bin(centre: str, window: Region, sidebands: tuple[Region, ...] | None) -> str:
    """The test that a bin centre is a side bin: outside the window when no side bands
    are named, inside one of them when they are.

    The window's own bins are deliberately not points of the fitted graph, so their
    emptiness can tell the background nothing - the same rule the viewer fitted under.
    """
    if sidebands is not None:
        return " || ".join(_in_window(centre, one) for one in sidebands)
    return f"{centre} < {_number(window[0])} || {centre} >= {_number(window[1])}"


def _draw_line(name: str, expression: str, cut: str, binning: tuple[int, float, float]) -> str:
    """``t->Draw`` of ``expression`` into the named histogram, the binning explicit and the
    selection the step was made under - what ``TTree::Draw`` booked in the viewer."""
    bins, low, high = binning
    spec = f"{expression}>>{name}({int(bins)},{_number(low)},{_number(high)})"
    return f'    t->Draw({_literal(spec)}, {cut}.Data(), "goff");'


def _booked(name: str) -> str:
    """The pointer to the histogram a draw has just booked, as ROOT's own directory holds it."""
    return f"    TH1 *{name} = (TH1 *)gDirectory->Get({_literal(name)});"


# -- the emitters, one per kind of step ----------------------------------------------------


def _header(entry: str, session: Session, output: str) -> list[str]:
    """The macro's opening: its comment, its signature, the input, and the output opened
    before the first object is booked so every later one lands in it."""
    return [
        "// A tree viewer session exported by xrdroot: the cut flow, the entries that pass,",
        f"// and the {len(session.steps)} studies of the session, replayed on the same tree",
        "// under their own selections and their own binning. Plain C++: ROOT's Cling runs it",
        "// and so does `xrdroot run`.",
        f"void {entry}(const char *file = {_literal(session.file)},",
        f"           const char *tree = {_literal(session.tree)},",
        f"           const char *output = {_literal(output)}) {{",
        "    gROOT->SetBatch(1);  // the numbers are the result, not the picture",
        "    TFile input(file);",
        "    TTree *t = (TTree *)input.Get(tree);",
        f'    if (!t) {{ Error("{_TAG}", "no tree %s in %s", tree, file); return; }}',
        '    TFile *out = new TFile(output, "recreate");  // open before anything is booked',
    ]


def _cut_identifier(name: Any) -> str:
    """A shape's label as the name its cut writes and its ``TCutG`` is declared by.

    The rule is the window's own, in ``gui/bench/_shapes.identifier``: a name written by a person
    may hold a space or a dash and neither a selection nor a C++ declaration takes one, so
    everything that is not a letter, a digit or an underscore becomes an underscore. Two copies of
    two lines, because the macro is written by a component the window is built on and cannot ask
    it; the tests hold the two to each other, and a name is not a place to be clever.
    """
    flat = "".join(
        one if one.isascii() and (one.isalnum() or one == "_") else "_" for one in str(name).strip()
    )
    return flat if flat and not flat[0].isdigit() else f"cutg{flat}"


def _polygons(session: Session) -> list[str]:
    """The graphical cuts of the session, built point by point before any selection names one.

    A polygon is ROOT's own ``TCutG``: a name a selection may write, which ROOT keeps among
    ``gROOT``'s specials and reads the polygon out of. Every one the session marked is declared
    here, before the cut flow and before the steps, because either may name it and a name that
    arrives after its selection is a macro that does not compile.
    """
    lines: list[str] = []
    for made in session.shapes.values():
        for one in made:
            if one.kind == _POLYGON:
                lines += _polygon(one)
    return lines


def _polygon(one: MarkedShape) -> list[str]:
    """One polygon as C++: declared, its two variables named, then a point at a time.

    ROOT reads a graphical cut by the two variables the picture is drawn over, so they are named
    before the corners: without them ``TTreeFormula`` reports "Found a TCutG without leaf
    information" and the selection does not compile. The first corner is written again at the end,
    which is how ROOT's own tutorials write a polygon a reader clicked closed; the crossing count
    is the same either way, and this is the spelling a reader will meet in ROOT's examples.
    """
    name = _cut_identifier(one.name)
    corners = list(zip(one.x, one.y, strict=True))
    lines = [
        f"    // {one.name}: the polygon marked on {one.x_expression} and {one.y_expression}.",
        f"    TCutG *{name} = new TCutG({_literal(name)}, {len(corners) + 1});",
        f"    {name}->SetVarX({_literal(one.x_expression)});",
        f"    {name}->SetVarY({_literal(one.y_expression)});",
    ]
    return [
        *lines,
        *(
            f"    {name}->SetPoint({at}, {_number(x)}, {_number(y)});"
            for at, (x, y) in enumerate([*corners, corners[0]])
        ),
    ]


def _cut_flow(cuts: list[tuple[str, str]]) -> list[str]:
    """The flow of the switched-on cuts, cumulatively: each one's name, what it passed and
    what it failed, printed and filled into ``cut_results`` exactly as ``cutflow.write_c``
    fills it."""
    lines = [
        f'    TTree results("{CUT_RESULTS}", "each cut\'s pass and fail, cumulatively");',
        "    char cut[256];",
        "    Long64_t passed = 0, failed = 0;",
        '    results.Branch("cut", cut, "cut/C");',
        '    results.Branch("passed", &passed, "passed/L");',
        '    results.Branch("failed", &failed, "failed/L");',
    ]
    if not cuts:
        return [*lines, "    results.Write();  // no cut is switched on, so the flow is empty"]
    names = ", ".join(_literal(name) for name, _ in cuts)
    expressions = ", ".join(_literal(expression) for _, expression in cuts)
    return [
        *lines,
        f"    const char *names[] = {{{names}}};",
        f"    const char *cuts[] = {{{expressions}}};",
        '    TString so_far = "1";',
        "    Long64_t alive = t->GetEntries();",
        f"    for (int i = 0; i < {len(cuts)}; i++) {{",
        '        so_far += " && ("; so_far += cuts[i]; so_far += ")";',
        "        Long64_t now = t->GetEntries(so_far.Data());",
        '        snprintf(cut, sizeof cut, "%s", names[i]);',
        "        passed = now;",
        "        failed = alive - now;",
        "        results.Fill();",
        '        printf("cut %-20s passed %lld failed %lld\\n", names[i], passed, failed);',
        "        alive = now;",
        "    }",
        "    results.Write();",
    ]


def _pass(cuts: list[tuple[str, str]]) -> list[str]:
    """The pass: the entries every switched-on cut keeps, as a tree of the source's own
    name, so the file a study is repeated on is the file the analysis reads."""
    return [
        f"    TString selection = {_literal(_joined([one for _, one in cuts]))};",
        "    TTree *pass = t->CopyTree(selection.Data());",
        "    pass->SetName(tree);",
        "    pass->Write();",
    ]


def _save(step: SaveStep, index: int) -> list[str]:
    """One saved step: its own selection, its own columns, and - when it saves what failed -
    the negation of the same selection, under ``<tree>_<k>``.

    The columns are narrowed on a copy of the entries rather than on the source tree, because
    ROOT will not compile a selection against a branch that is switched off: the entries are
    copied whole under the selection first, and only the kept columns are copied out of that
    copy - so the file holds the columns the step kept, whatever the cut names.
    """
    selection = _joined([step.cut])
    if step.failed:
        selection = f"!({selection})"
    lines = [f"    TTree *selected{index} = t->CopyTree({_literal(selection)});"]
    source = f"selected{index}"
    if step.columns is not None:
        lines.append(f'    {source}->SetBranchStatus("*", 0);  // only the columns the step kept')
        lines += [
            f"    {source}->SetBranchStatus({_literal(name)}, 1);" for name in step.columns
        ]
        lines.append(f'    TTree *saved{index} = {source}->CopyTree("");')
        source = f"saved{index}"
    lines += [
        f"    char saved_name{index}[512];",
        f'    snprintf(saved_name{index}, sizeof saved_name{index}, "%s_{index}", tree);',
        f"    {source}->SetName(saved_name{index});",
        f"    {source}->Write();",
    ]
    return lines


def _plot(step: PlotStep, index: int) -> list[str]:
    """A plot step: the histogram the gesture booked, drawn under its own selection and its
    own binning, and written.

    A step made in a named chart carries the line ROOT would have drawn it with, as a comment
    beside the booking this macro replays: the booking is what the numbers are read from and
    the comment is what the picture was, so a reader who wants the lego back has the words for
    it without the macro having to guess at a binning ROOT would choose differently.
    """
    name = _named("h", index, step.expression)
    return [
        f"    TString s{index} = {_literal(step.cut)};",
        f"    // step {index}: {step.expression}, {step.bins} bins over "
        f"[{_number(step.low)}, {_number(step.high)})",
        *_chart_line(step, index),
        _draw_line(name, step.expression, f"s{index}", (step.bins, step.low, step.high)),
        _booked(name),
        f"    {name}->Write();",
    ]


def _chart_line(step: PlotStep, index: int) -> list[str]:
    """The draw a step was made by, when it was made in a named chart, as a comment."""
    if not step.chart:
        return []
    return [
        f"    // drawn as: tree->Draw({_literal(step.expression)}, s{index}.Data(), "
        f"{_literal(step.chart)});"
    ]


def _peak_lines(step: PeakStep, index: int, name: str,
                option: str) -> tuple[list[str], str]:
    """The lines that fit the histogram, in the order they run, and the C++ expression the
    answers are read back from.

    A step that recorded where its minimiser started books a named ``TF1`` over the range
    the fit looks at and sets the parameters one at a time (``SetParameters`` takes at most
    eleven), because a fit's answer depends on its start: ROOT's own initialisation of a
    five-parameter sum is not the one the viewer used, so a replay that let ROOT choose
    would find another minimum and stop being a replay. The bounds the workbench kept each
    parameter in are set the same way and for the same reason.

    A step that recorded regions is fitted by a function that rejects the bins between them,
    because ROOT's fit takes one range and a side-band study has two. The function is built
    from ROOT's own formula text for the shape - see :mod:`xrdroot.gui.bench.functions` -
    so that what the macro hands the minimiser is the same curve, written in C++.

    A step with no recorded start is fitted by name over its recorded range, or over the
    whole axis when it recorded none, and its answers are read from ``GetFunction`` after
    the fit - the macro every earlier session was exported as.
    """
    if step.regions is not None:
        return _rejected_lines(step, index, name, option)
    ends = (step.low, step.high) if step.fit_range is None else step.fit_range
    if step.initial is None:
        return [
            *_range_note(step),
            _fit_line(name, _literal(step.model), option, step.fit_range),
            f"    TF1 *f{index} = {name}->GetFunction({_literal(step.model)});",
        ], f"f{index}"
    named = f"pk{index}"
    return [
        *_range_note(step),
        f"    TF1 *{named} = new TF1({_literal(named)}, {_literal(step.model)}, "
        f"{_number(ends[0])}, {_number(ends[1])});",
        *(f"    {named}->SetParameter({at}, {_number(value)});"
          for at, value in enumerate(step.initial)),
        *_limit_lines(step, named),
        _fit_line(name, named, option, ends),
    ], named


def _range_note(step: PeakStep) -> list[str]:
    """A word on a fit made over less than the picture's axis: why the range reads as it does.

    The range is the span the entries occupy, because the bins a rounded axis pads past the
    data hold a handful of entries and describing them is what turned a peak at 5.0 into a mean
    of 3.4. It is written out exactly, since that is what makes the replay the same fit, and a
    reader meeting ``1.0001021768662568`` deserves the reason for it.
    """
    if step.fit_range is None or tuple(step.fit_range) == (step.low, step.high):
        return []
    low, high = (f"{one:.6g}" for one in step.fit_range)
    return [
        f"    // Where the fit is made is {low} to {high}: the span the entries themselves",
        "    // occupy, because the bins a rounded axis pads past them hold a handful of entries",
        "    // and those are not the fit's business. The range is exact so that ROOT finds",
        "    // the same minimum the viewer did.",
    ]


def _limit_lines(step: PeakStep | SurfaceStep, named: str) -> list[str]:
    """``SetParLimits`` for every parameter the workbench kept inside a bound."""
    if step.limits is None:
        return []
    return [
        f"    {named}->SetParLimits({at}, {_number(pair[0])}, {_number(pair[1])});"
        for at, pair in enumerate(step.limits)
        if pair is not None
    ]


def _rejected_lines(step: PeakStep, index: int, name: str,
                    option: str) -> tuple[list[str], str]:
    """A fit made to the bins inside several regions: the gaps are rejected, not fitted.

    ROOT's ``TF1::RejectPoint`` is how a fitted function tells the minimiser that a point is
    not its business, so the macro writes a plain C++ function that rejects every bin outside
    the regions and otherwise returns the shape. The fit is then an ordinary ``Fit`` of that
    function over the whole span, and the bins between the regions take no part in it - which
    is what a side-band study is, and what ROOT's one range cannot say.
    """
    named = f"pk{index}"
    ends = (step.low, step.high) if step.fit_range is None else step.fit_range
    found = f"fit{index}"
    return [
        *_range_note(step),
        f"    TF1 *{named} = new TF1({_literal(named)}, reject{index}, "
        f"{_number(ends[0])}, {_number(ends[1])}, {len(step.parameters)});",
        *(f"    {named}->SetParameter({at}, {_number(value)});"
          for at, value in enumerate(step.initial or ())),
        *_limit_lines(step, named),
        f"    TFitResultPtr {found} = " + _fit_line(name, named, "S " + option, ends).lstrip(),
        *_gap_lines(step, index, named, found),
    ], named


def _gap_lines(step: PeakStep, index: int, named: str, found: str) -> list[str]:
    """The side-band estimate of every gap between the regions, printed as the card shows it.

    The background is the fitted function's integral over the gap in counts, and its error is
    ``TF1::IntegralError`` - ROOT's own propagation of the covariance the fit found through the
    integral's gradient, which is exactly what the result card's ``+- 59`` is. The signal's error
    is that and the observed count's Poisson error in quadrature, because the two are
    independent and what is shown is their difference.
    """
    width = f"width{index}"
    shape, cov = f"shape{index}", f"cov{index}"
    lines = [
        f"    double {width} = ({_number(step.high)} - {_number(step.low)}) / {int(step.bins)};",
        "    // The same function without the rejection, so that it can be asked what lies between",
        "    // the regions: a function that rejects a point has nothing to say about it.",
        f"    TF1 *{shape} = new TF1({_literal(shape)}, {_literal(step.model)}, "
        f"{_number(step.low)}, {_number(step.high)});",
        f"    {shape}->SetParameters({named}->GetParameters());",
        f"    TMatrixDSym {cov} = {found}->GetCovarianceMatrix();",
    ]
    regions = step.regions or ()
    for at, (one, two) in enumerate(itertools.pairwise(regions)):
        if one[1] >= two[0]:
            continue
        low, high = _number(one[1]), _number(two[0])
        seen, back = f"observed{index}_{at}", f"background{index}_{at}"
        error, spread = f"error{index}_{at}", f"spread{index}_{at}"
        inside = _joined([step.cut, _in_window(step.expression, (one[1], two[0]))])
        lines += [
            f"    // Between {low} and {high}: what the gap holds, what the background fitted to",
            "    // the regions says is in it, and what is left of it.",
            f"    double {seen} = (double)t->GetEntries({_literal(inside)});",
            f"    double {back} = {shape}->Integral({low}, {high}) / {width};",
            f"    double {error} = integral_error({shape}, {low}, {high}, {cov}) / {width};",
            f"    double {spread} = TMath::Sqrt({error} * {error} + {seen});",
            f"    printf(\"between %.6g and %.6g: observed %.0f background %.4g +- %.4g "
            f"signal %.4g +- %.4g\\n\", {low}, {high}, {seen}, {back}, {error}, "
            f"{seen} - {back}, {spread});",
        ]
    return lines


def _rejecting(session: Session) -> list[str]:
    """The C++ functions a regions fit rejects the gaps with, written before the entry function.

    One per step, named after the step's own number, so that a macro replaying three studies is
    read with the three functions above it and the three fits below. The error on a fitted
    function's integral is written once, above them, because a side-band estimate's ``+- 59`` is
    that error and every step that has a gap needs it.
    """
    lines: list[str] = []
    for index, step in enumerate(session.steps):
        if isinstance(step, PeakStep) and step.regions is not None:
            lines += _rejecting_one(step, index)
    if not lines:
        return []
    return [*_INTEGRAL_ERROR, *lines]


#: The one helper a macro with a gap between two regions needs: the error on a fitted
#: function's integral, which is what the result card shows after the background.
#:
#: ROOT has ``TF1::IntegralError`` for exactly this and it answers nonsense on a closed form -
#: measured at 9.7e24 for an error of 59 - so the propagation is written out: how the integral
#: moves as each parameter moves, times the covariance the fit found.
_INTEGRAL_ERROR = [
    "// The error on a fitted function's integral between two ends: what the integral does as",
    "// each parameter moves, times the covariance the fit found. It is what a result card's",
    "// \"+- 59\" is, and it is written out here because TF1::IntegralError is not to be trusted.",
    "double integral_error(TF1 *f, double low, double high, const TMatrixDSym &cov) {",
    "    const int n = f->GetNpar();",
    "    double best[16], up[16], down[16], gradient[16];",
    "    for (int i = 0; i < n; ++i) best[i] = f->GetParameter(i);",
    "    for (int i = 0; i < n; ++i) {",
    "        for (int j = 0; j < n; ++j) { up[j] = best[j]; down[j] = best[j]; }",
    "        const double step = 1e-6 * TMath::Max(TMath::Abs(best[i]), 1.0);",
    "        up[i] += step;   f->SetParameters(up);   const double above = f->Integral(low, high);",
    "        down[i] -= step; f->SetParameters(down); const double below = f->Integral(low, high);",
    "        gradient[i] = (above - below) / (2 * step);",
    "    }",
    "    f->SetParameters(best);",
    "    double variance = 0.0;",
    "    for (int i = 0; i < n; ++i)",
    "        for (int j = 0; j < n; ++j) variance += gradient[i] * gradient[j] * cov(i, j);",
    "    return TMath::Sqrt(variance);",
    "}",
    "",
]


def _rejecting_one(step: PeakStep, index: int) -> list[str]:
    """The function that rejects the bins between step ``index``'s regions.

    A step records the C++ its function is, because only whoever fitted it knows the shape: a
    formula is text and a macro cannot invent the expression that means the same thing. A step
    without it is refused here rather than written as a function nobody defined, which would be
    a macro that does not compile and says nothing about why.
    """
    if not step.body:
        raise UnsupportedFeatureError(
            f"step {index} fits {step.model!r} over {len(step.regions or ())} regions, and the "
            "C++ that function is was not recorded with it; ROOT's fit takes one range, so a fit "
            "over several is replayed by a function that rejects the bins between them, and that "
            "function cannot be written without the shape"
        )
    return [
        f"// Step {index}: {step.model} fitted to the regions and to nothing between them. ROOT's",
        "// own TF1::RejectPoint is how a function tells the fit that a bin is not its business.",
        f"double reject{index}(double *x, double *p) {{",
        f"    if (!({_kept_test(step.regions or ())})) {{ TF1::RejectPoint(); return 0.0; }}",
        f"    return {step.body};",
        "}",
        "",
    ]


def _kept_test(regions: tuple[Region, ...]) -> str:
    """The C++ test a bin has to pass to be one of the bins the fit is made to."""
    return " || ".join(
        f"(x[0] >= {_number(low)} && x[0] < {_number(high)})" for low, high in regions
    )


def _fit_line(name: str, target: str, option: str, span: Region | None) -> str:
    """``TH1::Fit`` of ``target`` - a model's name, or a booked ``TF1`` - over the span the
    step fitted, or over the whole axis when it recorded none."""
    if span is None:
        return f"    {name}->Fit({target}, {_literal(option)});"
    return (
        f"    {name}->Fit({target}, {_literal(option)}, \"\", "
        f"{_number(span[0])}, {_number(span[1])});"
    )


def _surface(step: SurfaceStep, index: int) -> list[str]:
    """A two-variable fit: the ``TH2`` the gesture booked, then ROOT's ``TF2`` fitted to it.

    The shape of the lines is the note's own - ``TF2 *f = new TF2("f", "bigaus", xlow, xhigh,
    ylow, yhigh); h->Fit(f, "B");`` - with the seeds and the bounds written out first. They have
    to be: ``TH2::Fit`` initialises a two-variable shape with ``HFitImpl::Init2DGaus``, which
    multiplies the height along x by the height along y and reads the spread along x from steps
    that are all nought, and a fit begun there finds another minimum or none. ``B`` is ROOT's own
    "keep the parameters and limits the function already has", so the replay starts where the
    workbench started.

    The fit is made over the box the step recorded: the picture's own, because every cell shown is
    fitted, and the ends are written out so that a replay on another file books the same cells.
    ``TH2`` inherits ``TH1::Fit`` and a ``TH1`` knows one axis - its two ends of ``x``, and none of
    ``y`` - so the box reaches ROOT by ``R`` and by the range the ``TF2`` is built over.
    """
    name = _named("h", index, step.expression)
    option = " ".join(dict.fromkeys([*step.option.split(), "R", "Q"]))
    function = f"f{index}"
    found = ", ".join(
        f"p{at} = {value:.6g} +- {error:.6g}"
        for at, (value, error) in enumerate(zip(step.parameters, step.errors, strict=True))
    )
    return [
        f"    TString s{index} = {_literal(step.cut)};",
        f"    // step {index}: {step.expression} fitted with {step.model}; the viewer found "
        f"{found}, chi2/ndf = {step.chi2:.6g} / {step.ndf}, and {step.entries:.6g} +- "
        f"{step.entries_error:.6g} entries under the peak",
        _two_axis_draw(step, index, name),
        f"    TH2 *{name} = (TH2 *)gDirectory->Get({_literal(name)});",
        f"    TF2 *{function} = new TF2({_literal(function)}, {_literal(step.model)}, "
        f"{_number(_box(step)[0])}, {_number(_box(step)[1])}, {_number(_box(step)[2])}, "
        f"{_number(_box(step)[3])});",
        *(f"    {function}->SetParameter({at}, {_number(value)});"
          for at, value in enumerate(step.initial or ())),
        *_limit_lines(step, function),
        f"    {name}->Fit({function}, {_literal(option)});",
        #: Ten figures and not the six a one-variable fit is printed to: a two-variable fit's
        #: plane slopes are small numbers - a hundredth of an entry per unit of x - and six
        #: figures of one would hide whether the replay found the same answer to a part in 10^6.
        *(f'    printf("peak %s p%d = %.10g +- %.10g\\n", {_literal(step.model)}, {at}, '
          f"{function}->GetParameter({at}), {function}->GetParError({at}));"
          for at in range(len(step.parameters))),
        f'    printf("peak %s chi2/ndf = %.6g / %d\\n", {_literal(step.model)}, '
        f"{function}->GetChisquare(), {function}->GetNDF());",
        f"    {name}->Write();",
    ]


def _box(step: SurfaceStep) -> tuple[float, float, float, float]:
    """The box a two-variable step was fitted over, or the whole picture when none was recorded."""
    return step.fit_box or (step.xlow, step.xhigh, step.ylow, step.yhigh)


def _two_axis_draw(step: SurfaceStep, index: int, name: str) -> str:
    """``TTree::Draw`` of two expressions into a ``TH2``, at the binning the picture had.

    Both axes' counts and ends are written out, because a replay that let ROOT choose its own
    binning would fit other cells than the ones on the screen - and ``goff`` so that the hundreds
    of pictures a study books are not drawn for nobody to see.
    """
    spec = (
        f"{step.expression}>>{name}({int(step.xbins)},{_number(step.xlow)},{_number(step.xhigh)},"
        f"{int(step.ybins)},{_number(step.ylow)},{_number(step.yhigh)})"
    )
    return f'    t->Draw({_literal(spec)}, s{index}.Data(), "goff");'


def _peak(step: PeakStep, index: int) -> list[str]:
    """A peak step: the histogram, then ``model`` fitted to it over the range the gesture
    fitted over, then one line per parameter and one for the fit's quality.

    The parameters, their errors and the figures of merit all come from the one function
    that was fitted, since ``TH1::Fit``'s own return is a ``TFitResultPtr``. The values the
    viewer found are written beside the printf as a comment, so a reader can see at a glance
    whether the replay agreed.
    """
    name = _named("h", index, step.expression)
    option = " ".join(dict.fromkeys([*step.option.split(), "Q"]))
    executed, token = _peak_lines(step, index, name, option)
    found = ", ".join(
        f"p{position} = {value:.6g} +- {error:.6g}"
        for position, (value, error) in enumerate(zip(step.parameters, step.errors, strict=True))
    )
    lines = [
        f"    TString s{index} = {_literal(step.cut)};",
        f"    // step {index}: {step.expression} fitted with {step.model}; the viewer found "
        f"{found}, chi2/ndf = {step.chi2:.6g} / {step.ndf}",
        _draw_line(name, step.expression, f"s{index}", (step.bins, step.low, step.high)),
        _booked(name),
        *executed,
    ]
    lines += [
        f'    printf("peak %s p%d = %.6g +- %.6g\\n", {_literal(step.model)}, {position}, '
        f"{token}->GetParameter({position}), {token}->GetParError({position}));"
        for position in range(len(step.parameters))
    ]
    return [
        *lines,
        f'    printf("peak %s chi2/ndf = %.6g / %d\\n", {_literal(step.model)}, '
        f"{token}->GetChisquare(), {token}->GetNDF());",
        f"    {name}->Write();",
    ]


def _background(
    step: SidebandStep | SubtractStep, index: int
) -> tuple[list[str], str]:
    """The fitted background both studies read their expectation off: the histogram of
    ``expression`` over the whole span, then a graph of the side bins only, fitted with
    ``model``.

    A function fitted to bin contents is calibrated in counts - ROOT's own convention - so
    its integral is counts times the bin width, and the width comes back out before the
    window's background is read off it.
    """
    graph = _named("g", index, step.expression)
    function = f"bg{index}"
    hist = _named("h", index, step.expression)
    centre = f"centre{index}"
    count = f"count{index}"
    lines = [
        f"    TString s{index} = {_literal(step.cut)};",
        _draw_line(hist, step.expression, f"s{index}", (step.bins, step.low, step.high)),
        _booked(hist),
        f"    TGraphErrors *{graph} = new TGraphErrors();",
        f"    {graph}->SetName({_literal(graph)});",
        f"    int n{index} = 0;",
        f"    for (int b = 1; b <= {hist}->GetNbinsX(); b++) {{",
        f"        double {centre} = {hist}->GetBinCenter(b);",
        f"        double {count} = {hist}->GetBinContent(b);",
        f"        if (!({_side_bin(centre, step.window, step.sidebands)})) continue;",
        f"        {graph}->SetPoint(n{index}, {centre}, {count});",
        f"        {graph}->SetPointError(n{index}, 0.0, sqrt({count}));",
        f"        n{index}++;",
        "    }",
        f'    {graph}->Fit({_literal(step.model)}, "Q");',
        f"    TF1 *{function} = {graph}->GetFunction({_literal(step.model)});",
    ]
    return lines, graph


def _sideband(step: SidebandStep, index: int) -> list[str]:
    """A side-band step: the background fitted to the side bins, which is what should be in
    the window, against what is there."""
    lines, graph = _background(step, index)
    width = (float(step.high) - float(step.low)) / int(step.bins)
    window = f"w{index}"
    inside = _literal(_joined([step.cut, _in_window(step.expression, step.window)]))
    lines += [
        f"    double width{index} = ({_number(step.high)} - {_number(step.low)})"
        f" / {int(step.bins)};",
        f"    double expected{index} = bg{index}->Integral({_number(step.window[0])},"
        f" {_number(step.window[1])}) / {_number(width)};",
        f"    TString {window} = {inside};",
        f"    double observed{index} = (double)t->GetEntries({window}.Data());",
        f'    printf("sideband %s observed %.6g expected %.6g signal %.6g\\n", '
        f"{_literal(step.expression)}, observed{index}, expected{index}, "
        f"observed{index} - expected{index});",
        f"    {graph}->Write();",
    ]
    return lines


def _side_integral(step: SubtractStep, function: str) -> str:
    """The background's integral over the side bands, which the window's own is scaled by."""
    if step.sidebands is not None:
        parts = [
            f"{function}->Integral({_number(one[0])}, {_number(one[1])})" for one in step.sidebands
        ]
        return "(" + " + ".join(parts) + ")"
    below = f"{function}->Integral({_number(step.low)}, {_number(step.window[0])})"
    above = f"{function}->Integral({_number(step.window[1])}, {_number(step.high)})"
    return f"({below} + {above})"


#: ROOT's class for each order of spline a step may have been fitted with: what the macro
#: declares, and the only two a ROOT spline comes in.
_SPLINE_CLASSES: dict[str, str] = {"cubic": "TSpline3", "quintic": "TSpline5"}

#: The one helper a macro holding a spline needs: the spline's integral between two ends.
#:
#: ROOT's ``TSpline`` has no ``Integral``, and a side-band estimate's background is exactly that
#: integral. A spline is a polynomial between each pair of knots, so four-point Gauss over each of
#: those pieces is exact - it needs nothing but ``Eval`` and ``GetKnot``, and it answers the same
#: number for either order of ROOT's spline.
_SPLINE_INTEGRAL = [
    "// A spline's integral between two ends, which is how a background is read off one: a spline",
    "// is a polynomial between each pair of knots, so four-point Gauss over each of those pieces",
    "// is exact. It is written as two functions over plain arrays, so that the macro stays C++",
    "// that Cling and xrdroot's own translator both run.",
    "double spline_piece(TSpline &s, double low, double high) {",
    "    static const double node[4] = {-0.8611363115940526, -0.3399810435848563,",
    "                                    0.3399810435848563, 0.8611363115940526};",
    "    static const double weight[4] = {0.3478548451374538, 0.6521451548625461,",
    "                                     0.6521451548625461, 0.3478548451374538};",
    "    if (high <= low) return 0.0;",
    "    const double half = 0.5 * (high - low), mid = 0.5 * (high + low);",
    "    double total = 0.0;",
    "    for (int j = 0; j < 4; ++j) total += weight[j] * half * s.Eval(mid + half * node[j]);",
    "    return total;",
    "}",
    "double spline_integral(TSpline &s, const double *xs, int np, double a, double b) {",
    "    // The knots the spline was built from are the caller's own array, so this reads them",
    "    // rather than asking the spline for them: a TSpline3 hands a knot out by reference,",
    "    // which is a C++ idiom no replayer but a compiler has to support.",
    "    // Outside the knots the end polynomial is what Eval answers with, and so what the",
    "    // workbench's own integral of the drawn curve covers.",
    "    double total = spline_piece(s, a, TMath::Min(b, xs[0]))",
    "                     + spline_piece(s, TMath::Max(a, xs[np - 1]), b);",
    "    for (int i = 0; i + 1 < np; ++i)",
    "        total += spline_piece(s, TMath::Max(a, xs[i]), TMath::Min(b, xs[i + 1]));",
    "    return total;",
    "}",
    "",
]


def _splines(session: Session) -> list[str]:
    """The headers and the helper a session with a spline in it needs above its entry function.

    A macro of peaks and side bands is written in what ROOT's interpreter already knows; a spline
    is not, so ``TSpline.h`` is included and the one function that integrates it is written out -
    and a session without a spline gets neither, since a macro that says only what it uses is a
    macro a reader can check line by line.
    """
    if not any(isinstance(one, SplineStep) for one in session.steps):
        return []
    return ['#include "TSpline.h"', "", *_SPLINE_INTEGRAL]  # fmt: skip


def _numbers(values: tuple[float, ...]) -> str:
    """``values`` as C++ reads them, one after another: every digit of every double.

    A spline's curve is its knots to the last digit - ROOT builds its coefficients from them - so
    a macro that rounded them would draw a curve that is only nearly the one the reader saw, and
    the replay would stop being a replay.
    """
    return ", ".join(_number(one) for one in values)


def _spline_class(step: SplineStep) -> str:
    """ROOT's class for the order a step was fitted with, refused for one ROOT does not have."""
    found = _SPLINE_CLASSES.get(str(step.shape))
    if found is None:
        raise UnsupportedFeatureError(
            f"step fits a spline of {step.shape!r}, and a spline is cubic or quintic: ROOT has "
            "TSpline3 and TSpline5 and no other order, so what this step was fitted with cannot "
            "be replayed"
        )
    return found


def _spline(step: SplineStep, index: int) -> list[str]:
    """A spline step: the histogram it was fitted to, ROOT's own spline through the fitted knots,
    that curve drawn over the histogram, and - over two regions - each gap's estimate.

    The knots are written out at full precision and handed to ``TSpline3``'s constructor of
    abscissas and values, which is the same table of coefficients the workbench fitted: ROOT
    builds them from the knots alone, so what the macro draws is the curve the reader kept and not
    a sample of it. Its value at ten points is printed afterwards, because that is what makes "the
    same curve" a measurement rather than a claim.
    """
    name = _named("h", index, step.expression)
    found = _spline_class(step)
    ends = (step.low, step.high) if step.fit_range is None else step.fit_range
    count = len(step.knots)
    return [
        f"    TString s{index} = {_literal(step.cut)};",
        f"    // step {index}: {step.expression} fitted with a {found} through {count} knots;",
        f"    // the viewer found chi2/ndf = {step.chi2:.6g} / {step.ndf}",
        _draw_line(name, step.expression, f"s{index}", (step.bins, step.low, step.high)),
        _booked(name),
        f"    double kx{index}[{count}] = {{{_numbers(step.knots)}}};",
        f"    double ky{index}[{count}] = {{{_numbers(step.heights)}}};",
        f'    {found} spline{index}("spline{index}", kx{index}, ky{index}, {count});',
        f'    {name}->Draw("HIST");  // the curve is drawn over the histogram it was fitted to',
        f'    spline{index}.Draw("same");',
        *_spline_drawn(step, index, ends),
        *_spline_gaps(step, index, found),
        f"    {name}->Write();",
    ]


def _spline_drawn(step: SplineStep, index: int, ends: Region) -> list[str]:
    """The curve's value at ten points across the range it was fitted in, printed.

    ``Eval`` reads ROOT's own coefficients here, so these ten numbers beside the workbench's own
    curve at the same ten points are the whole of "the macro replays it": they agree to the last
    digit, or the macro is drawing a different curve.
    """
    low, high = _number(ends[0]), _number(ends[1])
    return [
        "    // The curve at ten points across its range: ROOT's coefficients being read, so that",
        "    // the replay can be checked against the picture to the last digit.",
        "    for (int i = 0; i < 10; ++i) {",
        f"        const double at = {low} + ({high} - {low}) * (i + 0.5) / 10.0;",
        f'        printf("spline %s at %.17g = %.17g\\n", {_literal(step.expression)}, at, '
        f"spline{index}.Eval(at));",
        "    }",
    ]


def _spline_gaps(step: SplineStep, index: int, found: str) -> list[str]:
    """Each gap between two regions: what it holds and what the spline predicts there.

    The background is the spline's integral across the gap, and its error is exact: the integral
    is linear in the knot heights, so its gradient is the integral of each knot's unit spline and
    the variance is that gradient contracted with the covariance the fit found. Both are computed
    here rather than written into the text, because a number that was written in could be any
    number at all.
    """
    regions = step.regions or ()
    if len(regions) < 2:
        return []
    count = len(step.knots)
    return [
        f"    double width{index} = ({_number(step.high)} - {_number(step.low)})"
        f" / {int(step.bins)};",
        "    // The covariance of the knot heights, which is what makes the error on a background",
        "    // across a gap a number rather than a decoration of one.",
        *_covariance(step, index, count),
        *_each_gap(step, index, found, count),
    ]


def _covariance(step: SplineStep, index: int, count: int) -> list[str]:
    """The heights' covariance, as the matrix a gap's error is contracted with."""
    if step.covariance is None:
        raise UnsupportedFeatureError(
            f"step {index} fits a spline to {len(step.regions or ())} regions and the covariance "
            "of its knot heights was not recorded with it; the background a gap between the "
            "regions is given has an error made of that covariance, and without it the macro "
            "could print the background but not what it is worth"
        )
    return [
        f"    double cov{index}[{count}][{count}] = {{",
        *[f"        {{{_numbers(row)}}}," for row in step.covariance],
        "    };",
    ]


def _each_gap(step: SplineStep, index: int, found: str, count: int) -> list[str]:
    """One block per gap: the estimate in the card's own words, printed."""
    lines: list[str] = []
    for at, (one, two) in enumerate(itertools.pairwise(step.regions or ())):
        if one[1] >= two[0]:
            continue
        lines += _one_gap(step, index, found, count, at, (one[1], two[0]))
    return lines


def _one_gap(step: SplineStep, index: int, found: str, count: int, at: int,
             gap: Region) -> list[str]:  # fmt: skip
    """One gap's numbers: the observed count, the spline's integral there, and their errors."""
    low, high = _number(gap[0]), _number(gap[1])
    inside = _literal(_joined([step.cut, _in_window(step.expression, gap)]))
    names = {one: f"{one}{index}_{at}" for one in
             ("gradient", "variance", "background", "error", "spread", "observed")}  # fmt: skip
    return [
        f"    // Between {low} and {high}: what the gap holds, what the spline through the regions",
        "    // says is in it, and what is left of it.",
        f"    double {names['gradient']}[{count}];",
        f"    double unit{index}_{at}[{count}];",
        f"    for (int i = 0; i < {count}; ++i) unit{index}_{at}[i] = 0.0;",
        f"    for (int i = 0; i < {count}; ++i) {{",
        f"        unit{index}_{at}[i] = 1.0;",
        f'        {found} one{index}_{at}("unit{index}_{at}", kx{index}, '
        f"unit{index}_{at}, {count});",
        f"        {names['gradient']}[i] = spline_integral(one{index}_{at}, kx{index}, {count},"
        f" {low}, {high});",
        f"        unit{index}_{at}[i] = 0.0;",
        "    }",
        f"    double {names['variance']} = 0.0;",
        f"    for (int i = 0; i < {count}; ++i)",
        f"        for (int j = 0; j < {count}; ++j)",
        f"            {names['variance']} += {names['gradient']}[i] * {names['gradient']}[j]"
        f" * cov{index}[i][j];",
        f"    double {names['observed']} = (double)t->GetEntries({inside});",
        f"    double {names['background']} = spline_integral(spline{index}, kx{index}, {count},"
        f" {low}, {high}) / width{index};",
        f"    double {names['error']} = TMath::Sqrt({names['variance']}) / width{index};",
        f"    double {names['spread']} = TMath::Sqrt({names['error']} * {names['error']}"
        f" + {names['observed']});",
        f'    printf("between %.6g and %.6g: observed %.0f background %.4g +- %.4g '
        f'signal %.4g +- %.4g\\n", {low}, {high}, {names["observed"]}, '
        f'{names["background"]}, {names["error"]}, {names["observed"]} - '
        f'{names["background"]}, {names["spread"]});',
    ]


def _subtract(step: SubtractStep, index: int) -> list[str]:
    """A subtraction step: the background's shape over the window, in units of the same
    shape over the side bands, taken off the target's distribution in the window - so what
    is left is the window's distribution with the background's own shape removed."""
    lines, graph = _background(step, index)
    signal = _named("h", index, f"{step.target}_signal")
    side = _named("h", index, f"{step.target}_side")
    window = f"sw{index}"
    bands = f"sb{index}"
    binning = (step.target_bins, step.target_low, step.target_high)
    inside = _literal(_joined([step.cut, _in_window(step.expression, step.window)]))
    outside = _literal(
        _joined(
            [
                step.cut,
                _in_sidebands(step.expression, step.window, step.sidebands, (step.low, step.high)),
            ]
        )
    )
    lines += [
        f"    double scale{index} = bg{index}->Integral({_number(step.window[0])},"
        f" {_number(step.window[1])}) / {_side_integral(step, f'bg{index}')};",
        f"    TString {window} = {inside};",
        f"    TString {bands} = {outside};",
        _draw_line(signal, step.target, window, binning),
        _booked(signal),
        _draw_line(side, step.target, bands, binning),
        _booked(side),
        f"    {signal}->Add({side}, -scale{index});",
        f'    printf("subtract %s scale %.6g\\n", {_literal(step.target)}, scale{index});',
        f"    {signal}->Write();",
        f"    {side}->Write();",
        f"    {graph}->Write();",
    ]
    return lines


def _steps(session: Session) -> list[str]:
    """Every step in the order it was made, each replayed under its own recorded selection."""
    lines: list[str] = []
    saved = 0
    for index, step in enumerate(session.steps):
        if isinstance(step, PlotStep):
            lines += _plot(step, index)
        elif isinstance(step, PeakStep):
            lines += _peak(step, index)
        elif isinstance(step, SplineStep):
            lines += _spline(step, index)
        elif isinstance(step, SurfaceStep):
            lines += _surface(step, index)
        elif isinstance(step, SidebandStep):
            lines += _sideband(step, index)
        elif isinstance(step, SubtractStep):
            lines += _subtract(step, index)
        else:
            lines += _save(step, saved)
            saved += 1
    return lines


def macro_text(session: Session, stem: str, output: str = "") -> str:
    """The macro replaying ``session``, as text: the ROOT macro tab's own contents.

    ``stem`` names the file the macro would be written as, and so names its entry function;
    ``output`` is the default output file the macro writes, ``<stem>_out.root`` when empty.
    A caller that only wants to show the text - the workbench rewrites its macro tab after
    every gesture - asks for it here rather than writing a file to read back.
    """
    entry = _identifier(stem)
    if entry in RESERVED:
        raise UnsupportedFeatureError(
            f"a macro's entry function is named after its file, and {entry!r} is a C++ "
            f"keyword or a standard library name that ROOT cannot define as a function; "
            f"rename the file, for example to {entry}_cuts.C"
        )
    written_out = output or f"{stem}_out.root"
    refuse_to_write_over(
        written_out, [session.file] if session.file else [], "the macro's output file"
    )
    return "\n".join(
        [
            *_splines(session),
            *_rejecting(session),
            *_header(entry, session, written_out),
            *_polygons(session),
            *_cut_flow(_enabled(session)),
            *_pass(_enabled(session)),
            *_steps(session),
            "    input.Close();",
            "    out->Close();",
            "}",
            "",
        ]
    )


def write_macro(session: Session, path: Any, output: str = "") -> str:
    """Write the macro replaying ``session`` to ``path`` and return the path; ``output``
    is the default output file the macro writes, ``<stem>_out.root`` when empty.

    The default arguments are the session's own file and tree, so ``root -l -b -q
    cuts.C`` replays an export without a word typed - and the same macro takes another
    file on its command line, which is how a selection found on one sample is applied to
    the next.
    """
    where = pathlib.Path(str(path))
    # the destination as it was spoken, not as a Path mangles it: a ``file://`` URL is the
    # file it wraps, and ``Path`` would read the scheme as a directory name.
    refuse_to_write_over(path, [session.file] if session.file else [], "the macro")
    text = macro_text(session, where.stem, output)
    where.write_text(text, encoding="utf-8")
    return str(path)
