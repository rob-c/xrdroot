"""The Python binding's pointer identity, type sizes and overload ordering."""

from __future__ import annotations

import ctypes
import gc
import weakref

import numpy as np
import pytest

import xrdroot.cppyy as cppyy
import xrdroot.pyroot as ROOT
from xrdroot.cppyy import ll
from xrdroot.cppyy.types import LowLevelView


def test_an_indirect_address_identifies_one_writable_pointer_slot() -> None:
    first, second = ROOT.TNamed("first", "one"), ROOT.TNamed("second", "two")
    direct = ll.as_ctypes(first)
    assert direct.value == id(first)
    assert cppyy.bind_object(direct, ROOT.TNamed) is first
    slot = cppyy.addressof(first, byref=True)
    indirect = ll.as_ctypes(first, byref=True)
    assert indirect.value == slot != direct.value
    handle = ctypes.cast(indirect, ctypes.POINTER(ctypes.c_void_p))
    assert handle[0] == direct.value == slot.value
    handle[0] = cppyy.addressof(second)
    assert cppyy.bind_object(slot, ROOT.TObject, cast=True) is second
    assert cppyy.addressof(first) == direct.value
    slot.value = 0
    assert slot.value == 0 and handle[0] is None
    assert not cppyy.bind_object(slot, "TNamed")


def test_an_integer_handle_is_valid_only_while_the_object_lives() -> None:
    class Item:
        pass

    value = Item()
    owner = weakref.ref(value)
    handle = cppyy.addressof(value)
    assert ROOT.BindObject(handle, Item) is value
    assert cppyy.bind_object(ROOT.addressof(value), Item) is value
    with pytest.raises(TypeError, match="cannot cast"):
        cppyy.bind_object(handle, ROOT.TNamed, cast=True)
    del value
    gc.collect()
    assert owner() is None
    with pytest.raises(TypeError, match="no object is known"):
        cppyy.bind_object(handle, Item)


def test_a_null_pointer_has_a_class_even_when_that_class_is_a_template() -> None:
    first = cppyy.bind_object(0, "::std::vector<int>")
    second = cppyy.bind_object(cppyy.nullptr, cppyy.gbl.std.vector["int"])
    assert first == second and first == cppyy.nullptr
    assert hash(first) == hash(second) == hash(cppyy.nullptr) == hash(0)
    assert first != cppyy.bind_object(0, "std::vector<double>")
    assert str(first) == repr(first)
    assert not hasattr(first, "__nonexistent__")
    with pytest.raises(ReferenceError, match="null"):
        first.size()
    with pytest.raises(TypeError, match=r"known C\+\+ class"):
        cppyy.bind_object(0, "MissingBindingClass")


def test_an_overload_must_be_best_across_all_the_arguments() -> None:
    class Base:
        pass

    class Middle(Base):
        pass

    class Derived(Middle):
        pass

    dispatch = cppyy.dispatch_overload
    assert dispatch([((Base,), lambda x: 1), ((Middle,), lambda x: 2)], Derived()) == 2
    assert dispatch([((float,), lambda x: 1), ((int,), lambda x: 2)], True) == 2
    assert dispatch([((object,), lambda x: 1), ((float,), lambda x: 2)], 3) == 2
    ambiguous = [((int, float), pytest.fail), ((float, int), pytest.fail)]
    for choices in (ambiguous, ambiguous[::-1], [ambiguous[0]] * 2):
        with pytest.raises(TypeError, match="ambiguous"):
            dispatch(choices, 2, 3)


def test_sizeof_uses_the_declared_layout_including_tail_padding() -> None:
    cppyy.cppdef("namespace BindingSizes { struct Row {char tag; double x; int ns[3];}; }")
    row = cppyy.gbl.BindingSizes.Row
    assert cppyy.sizeof(row) == cppyy.sizeof(row()) == 32
    assert cppyy.sizeof("BindingSizes::Row") == 32
    assert cppyy.sizeof("volatile BindingSizes::Row [4]") == 128
    assert cppyy.sizeof("short const&") == 2
    assert cppyy.sizeof("int [2][3]") == 24
    assert cppyy.sizeof("int*") == 8
    assert cppyy.sizeof(int) == 4 and cppyy.sizeof(np.float32) == 4


def test_typed_allocations_remain_valid_only_until_the_matching_release() -> None:
    memory = ll.malloc[int](3)
    assert isinstance(memory, LowLevelView)
    assert not memory.__cpp_array__ and memory.itemsize == 4
    view = ll.reinterpret_cast["int*"](memory)
    view[1] = 71
    assert memory[1] == 71
    with pytest.raises(TypeError, match="original"):
        ll.free(view)
    with pytest.raises(TypeError, match="array_delete"):
        ll.array_delete(memory)
    ll.free(memory)
    with pytest.raises(ReferenceError, match="released"):
        len(view)
    with pytest.raises(ReferenceError, match="released"):
        memory[0] = 9
    array = ll.array_new[int](3, managed=True)
    assert array.__cpp_array__ and array.__python_owns__
    array.__python_owns__ = False
    ll.array_delete(array)
    with pytest.raises(ReferenceError):
        array.reshape((3,))
    ll.free(None)


def test_low_level_casts_preserve_buffer_identity_and_reject_unknown_memory() -> None:
    for cast in ll.cast, ll.static_cast:
        assert type(cast[int](1.5)) is int
        assert type(cast[float](1)) is float
    null = ll.reinterpret_cast["int*"](0)
    assert len(null) == 0
    with pytest.raises(ReferenceError, match="null"):
        null[0] = 1
    with pytest.raises(ReferenceError, match="null"):
        null[0]
    data = np.arange(6, dtype=np.int32)
    assert ll.reinterpret_cast["int *"](data)[4] == 4
    for bad in [data[::2], np.empty(2, dtype=object), 555]:
        with pytest.raises(TypeError, match="contiguous numeric"):
            ll.reinterpret_cast["int*"](bad)
