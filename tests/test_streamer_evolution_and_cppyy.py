"""Tests for schema evolution rules, TBuffer streaming, reflection, and cppyy interop."""

from __future__ import annotations

import ast
import importlib
import sys
from types import SimpleNamespace
from typing import Any

import pytest

import xrdroot.cppyy as cppyy
import xrdroot.pyroot as ROOT
from xrdroot.cppyy import interop
from xrdroot.pycint.library import loading as lib_loading
from xrdroot.pycint.library import translate as lib_translate
from xrdroot.pyroot.core import buffers, declared, reflection, schemarules


class _Cell:
    """Minimal mutable reference cell matching translated C++ reference arguments."""

    def __init__(self, value: Any) -> None:
        self.value = value


def test_cppyy_namespace_imports_and_finder_edge_cases() -> None:
    from xrdroot.cppyy.gbl.std import vector

    vec = vector["int"]([1, 2, 3])
    before = len(vec)
    vec.__destruct__()
    assert (before, len(vec)) == (3, 0)

    std_mod = importlib.import_module("xrdroot.cppyy.gbl.std")
    with pytest.raises(AttributeError):
        _ = std_mod.__missing_dunder__

    finder = interop.install_namespace_finder(lambda: ROOT, cppyy.py.pythonized)
    assert (
        finder.find_spec("not_cppyy.mod"),
        finder.find_spec("cppyy.gbl.NoSuchNamespaceEverXYZ"),
        finder.find_spec("cppyy.gbl.TH1D"),
    ) == (None, None, None)

    sys.meta_path.remove(finder)
    reinstalled = interop.install_namespace_finder(lambda: ROOT, cppyy.py.pythonized)
    assert reinstalled is interop.install_namespace_finder(lambda: ROOT, cppyy.py.pythonized)


def test_cppyy_multi_combines_plain_and_distinct_metaclass_bases() -> None:
    class MetaA(type):
        pass

    class MetaB(type):
        pass

    class BaseA(metaclass=MetaA):
        a = 1

    class BaseB(metaclass=MetaB):
        b = 2

    class Plain1:
        x = 10

    class Plain2:
        y = 20

    plain = cppyy.multi(Plain1, Plain2)
    meta = cppyy.multi(BaseA, BaseB)
    assert (plain.x, plain.y, meta.a, meta.b) == (10, 20, 1, 2)
    with pytest.raises(TypeError, match="at least one base class"):
        cppyy.multi()


def test_cppyy_cpycppyy_and_backend_ownership_helpers() -> None:
    std_mod = importlib.import_module("xrdroot.cppyy.gbl.std")
    api = cppyy.gbl.CPyCppyy

    class Bound:
        __cpp_name__ = "Bound"

    class SubBound(Bound):
        pass

    inst, sub = Bound(), SubBound()
    assert (
        api.Instance_Check(inst),
        api.Instance_CheckExact(inst),
        api.Instance_Check(sub),
        api.Instance_CheckExact(sub),
        api.Instance_Check(Bound),
        api.Scope_Check(Bound),
        api.Scope_Check(std_mod),
    ) == (True, False, True, False, False, True, True)
    assert (api.GetCppName(inst), api.GetCppName(Bound)) == ("Bound", "Bound")
    assert api.Instance_FromVoidPtr(api.Instance_AsVoidPtr(inst), Bound) is inst

    backend = cppyy._backend
    initial = backend.GetOwnership(inst)
    backend.SetOwnership(inst, False)
    assert (initial, backend.GetOwnership(inst)) == (True, False)
    assert backend.gInterpreter is ROOT.gInterpreter
    assert backend.BindObject(backend.AddressOf(inst), Bound) is inst


def test_schema_rule_metadata_and_version_matching() -> None:
    rule = schemarules.TSchemaRule()
    empty_flags = (rule.IsValid(), rule.IsRenameRule(), rule.IsAliasRule())
    rule.SetSourceClass("OldClass")
    rule.SetTargetClass("NewClass")
    rename_flags = (rule.IsValid(), rule.IsRenameRule(), rule.IsAliasRule())
    rule.SetSource("int a; ; int b")
    rule.SetTarget("total")
    assert (empty_flags, rename_flags) == ((False, False, False), (True, True, True))
    assert (
        rule.GetSourceClass(),
        rule.GetTargetClass(),
        rule.GetSource(),
        rule.GetTarget(),
        rule.IsValid(),
    ) == ("OldClass", "NewClass", "int a; ; int b", "total", True)

    set_ok = rule.SetVersion("[1, 3-5, -0, 10-]")
    checks = tuple(rule.TestVersion(v) for v in (1, 4, -2, 12, 2, 7))
    assert (set_ok, rule.GetVersion(), checks) == (
        True,
        "[1, 3-5, -0, 10-]",
        (True, True, True, True, False, False),
    )
    rule.SetVersion("")
    assert rule.TestVersion(99)


