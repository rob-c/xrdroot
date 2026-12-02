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

import pathlib
from typing import Any

from .cutflow import _identifier
from .errors import UnsupportedFeatureError
from .viewsession import (
    PeakStep,
    PlotStep,
    SaveStep,
    Session,
    SidebandStep,
    SubtractStep,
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
    would find another minimum and stop being a replay.

    A step with no recorded start is fitted by name over its recorded range, or over the
    whole axis when it recorded none, and its answers are read from ``GetFunction`` after
    the fit - the macro every earlier session was exported as.
    """
    ends = (step.low, step.high) if step.fit_range is None else step.fit_range
    if step.initial is None:
        return [
            _fit_line(name, _literal(step.model), option, step.fit_range),
            f"    TF1 *f{index} = {name}->GetFunction({_literal(step.model)});",
        ], f"f{index}"
    named = f"pk{index}"
    return [
        f"    TF1 *{named} = new TF1({_literal(named)}, {_literal(step.model)}, "
        f"{_number(ends[0])}, {_number(ends[1])});",
        *(f"    {named}->SetParameter({at}, {_number(value)});"
          for at, value in enumerate(step.initial)),
        _fit_line(name, named, option, ends),
    ], named


def _fit_line(name: str, target: str, option: str, span: Region | None) -> str:
    """``TH1::Fit`` of ``target`` - a model's name, or a booked ``TF1`` - over the span the
    step fitted, or over the whole axis when it recorded none."""
    if span is None:
        return f"    {name}->Fit({target}, {_literal(option)});"
    return (
        f"    {name}->Fit({target}, {_literal(option)}, \"\", "
        f"{_number(span[0])}, {_number(span[1])});"
    )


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
    return "\n".join(
        [
            *_header(entry, session, output or f"{stem}_out.root"),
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
    text = macro_text(session, where.stem, output)
    where.write_text(text, encoding="utf-8")
    return str(path)
