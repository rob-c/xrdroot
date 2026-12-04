"""C's floating division, ``<cmath>`` of an ``RVec``, ``ofstream``, ``R__ASSERT`` and ``*list``.

``b1 / b2`` with ``b2`` zero is an infinity in C++, not an exception (df004);
``exp(v)`` of an ``RVec`` is an ``RVec`` of each element's (vo002);
``std::ofstream`` writes a file as ``cout`` writes the screen (rf102);
``R__ASSERT`` is ROOT's ``assert``; ``*tree->GetListOfBranches()`` is the
list itself, which a range-for walks (df007).
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from cintfake import fake
from xrdroot.pycint import runtime as rt
from xrdroot.pycint.execute import run_source
from xrdroot.pycxx.errors import MacroError


def block(capsys: pytest.CaptureFixture[str], body: str) -> str:
    run_source("{\n" + body + "\n}\n", "t.C", (), root=fake())
    return capsys.readouterr().out


def test_a_floating_division_by_zero_is_ieees_infinity_or_nan(
    capsys: pytest.CaptureFixture[str],
) -> None:
    text = block(capsys, 'double a = 1.5; int z = 0; double n = 0; printf("%g %g %g %g\\n", '
                 "a / z, -a / z, n / z, a / 2);")  # fmt: skip
    assert text == "inf -inf nan 0.75\n"
    assert rt.fdiv(1.0, -0.0) == -math.inf
    assert math.isnan(rt.fdiv(math.nan, 0.0))
    assert rt.div(3.0, 0) == math.inf
    assert rt.fdiv(np.array([1.0, 2.0]), 2.0).tolist() == [0.5, 1.0]


def test_cmath_of_an_rvec_is_each_elements_in_an_rvec_of_the_promoted_type() -> None:
    from xrdroot.pyroot.rdf.rvec import RVec

    floats = RVec["float"]([1.0, 4.0])
    root = rt.sqrt(floats)
    assert root.__cpp_name__ == "ROOT::VecOps::RVec<float>" and root.data().tolist() == [1, 2]
    ints = RVec["int"]([1, 2])
    assert rt.exp(ints).__cpp_name__ == "ROOT::VecOps::RVec<double>"
    assert rt.exp(ints).data().tolist() == [math.exp(1), math.exp(2)]
    assert rt.log(RVec["double"]([1.0, 0.0])).data().tolist() == [0.0, -math.inf]
    assert rt.pow(np.array([2.0, 3.0]), 2).tolist() == [4.0, 9.0]
    with pytest.raises(TypeError):
        rt.sqrt(object())


def test_an_ofstream_writes_a_file_as_cout_writes_and_adds_to_one_asked_to(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = (tmp_path / "out.txt").as_posix()
    block(capsys, f'std::ofstream os("{path}"); os << 1.5 << " " << 2 << std::endl; os.close();')
    stream = rt.ofstream(path, "std::ios::app")
    assert stream.is_open()
    stream << "more" << rt.endl
    stream.flush()
    stream.close()
    assert Path(path).read_text() == "1.5 2\nmore\n"
    unopened = rt.ofstream()
    assert not unopened.is_open() and unopened.flush() is unopened
    unopened << 1  # C++'s failbit: discarded, never raised
    unopened.close()


def test_an_ofstream_that_cannot_open_discards_its_writes_as_failbit_does(
    tmp_path: Path,
) -> None:
    """A stream on a path it cannot open sets failbit and every ``<<`` is a no-op, never an
    exception - ROOT's own tests open twenty-six log streams into ``../logs/`` and rely on
    the silence, whether the build made the directory or not."""
    stream = rt.ofstream(str(tmp_path / "no" / "such" / "dir" / "x.log"))
    assert not stream.is_open()
    stream << 1.5 << " text" << rt.endl
    assert stream.flush() is stream
    stream.close()
    stream._destruct()
    assert not (tmp_path / "no").exists()


def test_r_assert_is_an_assert(capsys: pytest.CaptureFixture[str]) -> None:
    assert block(capsys, 'R__ASSERT(1 == 1); printf("ok\\n");') == "ok\n"
    with pytest.raises(MacroError, match="AssertionError"):
        block(capsys, "R__ASSERT(1 == 2);")


def test_dereferencing_a_root_list_gives_the_list_and_a_c_array_its_first() -> None:
    from xrdroot.pyroot.trees._base import ListOf

    listed = ListOf([1, 2])
    assert rt.deref(listed) is listed
    assert rt.deref([7, 8]) == 7


def test_vdts_fast_functions_are_there_as_a_root_built_with_vdt_has_them(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """vo002 takes its ``#ifdef R__HAS_VDT`` branch, as ROOT's releases do."""
    text = block(capsys, "#ifdef R__HAS_VDT\nprintf(\"%g\\n\", fast_exp(1.0));\n#endif")
    assert text == "2.71828\n"
    assert rt.fast_log(1.0) == 0.0 and rt.fast_atan(0.0) == 0.0