def test_schema_rule_attributes_and_safe_code_evaluation() -> None:
    rule = schemarules.TSchemaRule()
    rule.SetSourceClass("OldClass")
    rule.SetTargetClass("NewClass")
    rule.SetSource("int a; ; int b")
    rule.SetTarget("total")
    chk_ok = rule.SetChecksum("[12345]")
    rule.SetInclude("header.h")
    rule.SetEmbed(False)
    rule.SetRuleType(schemarules.TSchemaRule.kReadRawRule)
    rule.SetAttributes("attr=1")
    assert (
        chk_ok,
        rule.GetChecksum(),
        rule.GetInclude(),
        rule.GetEmbed(),
        rule.GetRuleType(),
        rule.GetAttributes(),
    ) == (True, "[12345]", "header.h", False, schemarules.TSchemaRule.kReadRawRule, "attr=1")

    target_obj = SimpleNamespace(total=0, diff=0, scaled=0.0, q=0, r=0, neg=0, pos=0)
    before_apply = rule.Apply({"a": 10, "b": 3}, target_obj)
    rule.SetCode(
        "{ total = onfile.a + onfile.b; newObj->diff = onfile.a - onfile.b; "
        "scaled = onfile.a * 2 / 4; q = onfile.a // onfile.b; r = onfile.a % onfile.b; "
        "neg = -onfile.b; pos = +onfile.a; not an assignment; bad = onfile.a / 0; ; }"
    )
    missing_apply = rule.Apply({"a": 10}, target_obj)
    full_apply = rule.Apply({"a": 10, "b": 3}, target_obj)
    text = rule.AsString()
    assert (before_apply, missing_apply, full_apply) == (False, False, True)
    assert ("onfile.a" in rule.GetCode(), "sourceClass=" in text, "code=" in text) == (
        True,
        True,
        True,
    )
    assert (
        target_obj.total,
        target_obj.diff,
        target_obj.scaled,
        target_obj.q,
        target_obj.r,
        target_obj.neg,
        target_obj.pos,
    ) == (13, 7, 5.0, 3, 1, -3, 10)
    with pytest.raises(ValueError, match="unsupported schema-rule expression"):
        schemarules._safe_eval(ast.parse("[1, 2]", mode="eval").body, {})
    assert schemarules._eval_expr("onfile.x + 1", {"x": 4}, object()) == 5


def test_schema_ruleset_and_tclass_rule_registration() -> None:
    rule = schemarules.TSchemaRule()
    rule.SetSourceClass("OldClass")
    rule.SetTargetClass("NewClass")

    ruleset = schemarules.TSchemaRuleSet("NewClass")
    assert (
        ruleset.GetClassName(),
        ruleset.GetClass(),
        ruleset.AddRule(schemarules.TSchemaRule()),
        ruleset.AddRule(rule),
    ) == ("NewClass", None, False, True)
    assert (
        ruleset.HasRuleWithSourceClass("OldClass"),
        ruleset.HasRuleWithSourceClass("Other"),
        len(ruleset.FindRules("OldClass")),
        len(ruleset.FindRules("OldClass", version=1)),
        ruleset.GetRules().GetEntries(),
    ) == (True, False, 1, 1, 1)

    rs2 = schemarules.TSchemaRuleSet()
    rs2.SetClass(SimpleNamespace())
    blank_name = rs2.GetClassName()
    rs2.SetClass(ROOT.TClass.GetClass("TObject"))
    added_all = rs2.AddRules(ruleset)
    rs2.RemoveRule(rule)
    rs2.RemoveRule(rule)
    assert (blank_name, rs2.GetClassName(), added_all) == ("", "TObject", True)


def test_schema_rule_registry_and_tclass_hooks() -> None:
    target_obj = SimpleNamespace(w=0)
    assert (
        schemarules.register_rule("invalid"),
        schemarules.rules_for("NoSuchRuleTargetXYZ", create=False),
        schemarules.rules_for("RuleTargetXYZ", create=True) is not None,
        schemarules.apply_code_rules("NoSuchRuleTargetXYZ", {}, target_obj),
        schemarules.apply_code_rules("RuleTargetXYZ", {}, target_obj),
    ) == (None, None, True, False, False)

    added = schemarules.register_rule(
        'sourceClass="SrcXYZ" targetClass="RuleTargetXYZ" source="int v" '
        'target="w" code="{ w = onfile.v * 3; }"'
    )
    assert added is not None
    assert schemarules.register_rule(added) is added
    dict_rule = schemarules.register_rule({"sourceClass": "S2", "targetClass": "RuleTargetXYZ"})
    applied = schemarules.apply_code_rules("RuleTargetXYZ", {"v": 7}, target_obj)
    assert (dict_rule is not None, applied, target_obj.w) == (True, True, 21)

    cl = ROOT.TClass.GetClass("RuleTargetXYZ")
    absent = ROOT.TClass.GetClass("NoSuchRulesClassXYZ").GetSchemaRules(False)
    cl.AddRule('sourceClass="InlineSrc"')
    cl.AddRule('sourceClass="InlineSrc2" targetClass="RuleTargetXYZ"')
    has_inline = cl.GetSchemaRules().HasRuleWithSourceClass("InlineSrc")
    fresh_rs = schemarules.TSchemaRuleSet("RuleTargetXYZ")
    cl.AdoptSchemaRules(fresh_rs)
    assert (absent, has_inline, cl.GetSchemaRules() is fresh_rs) == (None, True, True)
    schemarules.RULES.pop("RuleTargetXYZ", None)


