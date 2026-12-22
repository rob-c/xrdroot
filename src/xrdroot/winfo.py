"""Harvested ROOT 6.40 streamer schema registry backed by standalone ``pyrootfile.winfo``."""

from __future__ import annotations

from pyrootfile.winfo import (
    ARRAY_LAYOUTS as _ARRAY_LAYOUTS,
)
from pyrootfile.winfo import (
    INFOS,
    RULES,
    SUBVERSIONS,
    UNSTREAMED,
    WRITER,
    WRITER_VERSION,
    Element,
)
from pyrootfile.winfo import (
    _release as _release,
)

__all__ = [
    "ARRAY_LAYOUTS",
    "INFOS",
    "RULES",
    "SUBVERSIONS",
    "UNSTREAMED",
    "WRITER",
    "WRITER_VERSION",
    "Element",
]

#: TH1L, TH2L and TH3L use ROOT's signed 64-bit array. Keep the extra
#: layout local so importing the histogram writer leaves pyrootfile unchanged.
ARRAY_LAYOUTS: dict[str, tuple[int, int, tuple[Element, ...]]] = {
    **_ARRAY_LAYOUTS,
    "TArrayL64": (
        0x18E70794,
        1,
        (
            ("TStreamerBase", "TArray", "Abstract array base class", 0, 16, 0, 0,
             (0, _ARRAY_LAYOUTS["TArray"][0], 0, 0, 0), "BASE", (1,)),
            ("TStreamerBasicPointer", "fArray", "[fN] Array of fN long64s", 56, 8, 0, 0,
             (0, 0, 0, 0, 0), "Long64_t*", (1, "fN", "TArray")),
        ),
    ),
}
