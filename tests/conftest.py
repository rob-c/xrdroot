"""Shared fixtures for the ROOT reader and writer.

Everything here is about keeping the suite off the network and off whoever is
running it. The format tests themselves are pure bytes; the handful that read
a tree over a URL stand up a :class:`~xrdclient.testing.FakeServer` of their own.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from xrdclient.config import Config


@pytest.fixture(autouse=True)
def _no_dotfile(tmp_path_factory, monkeypatch):
    """Keep whoever is running the tests out of them.

    ``Config.from_file`` reads ``~/.xrdrc`` when nothing says otherwise, so a
    developer with one would get different results from CI. Pointing
    ``$XRD_CONFIG`` at an empty file is the same as having no file at all.
    """
    empty = tmp_path_factory.mktemp("dotfile") / "config.ini"
    empty.write_text("")
    monkeypatch.setenv("XRD_CONFIG", str(empty))


@pytest.fixture(autouse=True)
def _a_short_data_stream_probe(monkeypatch):
    """Do not spend the suite's time learning what the fake server is.

    A file asks its server once per connection whether it serves a request
    that arrived on a data path, and :class:`~xrdclient.testing.FakeServer` is the
    standard push-only kind that never will - so every connection would sit
    out a whole ``data_stream_timeout`` to be told what this suite already
    knows. A quarter of a second is still an age on loopback.
    """
    monkeypatch.setenv("XRD_SUBSTREAMTIMEOUT", "0.25")


@pytest.fixture(autouse=True)
def _no_fitted_standard_functions():
    """Never let one test's fit of ``"gaus"`` start another's.

    ``TH1::Fit("gaus")`` fits ``gROOT``'s one ``gaus`` and leaves its result
    there, as ROOT does, so the next fit by that name starts from those errors
    and ``FillRandom("gaus")`` draws from those parameters. Each test starts as
    a fresh ROOT does, with none of the standard functions made yet. A process
    that never loaded ROOT's namespace has none to forget, and is left without
    importing it.
    """
    import sys

    troot = sys.modules.get("xrdroot.pyroot.core.troot")
    shapes = sys.modules.get("xrdroot.fillrandom")
    if troot is not None and shapes is not None:
        held = troot.gROOT.GetListOfFunctions()
        for name in shapes.STANDARD:
            found = held.FindObject(name)
            if found is not None:
                held.Remove(found)
    yield


def _restore_directory(directories, here, before: set[int]) -> None:
    if here is None:
        import sys

        troot = sys.modules.get("xrdroot.pyroot.core.troot")
        here = troot.gROOT if troot is not None else None
    if here is None:
        return
    directories.set_current(here)
    if getattr(here, "GetFile", lambda: None)() is None:
        directories.forget_file(directories.current_file())
    for obj in list(here.GetList()):
        if id(obj) not in before:
            here.Remove(obj)


def _leave_file_directory(directories):
    """Start a test in gROOT when a module fixture left gDirectory inside a file."""
    import sys

    troot = sys.modules.get("xrdroot.pyroot.core.troot")
    here = troot.gROOT if troot is not None else directories.current_directory()
    directories.set_current(here)
    directories.forget_file(directories.current_file())
    return here


def _close_files_added(before: set[int]) -> None:
    """Close and forget every file a test opened, so no later viewer finds its tree."""
    import sys

    troot = sys.modules.get("xrdroot.pyroot.core.troot")
    if troot is None:
        return
    for file in list(troot.gROOT.GetListOfFiles()):
        if id(file) not in before:
            file.Close()


@pytest.fixture(autouse=True)
def _no_directory_objects():
    """Each test starts with the memory directory ROOT's own tests would find empty.

    A histogram made without a file is booked in ``gDirectory`` and stays there;
    a test that made ``TH1F("h", ...)`` would then hand that stale histogram to
    the next one, as ``TTree::Draw("x>>h")`` looks the name up in the directory.
    Put the directory back where it was and take out what the test added.
    """
    import sys

    directories = sys.modules.get("xrdroot.pyroot.core.directories")
    here = directories.current_directory() if directories is not None else None
    if here is not None and getattr(here, "GetFile", lambda: None)() is not None:
        here = _leave_file_directory(directories)
    before = {id(obj) for obj in here.GetList()} if here is not None else set()
    troot = sys.modules.get("xrdroot.pyroot.core.troot")
    before_files = (
        {id(file) for file in troot.gROOT.GetListOfFiles()} if troot is not None else set()
    )
    try:
        yield
    finally:
        directories = sys.modules.get("xrdroot.pyroot.core.directories")
        if directories is not None:
            _restore_directory(directories, here, before)
        _close_files_added(before_files)


@pytest.fixture(autouse=True)
def _no_streamer_infos():
    """Never let one test's ``TStreamerInfo::GetNumber`` entries leak into the next.

    ``TStreamerInfo::GetNumber`` registers each info in ``gROOT.GetListOfStreamerInfo()`` for
    the session; a test that asserts the list starts empty must not see another test's entries.
    """
    yield
    import sys

    troot = sys.modules.get("xrdroot.pyroot.core.troot")
    if troot is not None:
        troot.gROOT.GetListOfStreamerInfo().Clear()


@pytest.fixture(autouse=True)
def _no_macro_variables():
    """Never let one test's macro leave its variables to the next.

    A line ``gROOT->ProcessLine`` is given finds the variables of every macro run before it, as
    in one session of ROOT's, and there a name the next test means not to exist would be one.
    """
    yield
    import sys

    variables = sys.modules.get("xrdroot.pycxx.variables")
    if variables is not None:
        variables.VARIABLES.clear()
        variables.SESSION.clear()


@pytest.fixture(autouse=True)
def _no_session_unit():
    """Never let one test's C++ lines become the next test's session unit.

    ``gROOT->ProcessLine`` keeps every line it runs in the process's session unit, with
    the variables those lines declared: a test that ran ``double twice = 2 * 21.5;
    &twice;`` left a ``Cell`` named ``twice`` for a later macro's line that calls
    ``twice(2)``.
    """
    import sys

    def clear() -> None:
        lines = sys.modules.get("xrdroot.pycint.interactive.lines")
        if lines is not None:
            lines._UNITS.clear()

    try:
        yield
    finally:
        clear()


@pytest.fixture(autouse=True)
def _no_installed_line_processor():
    """Never let one test's installed C++ line processor run another test's line.

    ``gROOT.ProcessLine`` keeps the translator's function in ``troot._PROCESSOR`` after the
    first call that found it; a later test that replaces the translator module still sees
    that cached callable unless the process starts each test without one. A module-scoped
    fixture can call C++ before this fixture is entered, so both ends start empty rather
    than restoring what happened to be cached then.
    """
    import sys

    troot = sys.modules.get("xrdroot.pyroot.core.troot")
    if troot is not None:
        troot._PROCESSOR[:] = []
    try:
        yield
    finally:
        troot = sys.modules.get("xrdroot.pyroot.core.troot")
        if troot is not None:
            troot._PROCESSOR[:] = []


@pytest.fixture(autouse=True)
def _no_pooled_connections():
    """Never let one test's connection be handed to the next.

    Every :class:`~xrdclient.testing.FakeServer` gets an ephemeral port, and the
    kernel hands those out again: a connection left in the pool by a test
    whose server has since stopped would match a later test's server by
    address and be reused, dead. A process that never loaded the transport has
    no pool to clear, and is left without importing it.
    """
    import sys

    session = sys.modules.get("xrdclient.session")
    if session is None:
        yield
        return
    session.SESSIONS.clear()
    yield
    session.SESSIONS.clear()


#: ROOT's globals a macro or a script may assign to, which live on the shared
#: ``xrdroot.pyroot`` namespace: ``gRandom = new TRandom3(0)`` in one test must
#: not decide what another draws.
ROOT_GLOBALS = ("gRandom", "gStyle", "gErrorIgnoreLevel", "gDebug", "gBenchmark")


@pytest.fixture(autouse=True)
def _root_globals_restored():
    """Put back whatever of ROOT's globals a test reassigned, as it found them."""
    import sys

    namespace = sys.modules.get("xrdroot.pyroot")
    if namespace is None:
        yield
        return
    saved = {name: namespace.__dict__[name] for name in ROOT_GLOBALS if name in namespace.__dict__}
    yield
    for name in ROOT_GLOBALS:
        if name in saved:
            namespace.__dict__[name] = saved[name]
        else:
            namespace.__dict__.pop(name, None)