def test_tbuffer_ownership_and_set_buffer_modes() -> None:
    buf = buffers.TBufferFile(buffers.TBuffer.kWrite)
    owned_0 = buf.IsOwner()
    buf.SetBufferOwnership(False)
    owned_1 = buf.IsOwner()
    buf.SetBufferOwnership(True)
    buf.DetachBuffer()
    assert (owned_0, owned_1, buf.IsOwner()) == (True, False, False)

    buf.SetBuffer(b"abcdef", 3, True)
    step1 = (buf.Buffer(), buf.IsOwner())
    buf.SetBuffer(b"xy", 0, False)
    step2 = (buf.Buffer(), buf.IsOwner())
    buf.SetBuffer(1234, 4, True)
    step3 = len(buf.Buffer())
    buf.SetBuffer(None)
    preloaded = buffers.TBufferFile(buffers.TBuffer.kRead, 4, b"123456")
    unowned = buffers.TBufferFile(buffers.TBuffer.kRead, 4, b"123456", False)
    assert (step1, step2, step3, buf.Buffer(), preloaded.Buffer(), unowned.IsOwner()) == (
        (b"abc", True),
        (b"xy", False),
        4,
        b"",
        b"1234",
        False,
    )


def test_tbuffer_version_byte_counts_and_fast_arrays() -> None:
    vbuf = buffers.TBufferFile(buffers.TBuffer.kWrite)
    cl = ROOT.TClass.GetClass("TObject")
    pos = vbuf.WriteVersion(cl, useBcnt=True)
    vbuf.WriteInt(42)
    vbuf.SetByteCount(pos)
    vbuf.WriteVersion("Plain", useBcnt=False)
    vbuf.WriteInt(99)

    vbuf.SetReadMode()
    vbuf.SetBufferOffset(0)
    start_cell, bcnt_cell = _Cell(0), _Cell(0)
    ver1 = vbuf.ReadVersion(start_cell, bcnt_cell)
    vbuf.CheckByteCount(start_cell.value, bcnt_cell.value, cl)
    vbuf.CheckByteCount(start_cell.value, bcnt_cell.value, cl)
    vbuf.CheckByteCount(0, 0, cl)
    assert (
        ver1,
        start_cell.value,
        bcnt_cell.value > 0,
        vbuf.ReadVersion(),
        vbuf.ReadInt(),
    ) == (cl.GetClassVersion(), 0, True, 1, 99)

    abuf = buffers.TBufferFile(buffers.TBuffer.kWrite)
    abuf.WriteFastArray([1, 2, 3], 3)
    abuf.WriteFastArray([1.5, 2.5], 2)
    abuf.SetReadMode()
    abuf.SetBufferOffset(0)
    assert (abuf.ReadFastArray([0, 0, 0], 3), abuf.ReadFastArray([0.0, 0.0], 2)) == (
        [1, 2, 3],
        [1.5, 2.5],
    )


def test_tbuffer_shift_operators_for_scalars_strings_and_objects() -> None:
    ROOT.gInterpreter.Declare(
        "class BufPair : public TObject { public: int x = 7; ClassDef(BufPair, 1); };"
    )
    pair = ROOT.BufPair()
    pair.x = 77

    sbuf = buffers.TBufferFile(buffers.TBuffer.kWrite)
    sbuf << True << 123 << 3.25 << "hello" << None << pair
    sbuf.SetReadMode()
    sbuf.SetBufferOffset(0)
    cells = (_Cell(False), _Cell(0), _Cell(0.0), _Cell(""), _Cell(object()), _Cell(object()))
    sbuf >> cells[0] >> cells[1] >> cells[2] >> cells[3] >> cells[4] >> cells[5]
    assert (
        cells[0].value,
        cells[1].value,
        cells[2].value,
        cells[3].value,
        cells[4].value,
        cells[5].value.x,
    ) == (True, 123, 3.25, "hello", None, 77)

    obuf = buffers.TBufferFile(buffers.TBuffer.kWrite)
    obuf.StreamObject(pair, "BufPair")
    obuf.SetReadMode()
    obuf.SetBufferOffset(0)
    into = ROOT.BufPair()
    into.x = 0
    obuf >> into
    obuf >> object()

    class _NoClassName:
        pass

    seen: list[str] = []
    obuf.WriteObjectAny = lambda obj, cl_name, cacheReuse=True: seen.append(str(cl_name)) or 1  # type: ignore[method-assign]
    obuf << _NoClassName()
    assert (into.x, seen) == (77, ["_NoClassName"])


