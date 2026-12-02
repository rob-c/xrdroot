"""A loop over a reader's four-vectors filling histograms, filled at once, keeps every bit."""
from __future__ import annotations

import numpy as np
import pytest

from xrdroot import pyroot as ROOT
from xrdroot.cppstd.arith import fdiv, idiv
from xrdroot.pycint import translate
from xrdroot.pycint.execute import run_source
from xrdroot.pycint.runtime import Cell, arrayfill
from xrdroot.pycint.runtime.arrayfill import fill_reader_array_histograms
from xrdroot.pyroot.trees.reader import TTreeReaderArray

#: How many tracks each entry has: none in the first, so that a step can be empty.
COUNTS = (0, 3, 1, 4, 0, 2, 5, 1)


def _tracks(entry, count):
    """An entry's tracks: a track at rest, so that ``1 / Pt()`` is infinite, and a negative
    zero, so that it is minus infinity; the rest spread over the histograms' ranges."""
    made = []
    for k in range(count):
        x = -0.0 if (entry, k) == (3, 0) else (entry - 3.5) * 0.73 + k * 1.37
        y = 0.0 if (entry, k) == (6, 1) else (k - 1.5) * 1.91 - entry * 0.11
        made.append(ROOT.Math.XYZTVector(0.0 if (entry, k) == (6, 1) else x, y, k * 0.6, 9.0))
    return made


@pytest.fixture
def tree(tmp_path):
    path = str(tmp_path / 'tracks.root')
    many = ROOT.std.vector['ROOT::Math::XYZTVector']()
    pair = np.zeros(2, 'f')
    with ROOT.TFile(path, 'RECREATE'):
        made = ROOT.TTree('events', '')
        made.Branch('tracks', 'std::vector<ROOT::Math::XYZTVector>', Cell(many))
        made.Branch('pair', pair, 'pair[2]/F')
        for entry, count in enumerate(COUNTS):
            many.clear()
            for track in _tracks(entry, count):
                many.push_back(track)
            made.Fill()
        made.Write()
    with ROOT.TFile.Open(path) as handle:
        yield handle.Get('events')


def _histograms():
    return (ROOT.TH1F('pt', '', 10, 0., 5.), ROOT.TH2F('pxpy', '', 6, -3., 3., 5, -4., 4.),
            ROOT.TH1D('pz', '', 4, 0., 2.))


def _asked(track):
    return ((track.Pt(), fdiv(1.0, track.Pt())), (track.Px(), -track.Py() * 2 + 0.5),
            (track.Pz(), 2))


def _same(actual, expected):
    assert actual._xrd._cells().tobytes() == expected._xrd._cells().tobytes()
    assert ([float(x).hex() for x in actual.GetStats()]
            == [float(x).hex() for x in expected.GetStats()])
    assert actual.GetEntries() == expected.GetEntries()
    assert actual.GetSumw2N() == expected.GetSumw2N()


def _reader(tree, bounds=(0, -1)):
    reader = ROOT.TTreeReader(tree)
    reader.SetEntriesRange(*bounds)
    return reader, ROOT.TTreeReaderArray['ROOT::Math::PxPyPzEVector'](reader, 'tracks')


def test_a_readers_array_of_four_vectors_hands_the_loop_four_vectors(tree):
    reader, tracks = _reader(tree)
    reader.SetEntry(3)
    held = list(tracks)
    assert [type(track).__name__ for track in held] == ['PxPyPzEVector'] * 4
    assert [track.Px() for track in held] == [track.Px() for track in _tracks(3, 4)]


@pytest.mark.parametrize('step', [1, 3, 100])
@pytest.mark.parametrize('bounds', [(0, -1), (2, 7), (3, 3)])
def test_a_loop_over_four_vectors_filled_at_once_keeps_every_bit_and_where_the_reader_is(
        tree, monkeypatch, step, bounds):
    monkeypatch.setattr(arrayfill, 'STEP', step)
    expected, actual = _histograms(), _histograms()
    walked, tracks = _reader(tree, bounds)
    while walked.Next():
        for track in tracks:
            for histogram, arguments in zip(expected, _asked(track), strict=True):
                histogram.Fill(*arguments)
    last = (walked.GetCurrentEntry(), tree.GetReadEntry())
    batched, others = _reader(tree, bounds)
    assert fill_reader_array_histograms(batched, others, actual, _asked)
    for one, other in zip(actual, expected, strict=True):
        _same(one, other)
    assert (batched.GetCurrentEntry(), tree.GetReadEntry()) == last
    assert not batched.Next()


