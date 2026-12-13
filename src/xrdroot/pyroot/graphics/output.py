"""``SaveAs``, ``Print`` and ``ProduceImage``: a pad as a picture, by the suffix of its name.

``.png``, ``.jpg``, ``.gif``, ``.svg``, ``.pdf``, ``.eps`` and ``.ps`` are
written by matplotlib at the canvas's size in pixels; a ``.c``, ``.cxx`` or
``.cpp`` name is a macro, written by :mod:`.macro`, which running draws the pad
again, and a ``.root`` one a file holding the pad itself. A PDF can be a book
of pages, as ROOT makes one: ``Print("book.pdf[")`` opens it and prints
nothing, ``Print("book.pdf")`` adds this pad as a page while it is open,
``"book.pdf("`` opens it with this pad as its first page, ``"book.pdf)"``
adds the last page and closes it, and ``"book.pdf]"`` closes it - an
option of ``Title:`` a page's title, its format the name's. Each picture is
announced on the standard error, as ROOT announces it.

The same picture without the line is :func:`produce`, which ``TWebCanvas::ProduceImage``
reaches - one file, at the pad's size or at the width and height a browser could be asked
for - and :func:`produce_pages`, the pages of one PDF that ``TWebCanvas::ProduceImages``
writes.

The pictures come out the same whichever matplotlib draws them: a GIF is
drawn as a PNG and handed to Pillow, which matplotlib requires, because
matplotlib before 3.11 writes no GIFs; and a book is begun only when its
first page comes, so one closed with none leaves no file, as matplotlib
3.10 and later leave it, rather than the empty one earlier releases kept
and warned about.
"""

from __future__ import annotations

import io
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ...errors import UnsupportedFeatureError
from ..binding import handlers

__all__ = ["BOOKS", "FORMATS", "PICTURES", "produce", "produce_pages", "save"]

#: The formats that would be a macro drawing the pad again, which ROOT's ``SaveAs`` writes.
MACRO = ("c", "cxx", "cpp")
#: The pictures written, by suffix, and the format matplotlib writes each in.
FORMATS = {
    "png": "png", "jpg": "jpg", "jpeg": "jpg", "gif": "gif", "bmp": "bmp", "svg": "svg",
    "pdf": "pdf", "eps": "eps", "ps": "ps", "tiff": "tiff", "tif": "tiff",
}  # fmt: skip
#: Those drawn by a ``TVirtualPS`` alone, with no ``TImage`` to hold the pixels.
VECTORS = ("svg", "pdf", "eps", "ps")
#: The PDF books open, by file name: ``None`` until a first page is added to one.
BOOKS: dict[str, Any] = {}


def _figure(pad: Any) -> Any:
    from .snapshot import model

    return model(pad).plot()


def _split(filename: str, option: str) -> tuple[str, str, str]:
    """The file's name, the format it is written in, and the bracket after its suffix."""
    bracket = filename[-1:] if filename[-1:] in ("[", "]", "(", ")") else ""
    name = filename[:-1] if bracket else filename
    suffix = Path(name).suffix.lstrip(".").lower()
    given = option.split("Title:")[0].strip() if "Title:" in option else option  # a page title
    wanted = (given or suffix).lower()
    if wanted in MACRO:
        return name, "macro", bracket
    if wanted == "root":
        return name, "root", bracket
    if wanted not in FORMATS:
        raise ValueError(
            f"a pad is saved as {', '.join(sorted(FORMATS))} or root; {filename!r} asks for "
            f"{wanted or 'no format'!r}, which this does not write"
        )
    return name, FORMATS[wanted], bracket


#: How each picture is written beyond its format: a JPEG as ``TASImage`` writes one, whose
#: quantisation tables are libjpeg's standard ones doubled - libjpeg's quality 25.
SAVED: dict[str, dict[str, Any]] = {"jpg": {"pil_kwargs": {"quality": 25}}}
#: The formats a picture of a pad is written in, which is what a name without a bracket says.
PICTURES = frozenset(FORMATS.values())


