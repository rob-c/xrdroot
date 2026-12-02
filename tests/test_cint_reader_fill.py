"""``while (reader.Next()) h->Fill(*value);`` filled at once keeps the loop's every bit."""
from __future__ import annotations

import numpy as np
import pytest

from xrdroot import pyroot as ROOT
from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime.ntuplefill import fill_reader_histogram

#: A tree of a float, a double, an int and an array of two floats per entry.
VALUES = np.array([-5., -4., -1.25, -.0, .1, 1.75, 4., 5.], dtype=np.float32)


@pytest.fixture
def tree(tmp_path):
    path = str(tmp_path / 'entries.root')
    with ROOT.TFile(path, 'RECREATE'):
        made = ROOT.TTree('events', '')
        x, d, n = np.zeros(1, 'f'), np.zeros(1, 'd'), np.zeros(1, 'i')
        pair = np.zeros(2, 'f')
        made.Branch('x', x, 'x/F')
        made.Branch('d', d, 'd/D')
        made.Branch('n', n, 'n/I')
        made.Branch('pair', pair, 'pair[2]/F')
        for value in VALUES:
            x[0], d[0], n[0], pair[:] = value, value * 3, int(value), (value, value)
            made.Fill()
        made.Write()
    with ROOT.TFile.Open(path) as handle:
        yield handle.Get('events')


def _histogram():
    return ROOT.TH1F('output', '', 8, -4., 4.)


def _same(actual, expected):
    assert actual._xrd._cells().tobytes() == expected._xrd._cells().tobytes()
    assert ([float(x).hex() for x in actual.GetStats()]
            == [float(x).hex() for x in expected.GetStats()])
    assert actual.GetEntries() == expected.GetEntries()


@pytest.mark.parametrize('branch', ['x', 'd', 'n'])
@pytest.mark.parametrize('bounds', [(0, -1), (2, 6), (3, 3)])
def test_a_reader_loop_filled_at_once_keeps_every_bit_and_where_the_reader_is(tree, branch, bounds):
    expected, actual = _histogram(), _histogram()
    walked, batched = ROOT.TTreeReader(tree), ROOT.TTreeReader(tree)
    for reader in (walked, batched):
        reader.SetEntriesRange(*bounds)
    kind = {'x': 'float', 'd': 'double', 'n': 'int'}[branch]
    one = ROOT.TTreeReaderValue[kind](walked, branch)
    other = ROOT.TTreeReaderValue[kind](batched, branch)
    while walked.Next():
        expected.Fill(one.__deref__())
    last = (walked.GetCurrentEntry(), tree.GetReadEntry())
    assert fill_reader_histogram(batched, actual, other)
    _same(actual, expected)
    assert (batched.GetCurrentEntry(), tree.GetReadEntry()) == last
    assert not batched.Next()


def test_a_reader_part_way_through_fills_only_what_is_left(tree):
    reader = ROOT.TTreeReader(tree)
    value = ROOT.TTreeReaderValue['float'](reader, 'x')
    reader.Next()
    reader.Next()
    filled = _histogram()
    assert fill_reader_histogram(reader, filled, value)
    assert filled.GetEntries() == len(VALUES) - 2


def test_what_is_not_one_number_into_one_plain_histogram_is_left_to_the_loop(tree):
    reader = ROOT.TTreeReader(tree)
    other = ROOT.TTreeReader(tree)
    value = ROOT.TTreeReaderValue['float'](reader, 'x')
    elsewhere = ROOT.TTreeReaderValue['float'](other, 'x')
    pair = ROOT.TTreeReaderArray['float'](reader, 'pair')
    assert not fill_reader_histogram(reader, _histogram(), elsewhere)
    assert not fill_reader_histogram(reader, _histogram(), pair)
    both = ROOT.TTreeReaderValue['float'](reader, 'pair')  # one value that is two numbers
    assert not fill_reader_histogram(reader, _histogram(), both)
    assert not fill_reader_histogram(reader, ROOT.TH2F('two', '', 2, 0., 1., 2, 0., 1.), value)
    assert not fill_reader_histogram(ROOT.TTreeReader(), _histogram(), value)
    chosen = ROOT.TEntryList('chosen', '')
    chosen.Enter(1)
    listed = ROOT.TTreeReader(tree, None, chosen)
    of_list = ROOT.TTreeReaderValue['float'](listed, 'x')
    assert not fill_reader_histogram(listed, _histogram(), of_list)
    assert reader.GetCurrentEntry() == -1


SOURCE = """
#include "TTreeReader.h"
void fill(TTreeReader &reader, TH1F *h) {
   TTreeReaderValue<Float_t> x(reader, "x");
   while (reader.Next()) {
      h->Fill(*x);
   }
}
"""


def test_the_translation_tries_the_batch_and_keeps_the_loop_behind_it(tree):
    written = translate(SOURCE, 'fill.C')
    assert 'if not fill_reader_histogram(reader, h, x):' in written
    assert 'while reader.Next():' in written
    filled = _histogram()
    run_source(SOURCE, 'fill.C', (ROOT.TTreeReader(tree), filled), root=ROOT)
    assert filled.GetEntries() == len(VALUES)


@pytest.mark.parametrize('loop', [
    'while (reader.Next()) { h->Fill(*x); h->Fill(*x); }',
    'while (reader.Next(1)) h->Fill(*x);',
    'while (other()) h->Fill(*x);',
    'while (reader.Next()) h->Fill(*x, 2.);',
    'while (reader.Next()) h->Fill(x);',
    'while (reader.Next()) h->Fill(*(&x));',
    'while (reader.Next()) h->Fill((*x)++);',
    'while (reader.Next()) ++count;',
    'while (int more = reader.Next()) h->Fill(*x);',
])
def test_any_other_while_loop_is_written_as_it_is(loop):
    source = ('bool other();\nvoid fill(TTreeReader &reader, TH1F *h) {\n'
              '   TTreeReaderValue<Float_t> x(reader, "x"); int count = 0;\n'
              f'   {loop}\n}}\n')
    assert 'fill_reader_histogram' not in translate(source, 'fill.C')