def test_a_reader_part_way_through_fills_only_the_tracks_left(tree):
    reader, tracks = _reader(tree)
    for _ in range(4):
        reader.Next()
    filled = _histograms()
    assert fill_reader_array_histograms(reader, tracks, filled, _asked)
    assert filled[2].GetEntries() == sum(COUNTS[4:])


def test_only_the_coordinates_the_fills_ask_for_are_read(tree):
    reader, tracks = _reader(tree)
    read = arrayfill._prepared(reader, tracks, _histograms(), _asked)
    assert read == {0: 'tracks.fCoordinates.fX', 1: 'tracks.fCoordinates.fY',
                    2: 'tracks.fCoordinates.fZ'}


def test_fills_of_numbers_alone_fill_once_for_every_element(tree):
    reader, tracks = _reader(tree)
    filled = _histograms()
    assert fill_reader_array_histograms(reader, tracks, filled,
                                        lambda track: ((1.5,), (2, -3.), (0.5, 4)))
    assert [histogram.GetEntries() for histogram in filled] == [sum(COUNTS)] * 3
    assert filled[2].GetBinContent(2) == 4 * sum(COUNTS)


def _refused(reader, tracks, histograms=None, asked=_asked):
    """The batch declines, and neither the reader nor a histogram has moved."""
    histograms = _histograms() if histograms is None else histograms
    before = (reader.GetCurrentEntry(), [histogram.GetEntries() for histogram in histograms])
    assert not fill_reader_array_histograms(reader, tracks, histograms, asked)
    assert (reader.GetCurrentEntry(), [histogram.GetEntries() for histogram in histograms]) \
        == before


def test_a_reader_with_no_tree_or_a_list_of_entries_is_left_to_the_loop(tree):
    tracks = _reader(tree)[1]
    _refused(ROOT.TTreeReader(), tracks)
    chosen = ROOT.TEntryList('chosen', '')
    chosen.Enter(1)
    listed = ROOT.TTreeReader(tree, None, chosen)
    _refused(listed, ROOT.TTreeReaderArray['ROOT::Math::PxPyPzEVector'](listed, 'tracks'))


def test_an_array_that_is_not_the_readers_four_vectors_is_left_to_the_loop(tree, monkeypatch):
    reader, tracks = _reader(tree)
    _refused(reader, _reader(tree)[1])
    _refused(reader, ROOT.TTreeReaderValue['float'](reader, 'pair'))
    _refused(reader, ROOT.TTreeReaderArray['float'](reader, 'pair'))

    class Reversed(TTreeReaderArray):
        def __iter__(self):
            return reversed(list(super().__iter__()))

    _refused(reader, Reversed(reader, 'tracks'))
    monkeypatch.setattr(arrayfill, 'find_class', lambda name: object)
    _refused(reader, tracks)
    monkeypatch.undo()
    monkeypatch.setattr(tree, '_leaf_info', lambda name: None)
    _refused(reader, tracks)


def test_a_histogram_the_batch_would_not_fill_as_the_loop_does_is_left_to_the_loop(tree):
    reader, tracks = _reader(tree)
    one = _histograms()
    _refused(reader, tracks, (one[0], one[1], one[0]))
    _refused(reader, tracks, (ROOT.TH1I('counts', '', 10, 0., 5.), *one[1:]))
    _refused(reader, tracks, (ROOT.TH1F('ranged', '', 10, 0., 0.), *one[1:]))
    _refused(reader, tracks, (ROOT.TH1F('edges', '', 2, np.array([0., 1., 5.])), *one[1:]))
    full = ROOT.TH1F('full', '', 10, 0., 5.)
    full.SetEntries(2.0**53)
    _refused(reader, tracks, (full, *_histograms()[1:]))
    listed = ROOT.TH1F('listed', '', 10, 0., 5.)
    listed._xrd.axes = list(listed._xrd.axes)
    _refused(reader, tracks, (listed, *_histograms()[1:]))


@pytest.mark.parametrize('asked', [
    lambda track: ((track.M(),), (track.Px(), track.Py()), (track.Pz(),)),
    lambda track: ((track.Pt(), 1., 2.), (track.Px(), track.Py()), (track.Pz(),)),
    lambda track: (('pt',), (track.Px(), track.Py()), (track.Pz(),)),
    lambda track: ((np.arange(0),), (track.Px(), track.Py()), (track.Pz(),)),
    lambda track: ((idiv(1, 0),), (track.Px(), track.Py()), (track.Pz(),)),
])
def test_a_question_no_column_answers_or_a_fill_of_the_wrong_things_is_left_to_the_loop(
        tree, asked):
    _refused(*_reader(tree), asked=asked)