def test_time_is_cs_seconds_since_1970_stored_where_it_is_asked_to_be(
    capsys: pytest.CaptureFixture[str],
) -> None:
    import time

    before = int(time.time())
    text = block(capsys, 'long t = 0; long u = time(0); time(&t); printf("%d\\n", t >= u);')
    assert text == "1\n" and rt.c_time() >= before
    cell = rt.Cell(0)
    assert rt.c_time(cell) == cell.value >= before


def test_an_ofstream_is_closed_as_the_scope_it_was_made_in_ends(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """C++'s ``std::ofstream`` writes through a buffer that its destructor closes, so a program
    that writes a file in one scope and reads it back in the same run reads it - ROOT's own
    ``dictgen_base`` writes a header and then loads it. Measured against the oracle: ROOT prints
    ``read=[hello]`` for the same macro, and this kit printed ``read=[]`` before."""
    path = (tmp_path / "closed.txt").as_posix()
    source = (
        f'{{ std::ofstream out("{path}"); out << "hello\\n"; }}\n'
        f'std::ifstream in("{path}"); std::string line; std::getline(in, line);\n'
        'printf("read=[%s]\\n", line.c_str());'
    )
    assert block(capsys, source) == "read=[hello]\n"


def test_a_header_a_pragma_extra_include_names_is_translated_beside_the_macro() -> None:
    """``#pragma extra_include "myextra.h"`` is what rootcling reads into a dictionary and the
    compiler never sees; the library build here is that pass, so the header's ``f()`` is a name
    the session has - which is the whole of ROOT's ``dictgen_base``."""
    from xrdroot.pycint.library.translate import with_extra_includes

    source = '#ifdef __ROOTCLING__\n#pragma extra_include "myextra.h";\n#endif\nvoid a(){}\n'
    assert with_extra_includes(source).startswith('#include "myextra.h"\n#ifdef __ROOTCLING__')
    assert with_extra_includes("void a(){}\n") == "void a(){}\n"


def test_std_ios_names_the_open_modes_a_stream_is_given(tmp_path: Path) -> None:
    """``std::ios::in`` is the word a stream reads its mode from, and ``in`` is not a Python
    attribute - so the modes are answered by name, and one C++ has no mode for is refused."""
    assert (rt.ios.app, rt.ios.binary, getattr(rt.ios, "in")) == ("app", "binary", "in")
    assert repr(rt.ios) == "<class std::ios>"
    path = (tmp_path / "modes.txt").as_posix()
    first = rt.ofstream(path, rt.ios.out)
    first << "kept" << rt.endl
    first.close()
    added = rt.ofstream(path, rt.ios.app)
    added << "more" << rt.endl
    added.close()
    assert Path(path).read_text() == "kept\nmore\n"
    with pytest.raises(AttributeError, match="std::ios has no member 'nonesuch'"):
        assert rt.ios.nonesuch
