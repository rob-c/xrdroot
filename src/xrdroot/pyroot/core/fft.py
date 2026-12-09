"""``TVirtualFFT``: pure-NumPy implementation of ROOT's FFT interface (R2C, C2R, C2C, R2R)."""

from __future__ import annotations

from typing import Any, ClassVar

import numpy as np

from .objects import TObject
from .refs import store

__all__ = ["TVirtualFFT"]


def _parse_sizes(ndim: int, n: Any) -> tuple[int, ...]:
    """Read ``ndim`` transform lengths from a C++ pointer/array, ``Cell``, or integer."""
    raw = getattr(n, "value", n)
    if isinstance(raw, (int, np.integer)):
        return (int(raw),)
    arr = np.asarray(raw, dtype=np.int64).reshape(-1)
    return tuple(int(arr[i]) for i in range(int(ndim)))


def _normalise_mode(option: str) -> str:
    """Extract the transform kind (``R2C``, ``C2R``, ``C2CFORWARD``, ``C2CBACKWARD``, ``R2R``)."""
    upper = option.upper()
    if "C2R" in upper:
        return "C2R"
    if "C2C" in upper:
        return "C2CBACKWARD" if "BACK" in upper else "C2CFORWARD"
    if "R2HC" in upper or "HC2R" in upper or "DHT" in upper or "R2R" in upper:
        return "R2R"
    return "R2C"


class TVirtualFFT(TObject):
    """``TVirtualFFT``: Fast Fourier Transform over NumPy ``np.fft``."""

    _current: ClassVar[TVirtualFFT | None] = None

    def __init__(self, sizes: tuple[int, ...], mode: str = "R2C", option: str = "") -> None:
        super().__init__()
        self._sizes = sizes
        self._mode = mode
        self._option = option
        total = int(np.prod(sizes)) if sizes else 0
        self._in_re = np.zeros(total, dtype=np.float64)
        self._in_im = np.zeros(total, dtype=np.float64)
        self._out: np.ndarray[Any, Any] = np.zeros(total, dtype=np.complex128)

    @classmethod
    def GetCurrentTransform(cls) -> TVirtualFFT | None:
        """``GetCurrentTransform()``: the active transform, or ``None``."""
        return cls._current

    @classmethod
    def SetTransform(cls, fft: Any) -> None:
        """``SetTransform(fft)``: set or clear (``None``) the current global transform."""
        cls._current = fft

    @classmethod
    def FFT(
        cls, ndim: int, n: Any, option: Any = "R2C", in_data: Any = None
    ) -> TVirtualFFT:
        """``TVirtualFFT::FFT(ndim, n, option)``: create and register a new transform."""
        sizes = _parse_sizes(int(ndim), n)
        opt = str(option or "R2C")
        made = cls(sizes, _normalise_mode(opt), opt)
        if in_data is not None:
            made.SetPoints(in_data)
        cls._current = made
        return made

    @classmethod
    def SineCosine(cls, ndim: int, n: Any, r2rkind: Any = None, option: Any = "") -> TVirtualFFT:
        """``TVirtualFFT::SineCosine``: real-to-real transform container."""
        del r2rkind
        sizes = _parse_sizes(int(ndim), n)
        made = cls(sizes, "R2R", str(option or ""))
        cls._current = made
        return made

    def GetN(self) -> tuple[int, ...]:
        """Dimensions of this transform."""
        return self._sizes

    def GetType(self) -> str:
        """Transform kind string (e.g. ``'R2C'``)."""
        return self._mode

    def SetPoints(self, data: Any) -> None:
        """Set all real input points from a flat buffer or sequence."""
        arr = np.asarray(data, dtype=np.float64).reshape(-1)
        count = min(arr.size, self._in_re.size)
        self._in_re[:count] = arr[:count]

    def SetPoint(self, ipoint: Any, re: float, im: float = 0.0) -> None:
        """Set one input point (flat index or coordinate tuple)."""
        idx = int(ipoint) if isinstance(ipoint, (int, np.integer)) else int(
            np.ravel_multi_index(tuple(int(v) for v in ipoint), self._sizes)
        )
        self._in_re[idx] = float(re)
        self._in_im[idx] = float(im)

    def SetPointsComplex(self, re: Any, im: Any) -> None:
        """Set complex input points from separate real and imaginary arrays."""
        re_arr = np.asarray(re, dtype=np.float64).reshape(-1)
        im_arr = np.asarray(im, dtype=np.float64).reshape(-1)
        count = min(re_arr.size, im_arr.size, self._in_re.size)
        self._in_re[:count] = re_arr[:count]
        self._in_im[:count] = im_arr[:count]

    def Transform(self) -> None:
        """Execute the configured FFT using NumPy (matching FFTW's unnormalised convention)."""
        if not self._sizes:
            return
        if self._mode == "R2C":
            self._out = np.fft.fftn(self._in_re.reshape(self._sizes)).reshape(-1)
        elif self._mode == "C2R":
            grid = (self._in_re + 1j * self._in_im).reshape(self._sizes)
            scaled = (np.fft.ifftn(grid) * self._in_re.size).real
            self._out = scaled.astype(np.complex128).reshape(-1)
        elif self._mode == "C2CBACKWARD":
            grid = (self._in_re + 1j * self._in_im).reshape(self._sizes)
            self._out = (np.fft.ifftn(grid) * self._in_re.size).reshape(-1)
        elif self._mode == "C2CFORWARD":
            grid = (self._in_re + 1j * self._in_im).reshape(self._sizes)
            self._out = np.fft.fftn(grid).reshape(-1)
        else:
            self._out = np.fft.fftn(self._in_re.reshape(self._sizes)).real.astype(
                np.complex128
            ).reshape(-1)

    def GetPoints(self, data: Any, from_input: bool = False) -> None:
        """Copy real output (or input) values into ``data``."""
        src = self._in_re if from_input else self._out.real
        for i in range(min(len(data), src.size)):
            data[i] = float(src[i])

    def GetPointReal(self, ipoint: Any, from_input: bool = False) -> float:
        """Return one real output (or input) point."""
        src = self._in_re if from_input else self._out.real
        idx = int(ipoint) if isinstance(ipoint, (int, np.integer)) else int(
            np.ravel_multi_index(tuple(int(v) for v in ipoint), self._sizes)
        )
        return float(src[idx])

    def GetPointsComplex(self, re: Any, im: Any, from_input: bool = False) -> None:
        """Copy real and imaginary parts into ``re`` and ``im`` buffers."""
        re_src = self._in_re if from_input else self._out.real
        im_src = self._in_im if from_input else self._out.imag
        count = min(len(re), len(im), re_src.size)
        for i in range(count):
            re[i] = float(re_src[i])
            im[i] = float(im_src[i])

    def GetPointComplex(
        self, ipoint: Any, re: Any, im: Any, from_input: bool = False
    ) -> tuple[float, float]:
        """Store one complex point into out-refs ``re`` and ``im`` and return ``(re, im)``."""
        idx = int(ipoint) if isinstance(ipoint, (int, np.integer)) else int(
            np.ravel_multi_index(tuple(int(v) for v in ipoint), self._sizes)
        )
        rval = float(self._in_re[idx] if from_input else self._out.real[idx])
        ival = float(self._in_im[idx] if from_input else self._out.imag[idx])
        store(re, rval)
        store(im, ival)
        return rval, ival