@pytest.fixture
def unfused(monkeypatch):
    """xrdroot rounding as ROOT did on the x86-64 machine a test's numbers were printed on.

    Clang fuses ``a * b + c`` into one rounding on arm64 and not on x86-64
    (:mod:`xrdroot.cppstd.contraction`), so ROOT's own draws and fills differ between the two
    in the last place. A test holding numbers ROOT printed on x86-64 - a committed reference
    file, a sequence of ``TRandom`` draws - is that machine's to the bit, whichever machine
    runs it, when nothing is fused.
    """
    from xrdroot.cppstd import contraction

    monkeypatch.setattr(contraction, "CONTRACTS", False)


@pytest.fixture
def fused(monkeypatch):
    """xrdroot rounding as ROOT does on the arm64 Mac a test's numbers were printed on: every
    multiply-add clang contracts is fused, whichever machine runs the test."""
    from xrdroot.cppstd import contraction

    monkeypatch.setattr(contraction, "CONTRACTS", True)


@pytest.fixture
def config() -> Config:
    """A config that never reaches the network or the local filesystem."""
    from xrdclient.config import Config

    return Config(
        username="tester", auth_order=("host",), require_tls=False, data_streams=0
    )


#: Initial ``pyfit.fit.defaults.DEFAULTS`` for cleaning up a worker's first-importing test.
_MINIMIZER_DEFAULTS = {
    "Minimizer": "",
    "Algorithm": "Migrad",
    "Tolerance": 0.01,
    "Precision": -1.0,
    "PrintLevel": 0,
    "MaxFunctionCalls": 0,
    "MaxIterations": 0,
    "Strategy": 1,
    "ErrorDef": 1.0,
}