def _announce(what: str) -> None:
    print(f"Info in <TCanvas::Print>: {what}", file=sys.stderr)


def _filed(pad: Any, name: str) -> None:
    """``TDirectory::SaveObjectAs``: the pad alone in a file of its own, whatever was there
    before, and the current directory left as it was."""
    from ..core.directories import TDirectory
    from ..core.files import TFile

    handlers("TFile")
    with TDirectory.TContext():
        target = TFile(name, "RECREATE")
        target.WriteTObject(pad)
        target.Close()
    print(f"Info in <{pad.ClassName()}::SaveAs>: ROOT file {name} has been created",
          file=sys.stderr)  # fmt: skip


def save(pad: Any, filename: str, option: str = "") -> None:
    """Write ``pad`` to ``filename``, or add it to the book of that name, as ROOT does."""
    from matplotlib import rc_context

    from ...canvas.styles import DRAWING
    from . import gifs

    frame = gifs.asked(str(filename))
    if frame is not None:  # one more picture of an animation, which ROOT adds without a word
        if frame.name:
            gifs.append(_decoded(png_bytes(pad)), frame)
        return
    name, kind, bracket = _split(str(filename), str(option))
    if kind == "macro":
        from .macro import write

        write(pad, name)
        _announce(f"macro file {name} has been created")
        return
    if kind == "root":
        _filed(pad, name)
        return
    handlers("TVirtualPS")  # for the raster formats too, where it notes what is painted
    if kind not in VECTORS:
        handlers("TImage")
    with rc_context(DRAWING):  # text is drawn when saved, and drawn as ROOT's only so
        if kind == "pdf" and (bracket or name in BOOKS):
            _book(pad, name, bracket)
            return
        _pictured(_figure(pad), name, kind)
    _announce(f"{kind} file {name} has been created")


def produce(pad: Any, filename: str, width: int = 0, height: int = 0) -> None:
    """``TWebCanvas::ProduceImage``: the pad as a picture, and nothing announced.

    The picture is the one ``SaveAs`` writes - the same figure, the same format, the same
    bytes - because it is the same code: ROOT reaches a picture through a headless browser
    where this does through the renderer ``SaveAs`` uses. ``width`` and ``height`` ask for
    those many pixels instead of the pad's own size, which a browser can be asked for and a
    canvas's own ``SaveAs`` cannot. Announcing is ``SaveAs``'s: ROOT's line comes from
    ``TCanvas::Print``, and ``ProduceImage`` is the level below it.
    """
    from matplotlib import rc_context

    from ...canvas.styles import DRAWING

    name, kind, bracket = _split(str(filename), "")
    if bracket or kind not in PICTURES:
        asked = "a page of a book" if bracket else f"a {kind} file"
        raise UnsupportedFeatureError(
            "TWebCanvas::ProduceImage writes one picture to one file - "
            + ", ".join(sorted(PICTURES))
            + f" - and {str(filename)!r} names {asked}; TCanvas::SaveAs and TCanvas::Print write "
            "those, and ProduceImages writes the one document several pads are a page each of"
        )
    with rc_context(DRAWING):
        figure = _figure(pad)
        _sized(figure, int(width), int(height))
        _pictured(figure, name, kind)


def produce_pages(pads: Any, filename: str, width: int = 0, height: int = 0) -> None:
    """``TWebCanvas::ProduceImages``: a page for each pad, in the one PDF a browser writes.

    A picture format holds one picture, so several pads in one file are the pages of a PDF;
    a name that asks for anything else is refused rather than each pad's page overwriting
    the last.
    """
    from matplotlib import rc_context
    from matplotlib.backends.backend_pdf import PdfPages

    from ...canvas.styles import DRAWING

    name, kind, bracket = _split(str(filename), "")
    if kind != "pdf" or bracket:
        asked = "a page of a book" if bracket else "another format"
        raise UnsupportedFeatureError(
            "TWebCanvas::ProduceImages writes several pads as the pages of one PDF, and "
            f"{str(filename)!r} names {asked}; name the file .pdf, or produce each pad's "
            "picture with TWebCanvas::ProduceImage"
        )
    with rc_context(DRAWING), PdfPages(name) as book:
        for pad in pads:
            figure = _figure(pad)
            _sized(figure, int(width), int(height))
            book.savefig(figure)