def _component(values: np.ndarray[Any, Any], option: str) -> np.ndarray[Any, Any]:
    """Select the requested FFT output component (``RE``, ``IM``, ``MAG``, or ``PH``)."""
    upper = option.upper()
    if "PH" in upper:
        return np.angle(values)
    if "IM" in upper:
        return values.imag
    if "RE" in upper:
        return values.real
    return np.abs(values)


def transform_histo(fft: TVirtualFFT, h_output: Any = None, option: Any = "RE") -> Any:
    """``TH1::TransformHisto(fft, h_output, option)``: copy FFT output into a 1-D histogram."""
    from .hists import TH1D

    opt = str(option or "RE")
    data = _component(fft._out, opt)
    n = data.size
    if h_output is None:
        out = TH1D(f"out_{opt.lower()}", f"out_{opt.lower()}", n, 0.0, float(n))
    else:
        out = h_output
    for i in range(min(n, out.GetNbinsX())):
        out.SetBinContent(i + 1, float(data[i]))
    return out


def fft_histogram(hist: Any, h_output: Any = None, option: Any = "MAG") -> Any:
    """``TH1::FFT(h_output, option)``: 1-D real-to-complex FFT of bin contents."""
    n = int(hist.GetNbinsX())
    opt = str(option or "MAG")
    current = TVirtualFFT.GetCurrentTransform()
    if current is not None and current.GetN() == (n,) and "K" not in opt.upper():
        fft = current
    else:
        fft = TVirtualFFT.FFT(1, n, "R2C")
    fft.SetPoints([float(hist.GetBinContent(i + 1)) for i in range(n)])
    fft.Transform()
    return transform_histo(fft, h_output, opt)
