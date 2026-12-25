"""What ``TBufferXML`` writes of an object whose own streamer ROOT has checked.

ROOT writes an object in its specialised layout as ``<Object class=…>`` around one element
per class: the class itself with the version its streamer info carries, then each base in an
element of its own with that base's version - or, for a base whose version it does not stamp,
its members as attributes of the element - and then the class's own members, each as ``v``,
as ``str`` for a ``TString``, or as the ``<Array>`` a pointer to basic types is written as.

A test that only read back what this kit wrote would pass on any document the kit made, so
the documents asserted here are the ones ROOT 6.40.04 wrote, transcribed from
``roottest/root/io/xml/PolyMarker.ref``, which ``runPolyMarker.C`` pins: a ``TPolyMarker3D``
of ten points whose ``TObject`` base is not its first and so goes out as attributes alone.
"""

from __future__ import annotations

import xrdroot.pyroot as ROOT
from xrdroot.pyroot.core import xmlbuffer

#: What ROOT 6.40.04's ``TBufferXML::ConvertToXML`` wrote for
#: ``roottest/root/io/xml/runPolyMarker.C``: ten points of a marker named ``TestMarker``.
POLY_MARKER = """<Object class="TPolyMarker3D">
  <TPolyMarker3D version="3">
    <TObject fUniqueID="0" fBits="1"/>
    <TAttMarker version="3">
      <fMarkerColor v="1"/>
      <fMarkerStyle v="1"/>
      <fMarkerSize v="1.000000e+00"/>
    </TAttMarker>
    <fN v="10"/>
    <fP>
      <Array>
        <Float_t v="0.000000e+00"/>
        <Float_t v="0.000000e+00"/>
        <Float_t v="0.000000e+00"/>
        <Float_t v="2.000000e+00"/>
        <Float_t v="3.000000e+00"/>
        <Float_t v="4.000000e+00"/>
        <Float_t v="4.000000e+00"/>
        <Float_t v="6.000000e+00"/>
        <Float_t v="8.000000e+00"/>
        <Float_t v="6.000000e+00"/>
        <Float_t v="9.000000e+00"/>
        <Float_t v="1.200000e+01"/>
        <Float_t v="8.000000e+00"/>
        <Float_t v="1.200000e+01"/>
        <Float_t v="1.600000e+01"/>
        <Float_t v="1.000000e+01"/>
        <Float_t v="1.500000e+01"/>
        <Float_t v="2.000000e+01"/>
        <Float_t v="1.200000e+01"/>
        <Float_t v="1.800000e+01"/>
        <Float_t v="2.400000e+01"/>
        <Float_t v="1.400000e+01"/>
        <Float_t v="2.100000e+01"/>
        <Float_t v="2.800000e+01"/>
        <Float_t v="1.600000e+01"/>
        <Float_t v="2.400000e+01"/>
        <Float_t v="3.200000e+01"/>
        <Float_t v="1.800000e+01"/>
        <Float_t v="2.700000e+01"/>
        <Float_t v="3.600000e+01"/>
      </Array>
    </fP>
    <fOption str=""/>
    <fName str="TestMarker"/>
  </TPolyMarker3D>
</Object>
"""

#: The same document for a marker with no point in it: an ``<Array>`` with nothing in it.
POLY_MARKER_WITHOUT_POINTS = """<Object class="TPolyMarker3D">
  <TPolyMarker3D version="3">
    <TObject fUniqueID="0" fBits="1"/>
    <TAttMarker version="3">
      <fMarkerColor v="1"/>
      <fMarkerStyle v="1"/>
      <fMarkerSize v="1.000000e+00"/>
    </TAttMarker>
    <fN v="0"/>
    <fP>
      <Array/>
    </fP>
    <fOption str=""/>
    <fName str="TPolyMarker3D"/>
  </TPolyMarker3D>
</Object>
"""


def _poly_marker():
    """The marker ``runPolyMarker.C`` makes: ten points at ``(n, 2n, 3n, 4n)``, named."""
    marker = ROOT.TPolyMarker3D(10)
    for n in range(10):
        marker.SetPoint(n, n * 2, n * 3, n * 4)
    marker.SetName("TestMarker")
    return marker


def _empty_marker():
    """A marker no point was ever given, which ROOT names after its class."""
    return ROOT.TPolyMarker3D()


def test_a_poly_marker_is_written_with_a_versioned_base_element():
    """The base that has a version of its own is an element of its own, and the one that has
    not is attributes of an element with nothing below it, as ROOT writes each of them."""
    assert xmlbuffer.TBufferXML.ConvertToXML(_poly_marker()) == POLY_MARKER


def test_a_poly_marker_written_is_read_back_as_the_marker_it_was():
    """Every member comes back where the class's streamer put it: a whole number as an
    ``int``, an ``%e`` float as its own value, the point array as numbers, and a ``TString``
    as the text in its ``str`` attribute - so writing it again is the same document."""
    read = xmlbuffer.TBufferXML.ConvertFromXML(POLY_MARKER)
    assert (read.GetName(), read.GetN(), read.GetMarkerColor()) == ("TestMarker", 10, 1)
    assert list(read.GetP()) == list(_poly_marker().GetP())
    assert xmlbuffer.TBufferXML.ConvertToXML(read) == POLY_MARKER


def test_a_marker_with_no_points_writes_an_empty_array_of_floats():
    """A pointer to basic types is written as its ``<Array>`` even when it points at nothing,
    so a marker with no point in it has one with nothing in it - and reads back as none."""
    empty = xmlbuffer.TBufferXML.ConvertToXML(_empty_marker())
    assert empty == POLY_MARKER_WITHOUT_POINTS
    assert xmlbuffer.TBufferXML.ConvertFromXML(empty).GetN() == 0


def test_a_number_alone_is_written_as_the_json_shaped_document():
    """A class this has no checked layout for is written as the JSON-shaped document: a
    number, which no class names, takes the same route and is one element of its own."""
    assert xmlbuffer.TBufferXML.ConvertToXML(5) == (
        '<?xml version="1.0"?>\n<root>\n  <Object type="int">5</Object>\n</root>\n'
    )


def test_a_base_written_with_no_members_of_its_own_leaves_the_record_as_it_was():
    """A base whose streamer info writes nothing - ``TQObject``, which a pad inherits and no
    streamer info describes - is an element with neither a value nor a name, and the members
    beside it are read as they were written."""
    xml = (
        '<Object class="TNamed"><TNamed version="1"><TQObject/>'
        '<fName str="kept"/><fTitle str=""/></TNamed></Object>'
    )
    read = xmlbuffer.TBufferXML.ConvertFromXML(xml)
    assert (read.GetName(), read.GetTitle()) == ("kept", "")


def test_an_object_element_with_no_class_element_below_it_is_a_class_with_no_members():
    """A member is an element of the class's; an ``<Object class=…>`` with nothing below it is
    the class's record with no member written in it, which is the class's own empty value."""
    read = xmlbuffer.TBufferXML.ConvertFromXML('<Object class="TNamed"/>')
    assert (read.GetName(), read.GetTitle()) == ("", "")