#: Initial ``pyroofit.roostats.config.CONFIG`` fields for first-importing tests.
_ROOSTATS_CONFIG = {
    "useLikelihoodOffset": False,
    "useEvalErrorWall": True,
    "nllOffsetMode": "",
}


def _reset_statistics_state() -> None:
    import sys

    for name in ("pyfit.fit.defaults", "xrdroot.fit.defaults", "pyroofit._defaults"):
        mod = sys.modules.get(name)
        if mod is not None:
            _restore_mapping(mod.DEFAULTS, _MINIMIZER_DEFAULTS)
    for name in ("pyroofit.roostats.config", "xrdroot.roostats.config"):
        mod = sys.modules.get(name)
        if mod is not None:
            mod.CONFIG.__dict__.update(_ROOSTATS_CONFIG)
    for name in ("pyroofit.roostats.asimov", "xrdroot.roostats.asimov"):
        mod = sys.modules.get(name)
        if mod is not None:
            mod._LEVEL[:] = [1]


@pytest.fixture(autouse=True)
def _fresh_statistics_defaults():
    """Keep one test's minimizer defaults and RooStats switches out of the next.

    ``MinimizerOptions``' defaults, RooStats' configuration and the
    asymptotic calculator's print level are process-wide, as ROOT's are, and
    a test that sets one - or asks for the algorithm before any minimizer was
    chosen, which ROOT then forgets - would change what later tests see. Only
    what the process has loaded is reset, including a module a test is the
    first to import.
    """
    _reset_statistics_state()
    try:
        yield
    finally:
        _reset_statistics_state()


def _reset_fitter_state() -> None:
    import sys

    fitters = sys.modules.get("xrdroot.pyroot.core.fitters")
    if fitters is not None:
        fitters.LATEST.update(result=None, fitter=None, room=0)
        fitters.TVirtualFitter._default = ""


@pytest.fixture(autouse=True)
def _fresh_fitter_state():
    """Keep one test's latest fit and chosen minimiser out of the next.

    ``TVirtualFitter`` keeps the fitter of the most recent fit - a ``TBackCompFitter``
    that refuses the commands a fresh ``TFitter`` is given - and the minimiser a test
    named. A later ``TMultiDimFit.Fit`` asking ``TVirtualFitter::Fitter`` for a small
    enough fitter would be handed that finished fit's fitter, so each test starts
    with none and the default minimiser, as a fresh ROOT session does.
    """
    _reset_fitter_state()
    try:
        yield
    finally:
        _reset_fitter_state()


@pytest.fixture(autouse=True)
def _fresh_roofit_message_service():
    """Each test starts with fresh reporting streams and no preceding progress dots.

    Modules keep direct references to SERVICE, so retain the singleton itself.
    Reset builds new stream lists, leaving the saved state untouched until it
    is restored after the test. A process that never loaded RooFit's messages
    has no service to reset, and is left without importing them.
    """
    import sys

    messages = sys.modules.get("xrdroot.roofit.messages")
    if messages is None:
        yield
        return
    service = messages.SERVICE
    saved = dict(service.__dict__)
    service.reset()
    try:
        yield
    finally:
        service.__dict__.clear()
        service.__dict__.update(saved)


