"""A pad's signals and who hears them, against ROOT 6.40.04's run of the same macros."""

from __future__ import annotations

import pytest

import xrdroot.pyroot as ROOT
from xrdroot.pycint.execute import run_source

SLOTS = """
int got = 0;
void closed(Int_t id) { printf("closed %d\\n", id); got += id; }
void plain() { printf("plain\\n"); }
void event(Int_t e, Int_t x, Int_t y, TObject *o) {
    printf("event %d %d %d %s\\n", e, x, y, o->GetName());
}
void one(Int_t e) { printf("one %d\\n", e); }
void cleared(TVirtualPad *p) { printf("cleared %s\\n", p->GetName()); }
"""


@pytest.fixture
def run(capsys):
    """What a macro with the slots above prints, and what it says on the error stream."""

    def ran(body: str) -> tuple[list[str], str]:
        lines = SLOTS + 'void sig() { TCanvas *c = new TCanvas("c0", "t", 300, 300);' + body + "}"
        run_source(lines, "sig.C")
        said = capsys.readouterr()
        return said.out.splitlines(), said.err

    return ran


def test_a_canvas_says_it_is_closed_when_told_to_when_closed_and_when_deleted(run):
    out, _ = run(
        """
        printf("%d\\n", c->Connect("Closed()", 0, 0, "closed(Int_t=3)"));
        c->Connect("Closed()", 0, 0, "plain()");
        c->Emit("Closed()");
        printf("%d\\n", c->Disconnect("Closed()", 0, "plain()"));
        c->Close(); delete c; printf("%d\\n", got);
        """
    )
    assert out == ["1", "closed 3", "plain", "1", "closed 3", "closed 3", "9"]


def test_a_signal_or_a_slot_there_is_none_of_is_roots_error(run):
    out, err = run(
        """
        printf("%d\\n", c->Connect("Nothing()", 0, 0, "plain()"));
        printf("%d\\n", c->Connect("Closed()", 0, 0, "nofunc()"));
        printf("%d\\n", c->Connect("Closed()", "TCanvas", c, "NoMethod()"));
        """
    )
    assert out == ["0", "0", "0"]
    assert err == (
        "Error in <TQObject::CheckConnectArgs>: signal TCanvas::Nothing() does not exist\n"
        "Error in <TQObject::CheckConnectArgs>: slot nofunc() does not exist\n"
        "Error in <TQObject::CheckConnectArgs>: slot TCanvas::NoMethod() does not exist\n"
    )


def test_a_slot_is_given_as_many_of_the_signals_arguments_as_it_takes(run):
    out, _ = run(
        """
        const char *signal = "ProcessedEvent(Int_t, Int_t, Int_t, TObject*)";
        c->Connect(signal, 0, 0, "event(Int_t,Int_t,Int_t,TObject*)");
        c->Connect(signal, 0, 0, "one(Int_t)");
        c->ProcessedEvent(1, 2, 3, c);
        c->Connect("Cleared(TVirtualPad*)", 0, 0, "cleared(TVirtualPad*)");
        c->Clear();
        """
    )
    assert out == ["event 1 2 3 c0", "one 1", "cleared c0"]


def test_modified_is_said_once_until_the_pad_is_drawn_again():
    heard: list[str] = []

    class Ears:
        def changed(self) -> None:
            heard.append("changed")

    canvas = ROOT.TCanvas("c1", "t", 300, 300)
    canvas.Update()
    ears = Ears()
    assert canvas.Connect("Modified()", "Ears", ears, "changed()")
    canvas.Modified()
    canvas.Modified()
    assert heard == ["changed"]
    canvas.Update()
    canvas.Modified()
    assert heard == ["changed"] * 2
    assert canvas.Disconnect("Closed()") is False
    assert canvas.Disconnect("Modified()", object()) is False
    assert canvas.Disconnect(None, ears) is True
    assert canvas.Disconnect() is False


@pytest.mark.parametrize("name", ["RangeChanged", "RangeAxisChanged", "Resized", "UnZoomed"])
def test_a_pad_may_be_told_to_say_any_of_its_signals(name):
    heard: list[str] = []
    pad = ROOT.TPad("p", "p", 0, 0, 1, 1)
    pad.Connect(f"{name}()", "list", heard, "clear()")
    heard.append("not yet")
    getattr(pad, name)()
    assert heard == []


def test_a_range_given_to_a_pad_is_said_to_have_changed():
    heard = ["not yet"]
    pad = ROOT.TPad("p", "p", 0, 0, 1, 1)
    pad.Connect("RangeChanged()", "list", heard, "clear()")
    pad.Range(0, 0, 2, 2)
    assert heard == []


@pytest.mark.parametrize(
    ("name", "signature", "sent"),
    [
        ("Picked", "Picked(TPad*,TObject*,Int_t)", ("pad", "obj", 1)),
        ("Selected", "Selected(TVirtualPad*,TObject*,Int_t)", ("pad", "obj", 1)),
        ("Highlighted", "Highlighted(TVirtualPad*,TObject*,Int_t,Int_t)", ("pad", "obj", 1, 2)),
    ],
)
def test_what_the_mouse_did_is_said_with_what_it_did_it_to(name, signature, sent):
    class Ears:
        def heard(self, *given: object) -> None:
            self.given = given

    ears = Ears()
    canvas = ROOT.TCanvas("c2", "t", 300, 300)
    slot = signature.replace(name, "heard")
    assert canvas.Connect(signature, "Ears", ears, slot)
    getattr(canvas, name)(*sent)
    assert ears.given == sent