def _sized(figure: Any, width: int, height: int) -> None:
    """``figure`` at ``width`` by ``height`` pixels, or at its own size unless both are given."""
    if width > 0 and height > 0:
        figure.set_size_inches(width / figure.dpi, height / figure.dpi)


def _pictured(figure: Any, name: str, kind: str) -> None:
    """``figure`` written to ``name`` as ``kind``: GIF/BMP via PNG and Pillow."""
    if kind in ("gif", "bmp"):
        _pil(figure, name, kind.upper())
    else:
        figure.savefig(name, format=kind, dpi=figure.dpi, **SAVED.get(kind, {}))


def png_bytes(pad: Any) -> bytes:
    """``pad`` drawn as ``SaveAs`` draws a PNG of it, as bytes, and nothing announced.

    A window repaints its pad every time the pad changes, and ROOT's window says
    nothing when it does; only a file written is reported.
    """
    return _png(lambda: _figure(pad))


def _png(drawn: Callable[[], Any]) -> bytes:
    from matplotlib import rc_context

    from ...canvas.styles import DRAWING

    with rc_context(DRAWING):
        figure = drawn()
        written = io.BytesIO()
        figure.savefig(written, format="png", dpi=figure.dpi)
    return written.getvalue()


def pixels(pad: Any) -> Any:
    """What painting ``pad`` into a picture leaves in it, as RGBA bytes, the top row first.

    ROOT paints at the canvas's pixels, whichever pad is painted. The first box painted makes
    the picture, as large as it needs to reach that box and filled with its colour; and that
    box is the pad's own. So a pad of a canvas has the pixels above it and to its left too.
    """
    import numpy as np

    from .colors import rgb_of
    from .snapshot import in_place

    if not pad.GetWw() or pad.mother is None:
        return np.array(_decoded(png_bytes(pad)).convert("RGBA"))
    whole = np.array(_decoded(_png(lambda: in_place(pad).plot())).convert("RGBA"))
    left, top = pad.UtoAbsPixel(0), pad.VtoAbsPixel(1)
    made = np.full_like(whole[: pad.VtoAbsPixel(0), : pad.UtoAbsPixel(1)], 255)
    made[..., :3] = np.rint(np.array(rgb_of(int(pad.members["fFillColor"]))) * 255)
    made[top:, left:] = whole[top : len(made), left : made.shape[1]]
    return made


def _decoded(png: bytes) -> Any:
    """A PNG's bytes as a Pillow image."""
    from PIL import Image

    return Image.open(io.BytesIO(png))


def _pil(figure: Any, name: str, pil_format: str) -> None:
    """Write ``figure`` via Pillow (``GIF`` or ``BMP``) from an in-memory PNG."""
    from PIL import Image

    drawn = io.BytesIO()
    figure.savefig(drawn, format="png", dpi=figure.dpi)
    drawn.seek(0)
    with Image.open(drawn) as image:
        image.save(name, format=pil_format)


def _book(pad: Any, name: str, bracket: str) -> None:
    """A page added to a book, or the book opened or closed, as the bracket says."""
    from matplotlib.backends.backend_pdf import PdfPages

    if bracket != "]" and name not in BOOKS:
        BOOKS[name] = None
    if bracket not in ("[", "]"):
        if BOOKS[name] is None:
            BOOKS[name] = PdfPages(name)
        BOOKS[name].savefig(_figure(pad))
        _announce(f"Current canvas added to pdf file {name}")
    if bracket in ("]", ")") and name in BOOKS:
        _close(BOOKS.pop(name))
        _announce(f"pdf file {name} has been closed")


def _close(book: Any) -> None:
    """Finish a book, if a page was ever added to it; one without is no file at all."""
    if book is not None:
        book.close()


def close_books() -> None:
    """Close every book still open, as ROOT does when it exits."""
    for name in list(BOOKS):
        _close(BOOKS.pop(name))