@pytest.fixture(autouse=True)
def _no_session_defines():
    """Forget the ``#define`` s a test typed at a C++ prompt: cling keeps them for the macros
    of its session, and each test is a session of its own."""
    import sys

    yield
    defines = getattr(sys.modules.get("xrdroot.pycint.execute"), "DEFINES", None)
    if isinstance(defines, list):  # not a stand-in a test put in the translator's place
        defines.clear()


@pytest.fixture(autouse=True)
def _no_session_declarations():
    """Forget what C++ a test ran declared: an interpreter keeps it for the lines of its
    session, so a ``struct Range`` one test declares would shadow RooFit's in the next."""
    import sys

    def declared() -> dict | None:
        found = getattr(sys.modules.get("xrdroot.pycxx.runtime.namespace"), "DECLARED", None)
        return found if isinstance(found, dict) else None

    before = dict(declared() or {})
    yield
    after = declared()
    if after is not None:
        after.clear()
        after.update(before)


def _reset_histogram_buffer() -> None:
    import sys

    extending = sys.modules.get("xrdroot.extending")
    if extending is not None:
        extending.DEFAULT_BUFFER[:] = [1000]


@pytest.fixture(autouse=True)
def _fresh_histogram_buffer():
    """Each test starts with ROOT's default ``TH1::fgBufferSize`` of a thousand entries.

    ``TH1::SetDefaultBufferSize`` changes a process-wide value, and a macro or test that
    leaves it at another size must not decide how the next histogram buffers its entries.
    """
    _reset_histogram_buffer()
    try:
        yield
    finally:
        _reset_histogram_buffer()


@pytest.fixture(autouse=True)
def _histograms_in_their_directory():
    """Every test makes its histograms in the current directory, as a session of ROOT's starts.

    ``TH1::AddDirectory(False)`` is for the whole process: left so by one test, the next one's
    ``tree->Project("into", ...)`` finds no histogram of that name and fills one of its own.
    """
    import sys

    yield
    booked = getattr(sys.modules.get("xrdroot.pyroot.core.histcore"), "Booked", None)
    if booked is not None:
        booked.AddDirectory(True)


@pytest.fixture(autouse=True)
def _a_session_in_batch():
    """Every test runs as ``root -b`` does: no window, whatever an earlier test left set.

    ``tree->StartViewer()`` opens the workbench window in a session that is not in batch, and
    the suite has nobody to close one - a window left up would hold the run until the timeout.
    ROOT's own ``TTreePlayer::StartViewer`` returns at once in batch, so each test is put in
    batch and the session is left as it was found afterwards. A process that never loaded
    ROOT's namespace is not made to, and a test that wants a window says so itself.
    """
    import sys

    troot = sys.modules.get("xrdroot.pyroot.core.troot")
    if troot is None:
        yield
        return
    before = troot.gROOT.IsBatch()
    troot.gROOT.SetBatch(True)
    try:
        yield
    finally:
        troot.gROOT.SetBatch(before)


def _restore_mapping(target: dict, saved: dict) -> None:
    target.clear()
    target.update(saved)


def _style_state(style):
    """The mutable fields of one style, copied so a test cannot change the copy."""
    return (
        dict(style.values),
        {axis: dict(held) for axis, held in style.axes.items()},
        None if style._palette is None else list(style._palette),
    )


def _restore_style(style, saved) -> None:
    values, axes, palette = saved
    style.values = dict(values)
    style.axes = {axis: dict(held) for axis, held in axes.items()}
    style._palette = None if palette is None else list(palette)


@pytest.fixture(autouse=True)
def _fresh_graphics_style():
    """Keep one test's ``gStyle`` fields and current style out of the next.

    RooStats' ``SamplingDistPlot`` asks for a plain frame fill style, and a macro can switch to
    a named style or change any field; both are whole-process state, as ROOT's style is.
    """
    import sys

    style_mod = sys.modules.get("xrdroot.pyroot.graphics.style")
    if style_mod is None:
        yield
        return
    current = style_mod._CURRENT[0]
    current_state = _style_state(current)
    styles = {name: (style, _style_state(style)) for name, style in style_mod._MADE.items()}
    try:
        yield
    finally:
        style_mod = sys.modules.get("xrdroot.pyroot.graphics.style")
        if style_mod is not None:
            for name in list(style_mod._MADE):
                if name not in styles:
                    del style_mod._MADE[name]
            for name, (style, saved) in styles.items():
                style_mod._MADE[name] = style
                _restore_style(style, saved)
            _restore_style(current, current_state)
            style_mod._CURRENT[0] = current