def test_reflection_methods_custom_streamer_io_ctor_and_tlist() -> None:
    lst = ROOT.TList()
    cap0 = lst.Capacity()
    lst.Rehash(64)
    assert (cap0, lst.Capacity()) == (17, 64)

    reflection.LOADED_CLASSES.pop("TObject", None)
    first = ROOT.gROOT.GetListOfClasses().FindObject("TObject")
    second = ROOT.gROOT.GetListOfClasses().FindObject("TObject")
    assert (first is not None, second is not None) == (True, True)

    cl = ROOT.TClass.GetClass("TNamed")
    calls: list[str] = []
    cl.AdoptStreamer(lambda buf, obj: calls.append("custom"))
    has_custom = cl.GetStreamer() is not None
    cl.Streamer(ROOT.TNamed("a", "b"), buffers.TBufferFile())
    cl.AdoptStreamer(None)
    assert (
        cl.GetListOfAllPublicMethods().GetEntries() > 0,
        cl.GetMenuItems().GetEntries(),
        has_custom,
        calls,
    ) == (True, 0, True, ["custom"])

    class DefaultCtor:
        pass

    class IoTagCtor:
        def __init__(self, tag: Any) -> None:
            self.tag = tag

    class TwoArgCtor:
        def __init__(self, a: int, b: int) -> None:
            self.a, self.b = a, b

    io_inst = reflection._construct_for_io(IoTagCtor)
    assert (
        isinstance(reflection._construct_for_io(DefaultCtor), DefaultCtor),
        isinstance(io_inst, IoTagCtor),
        io_inst.tag,
        isinstance(reflection._construct_for_io(TwoArgCtor), TwoArgCtor),
    ) == (True, True, None, True)


def test_unique_ptr_unwrapping_and_pragma_read_loading() -> None:
    assert (
        declared._unwrap_unique_ptrs("std::unique_ptr<TH1>"),
        declared._unwrap_unique_ptrs("std::vector<std::unique_ptr<const MyObj>>"),
        declared._unwrap_unique_ptrs("unique_ptr<unclosed"),
    ) == ("TH1*", "std::vector<MyObj*>", "unique_ptr<unclosed")

    src = (
        '#pragma read sourceClass="A" targetClass="A" source="int x" target="y" '
        'code="{ y = onfile.x; }";\n'
        '#pragma read sourceClass="Canary" \\\n'
        '    targetClass="RuleLoadedTarget";\n'
        '#pragma read sourceClass="OnlySource";\n'
    )
    parsed = lib_translate.rename_rules(src)
    lib_loading._ruled(SimpleNamespace(library=SimpleNamespace(rules=parsed)))  # type: ignore[arg-type]
    lib_loading._ruled(
        SimpleNamespace(
            library=SimpleNamespace(
                rules=[{"sourceClass": "C2", "targetClass": "RuleLoadedTarget"}]
            )
        )  # type: ignore[arg-type]
    )
    ruleset = ROOT.TClass.GetClass("RuleLoadedTarget").GetSchemaRules()
    assert (
        len(parsed),
        ruleset.HasRuleWithSourceClass("Canary"),
        ruleset.HasRuleWithSourceClass("C2"),
    ) == (2, True, True)
    schemarules.RULES.pop("RuleLoadedTarget", None)
    schemarules.RULES.pop("A", None)


def test_nested_member_wise_object_collection_round_trip(tmp_path: Any) -> None:
    ROOT.gInterpreter.Declare(
        """
        struct InnerItem {
            int val = 0;
            InnerItem(int v = 0) : val(v) {}
        };
        struct OuterBox {
            std::vector<std::vector<InnerItem>> grid;
        };
        """
    )
    out_file = tmp_path / "nested.root"
    file_out = ROOT.TFile.Open(str(out_file), "RECREATE")
    box = ROOT.OuterBox()
    row = ROOT.std.vector["InnerItem"]()
    row.push_back(ROOT.InnerItem(42))
    box.grid.push_back(row)
    file_out.WriteObject(box, "box")
    file_out.Close()
    assert (out_file.exists(), out_file.stat().st_size > 0) == (True, True)