SOURCE = """
#include "TTreeReader.h"
#include "TTreeReaderArray.h"
#include "Math/Vector4D.h"
void fill(TTreeReader &reader, TH1F *pt, TH2F *pxpy, TH1D *pz) {
   TTreeReaderArray<ROOT::Math::PxPyPzEVector> tracks(reader, "tracks");
   while (reader.Next()) {
      for (TRACK : tracks) {
         pt->Fill(track.Pt(), 1. / track.Pt());
         pxpy->Fill(track.Px(), -track.Py() * 2 + 0.5);
         pz->Fill(track.Pz(), 2);
      }
   }
}
"""


@pytest.mark.parametrize('declared', ['auto &&track', 'const ROOT::Math::PxPyPzEVector &track'])
def test_the_translation_tries_the_batch_and_keeps_the_loop_behind_it(tree, declared):
    source = SOURCE.replace('TRACK', declared)
    written = translate(source, 'fill.C')
    assert ('if not fill_reader_array_histograms(reader, tracks, (pt, pxpy, pz, ), lambda '
            in written)
    assert 'while reader.Next():' in written
    filled, expected = _histograms(), _histograms()
    run_source(source, 'fill.C', (ROOT.TTreeReader(tree), *filled), root=ROOT)
    walked, tracks = _reader(tree)
    while walked.Next():
        for track in tracks:
            for histogram, arguments in zip(expected, _asked(track), strict=True):
                histogram.Fill(*arguments)
    for one, other in zip(filled, expected, strict=True):
        _same(one, other)


@pytest.mark.parametrize('loop', [
    'while (reader.Next()) { for (auto &&t : tracks) h->Fill(t.Pt()); ++count; }',
    'while (reader.Next()) for (auto &&t : *ptr) h->Fill(t.Pt());',
    'while (reader.Next()) for (auto [a, b] : pairs) h->Fill(a);',
    'while (reader.Next()) for (auto &&t : tracks) ++count;',
    'while (reader.Next()) for (auto &&t : tracks) {}',
    'while (reader.Next()) {}',
    'while (reader.Next()) for (auto &&t : tracks) h->Fill(t.Pt(), 1., 2., 3.);',
    'while (reader.Next()) for (auto &&t : tracks) t.Fill(1.);',
    'while (reader.Next()) for (auto &&t : tracks) h->Fill(t.Pt() > 1.);',
    'while (reader.Next()) for (auto &&t : tracks) h->Fill(!t.Pt());',
    'while (reader.Next()) for (auto &&t : tracks) h->Fill(t.Pt(1));',
    'while (reader.Next()) for (auto &&t : tracks) h->Fill(t.template Get<0>());',
    'while (reader.Next()) for (auto &&t : tracks) h->Fill(other.Pt());',
    'while (reader.Next()) for (auto &&t : tracks) h->Fill(count);',
    'while (reader.Next()) for (auto &&t : tracks) h->Fill("t");',
    'while (reader.Next()) for (auto &&t : tracks) h->Fill(-count);',
    'while (other.Pt()) for (auto &&t : tracks) h->Fill(t.Pt());',
])
def test_any_other_loop_over_an_array_is_written_as_it_is(loop):
    source = ('#include <utility>\n#include <vector>\nstruct Other { double Pt(); };\n'
              'void fill(TTreeReader &reader, TH1F *h, std::vector<double> *ptr) {\n'
              '   TTreeReaderArray<ROOT::Math::PxPyPzEVector> tracks(reader, "tracks");\n'
              '   std::vector<std::pair<int, int>> pairs; Other other; int count = 0;\n'
              f'   {loop}\n}}\n')
    assert 'fill_reader_array_histograms' not in translate(source, 'fill.C')


def test_what_an_element_is_asked_may_be_any_arithmetic_of_numbers_and_its_answers():
    source = ('void fill(TTreeReader &reader, TH1F *h) {\n'
              '   TTreeReaderArray<ROOT::Math::PxPyPzEVector> tracks(reader, "tracks");\n'
              '   while (reader.Next()) for (auto &&t : tracks) '
              'h->Fill(+t.Px() - 2 * t.Py() / 3.5, -1);\n}\n')
    assert 'fill_reader_array_histograms' in translate(source, 'fill.C')