def _particle_table_state(table):
    """The mutable lookup state of a ``TDatabasePDG``, copied for restoring it."""
    return (
        None if table.fParticleList is None else list(table.fParticleList),
        dict(table._by_code),
        dict(table._by_name),
    )


def _restore_particle_table(cls, saved) -> None:
    if saved is None:
        cls._instance = None
        return
    table = cls._instance
    if table is None:
        return
    table.fParticleList = None if saved[0] is None else list(saved[0])
    _restore_mapping(table._by_code, saved[1])
    _restore_mapping(table._by_name, saved[2])


@pytest.fixture(autouse=True)
def _fresh_particle_table():
    """Take a particle one test added out of ROOT's single ``TDatabasePDG::Instance()``."""
    import sys

    module = sys.modules.get("xrdroot.pyroot.particles.database")
    cls = getattr(module, "TDatabasePDG", None) if module is not None else None
    table = getattr(cls, "_instance", None) if cls is not None else None
    saved = _particle_table_state(table) if table is not None else None
    try:
        yield
    finally:
        module = sys.modules.get("xrdroot.pyroot.particles.database")
        cls = getattr(module, "TDatabasePDG", None) if module is not None else None
        if cls is not None:
            _restore_particle_table(cls, saved)


@pytest.fixture(autouse=True)
def _fresh_colour_table():
    """Put back ``TColor``'s session table so one test's ``SetRGB`` never tints the next.

    ``TColor(2, ...)`` and ``SetRGB`` overwrite the standard palette entries in place, as ROOT
    does. Snapshotting the five module dictionaries only when the colour module is loaded keeps
    non-graphics tests from importing it, while still cleaning up when a test is the first to.
    """
    import sys

    def snapshot(mod):
        return (
            dict(mod.MADE),
            dict(mod.ALPHA),
            dict(mod.OBJECTS),
            {key: list(val) for key, val in mod.LAID.items()},
            dict(mod.DEFINED),
        )

    before_mod = sys.modules.get("xrdroot.pyroot.graphics.colors")
    saved = snapshot(before_mod) if before_mod is not None else None
    try:
        yield
    finally:
        after_mod = sys.modules.get("xrdroot.pyroot.graphics.colors")
        if after_mod is not None:
            made, alpha, objects, laid, defined = saved or ({}, {}, {}, {}, dict(after_mod.STARTED))
            _restore_mapping(after_mod.MADE, made)
            _restore_mapping(after_mod.ALPHA, alpha)
            _restore_mapping(after_mod.OBJECTS, objects)
            _restore_mapping(after_mod.LAID, laid)
            _restore_mapping(after_mod.DEFINED, defined)


@pytest.fixture(autouse=True)
def _fresh_tmva_config():
    """Keep one test's ``Silent`` TMVA factory from silencing logger output in the next."""
    import sys

    def module():
        return sys.modules.get("pytmva.log") or sys.modules.get("xrdroot.tmva.log")

    before_mod = module()
    saved = (
        (
            before_mod.CONFIG.use_color,
            before_mod.CONFIG.silent,
            before_mod.CONFIG.draw_progress_bar,
            before_mod.CONFIG.workers,
        )
        if before_mod is not None
        else (True, False, False, 1)
    )
    try:
        yield
    finally:
        after_mod = module()
        if after_mod is not None:
            cfg = after_mod.CONFIG
            cfg.use_color, cfg.silent, cfg.draw_progress_bar, cfg.workers = saved


@pytest.fixture(autouse=True)
def _fresh_reflection_typedefs():
    """Keep one test's macro ``typedef`` from leaking into ``TClassEdit`` in the next."""
    import sys

    reflection = sys.modules.get("xrdroot.pyroot.core.reflection")
    interpmeta = sys.modules.get("xrdroot.pyroot.core.interpmeta")
    saved_td = dict(reflection.TYPEDEFS) if reflection is not None else None
    saved_reg = dict(interpmeta.REGISTERED_TYPEDEFS) if interpmeta is not None else None
    try:
        yield
    finally:
        reflection = sys.modules.get("xrdroot.pyroot.core.reflection")
        if reflection is not None:
            _restore_mapping(
                reflection.TYPEDEFS,
                saved_td if saved_td is not None else dict(reflection.ROOT_TYPEDEFS),
            )
        interpmeta = sys.modules.get("xrdroot.pyroot.core.interpmeta")
        if interpmeta is not None:
            _restore_mapping(interpmeta.REGISTERED_TYPEDEFS, saved_reg or {})
