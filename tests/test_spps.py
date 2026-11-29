"""SPPS 逐 cycle 精确分子量测试 (v5.2 增补, v5.4 扩展).

覆盖:
1. cycle 顺序 (cycle 1 = C 端残基)
2. 裸肽 / 带Fmoc / 带Fmoc+侧链 三种形式的精确数值
3. 自动侧链保护基 + 显式覆盖
4. N 端 / C 端修饰
5. 边界: 空串 / 未知残基 / 纯数字 / BOM / 单残基 / 大小写
6. CSV 导出 (BOM + 列)
7. GUI: 页签存在 + 计算后表格有行 + 保护基下拉写回 + 填入杂质解析
"""
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof.spps import (
    common_protections,
    export_spps_csv,
    format_sequence,
    has_side_protection,
    parse_spps,
    spps_cycles,
)


def _assert_close(got, want, tol=5e-4, msg=""):
    assert abs(got - want) <= tol, f"{msg}: got {got!r}, want {want!r}"


def _masses(res, attr):
    return [getattr(c, attr) for c in res.cycles]


# ------------------------------------------------------------
# 核心数值
# ------------------------------------------------------------

def test_cycle_order_is_c_to_n():
    """cycle 1 = C 端残基 (Lys), 最后一个 = N 端残基 (Gly)."""
    res = spps_cycles("GFLK")
    assert [c.residue for c in res.cycles] == ["Lys", "Leu", "Phe", "Gly"]
    assert [c.cycle for c in res.cycles] == [1, 2, 3, 4]
    # 累计序列按 N→C 写
    assert res.cycles[0].sequence == "Lys"
    assert res.cycles[1].sequence == "Leu-Lys"
    assert res.cycles[3].sequence == "Gly-Phe-Leu-Lys"


def test_bare_masses_gflk():
    """裸肽 (脱保护截短肽) 精确质量."""
    res = spps_cycles("H-Gly-Phe-Leu-Lys-OH")
    want = [146.10557, 259.18968, 406.25813, 463.27960]
    for got, w in zip(_masses(res, "mass_bare"), want):
        _assert_close(got, w, msg="bare")


def test_intermediate_masses_gflk():
    """中间体 = 裸肽 + 侧链保护基 (Lys-Boc) + N 端 Fmoc."""
    res = spps_cycles("H-Gly-Phe-Leu-Lys-OH")
    want = [468.2261, 581.3103, 728.3787, 785.4002]
    for got, w in zip(_masses(res, "mass_intermediate"), want):
        _assert_close(got, w, msg="intermediate")
    assert res.cycles[0].protections == ("Boc",)


def test_fmoc_column_is_bare_plus_fmoc():
    """带Fmoc 列 = 裸肽 + N 端 Fmoc (无侧链保护基)."""
    res = spps_cycles("H-Gly-Phe-Leu-Lys-OH")
    want = [368.1737, 481.2578, 628.3262, 685.3477]
    for got, w in zip(_masses(res, "mass_fmoc"), want):
        _assert_close(got, w, msg="fmoc")
    for bare, fmoc in zip(_masses(res, "mass_bare"), _masses(res, "mass_fmoc")):
        _assert_close(fmoc - bare, 222.06812, msg="fmoc-bare")


def test_intermediate_is_fmoc_plus_side_protection():
    """带Fmoc+侧链 = 带Fmoc + 侧链保护基 (只有 Lys 有 Boc).

    保护基是**累积**的: cycle 2 的中间体是 Lys(Boc)-Leu, 还带着 Lys 的 Boc.
    """
    res = spps_cycles("H-Gly-Phe-Leu-Lys-OH")
    cum = 0.0
    for fmoc, mid, c in zip(_masses(res, "mass_fmoc"),
                            _masses(res, "mass_intermediate"), res.cycles):
        cum += sum({"Boc": 100.05246}.get(t, 0.0) for t in c.protections)
        _assert_close(mid - fmoc, cum, msg=f"cycle {c.cycle}")


def test_ac_prefix_last_cycle_has_no_fmoc():
    """Ac- 封端: 末位 cycle 的带Fmoc 列 = 裸肽 (没有 Fmoc, 只有 Ac)."""
    res = spps_cycles("Ac-GFLK-OH")
    _assert_close(res.cycles[3].mass_fmoc - res.cycles[3].mass_bare, 0.0,
                  msg="Ac final fmoc-bare")
    # 非末位 cycle 仍是 Fmoc
    _assert_close(res.cycles[0].mass_fmoc - res.cycles[0].mass_bare, 222.06812,
                  msg="Ac cyc1 fmoc-bare")


def test_no_auto_protection_only_fmoc():
    """关掉自动保护基 → 中间体 = 裸肽 + Fmoc."""
    res = spps_cycles("GFLK", auto_protection=False)
    for bare, mid in zip(_masses(res, "mass_bare"), _masses(res, "mass_intermediate")):
        _assert_close(mid - bare, 222.06812, msg="fmoc only")


def test_explicit_protection_overrides_auto():
    """序列显式写的 Lys(Dde) 覆盖自动的 Lys(Boc)."""
    res = spps_cycles("H-Gly-Phe-Leu-Lys(Dde)-OH")
    assert res.cycles[0].protections == ("Dde",)
    # v6.2: Dde = 164.08378
    _assert_close(res.cycles[0].mass_intermediate, 532.2575, msg="Dde cyc1")
    # 末个 cycle 中间体 = 裸肽 + Dde + N-Fmoc (偶联完还没脱保护)
    _assert_close(res.cycles[3].mass_intermediate, 849.4315, msg="Dde final")


def test_c_term_amide_shifts_all_masses():
    """C 端 -NH2 → 全部质量 -0.9841."""
    acid = spps_cycles("GFLK-OH")
    amide = spps_cycles("GFLK-NH2")
    for a, b in zip(_masses(acid, "mass_bare"), _masses(amide, "mass_bare")):
        _assert_close(b - a, -0.9841, msg="amide shift")


def test_n_term_acetyl_at_final_cycle_only():
    """Ac- 只出现在最后一个 cycle (末位 AA 是 N-乙酰封端)."""
    res = spps_cycles("Ac-GFLK-OH")
    _assert_close(res.final_mass_bare, 505.29020, msg="Ac final bare")
    # cycle 1 中间体仍是 Fmoc (还没接到 Ac)
    _assert_close(res.cycles[0].mass_intermediate, 468.2261, msg="Ac cyc1")
    # 最后一个 cycle 中间体 = 裸肽 + Boc + Ac (不再有 Fmoc)
    _assert_close(res.cycles[3].mass_intermediate, 605.3426, msg="Ac cyc4")


def test_single_residue():
    """单残基序列."""
    res = spps_cycles("G")
    assert len(res.cycles) == 1
    _assert_close(res.final_mass_bare, 75.03203, msg="Gly")
    _assert_close(res.final_mass_intermediate, 297.09983, msg="Gly+Fmoc")


def test_side_chain_residue_counted():
    """侧链残基 (Lys(AEEA-gGlu)) 计入 Lys 所在的 cycle (cycle 2 = 末位)."""
    res = spps_cycles("H-Lys(AEEA-gGlu)-Phe-OH")
    # cycle 1 = Phe (C 端), 侧链不在这一 cycle
    _assert_close(res.cycles[0].mass_bare, 165.07901, msg="cyc1")
    # cycle 2 = Lys + AEEA + gGlu + Phe + H2O
    # = 128.09501 + 145.07393 + 129.04261 + 147.06845 + 18.01056
    _assert_close(res.cycles[1].mass_bare, 567.29056, msg="side chain")


def test_three_letter_equals_one_letter():
    """3-letter 串与 1-letter 结果一致."""
    a = spps_cycles("GFLK")
    b = spps_cycles("GlyPheLeuLys")
    for x, y in zip(_masses(a, "mass_bare"), _masses(b, "mass_bare")):
        _assert_close(x, y, msg="3-letter")


def test_lowercase_accepted():
    """小写 1-letter."""
    a = spps_cycles("gflk")
    b = spps_cycles("GFLK")
    for x, y in zip(_masses(a, "mass_bare"), _masses(b, "mass_bare")):
        _assert_close(x, y, msg="lowercase")


# ------------------------------------------------------------
# 边界
# ------------------------------------------------------------

def test_empty_sequence_raises():
    for bad in ("", "   ", None):
        try:
            spps_cycles(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"应抛 ValueError: {bad!r}")


def test_non_string_input_raises():
    """非字符串输入 → ValueError (不是 AttributeError)."""
    try:
        spps_cycles(12345)
    except ValueError:
        pass
    else:
        raise AssertionError("应抛 ValueError")


def test_prefix_only_raises():
    """只有 N 端前缀, 没有残基."""
    try:
        spps_cycles("H-")
    except ValueError:
        pass
    else:
        raise AssertionError("应抛 ValueError")


def test_unknown_aa_raises():
    """未知残基."""
    try:
        spps_cycles("XXXbad")
    except ValueError:
        pass
    else:
        raise AssertionError("应抛 ValueError")


def test_pure_mass_raises():
    """纯分子量不是序列."""
    try:
        spps_cycles("1234.5")
    except ValueError:
        pass
    else:
        raise AssertionError("应抛 ValueError")


def test_bom_prefix_accepted():
    """带 BOM 的序列 (从文件粘贴)."""
    res = spps_cycles("﻿GFLK")  # 前置 BOM
    assert len(res.cycles) == 4
    _assert_close(res.final_mass_bare, 463.27960, msg="BOM")


def test_long_sequence():
    """100 个残基不崩, cycle 数正确."""
    res = spps_cycles("A" * 100)
    assert len(res.cycles) == 100
    _assert_close(res.final_mass_bare,
                  100 * 71.03713 + 18.01056, msg="100xAla")


# ------------------------------------------------------------
# 保护基 ↔ 侧链官能团 对应
# ------------------------------------------------------------

def test_common_protections_only_for_protectable_side_chains():
    """侧链没有反应性官能团的残基 → 不给保护基候选 (Phe/Leu/Met/...)."""
    for aa in ("Phe", "Leu", "Ile", "Val", "Met", "Ala", "Gly", "Pro",
               "Aib", "Nle", "Nva", "Phg", "Sar", "Bla", "C20"):
        assert common_protections(aa) == (), aa
        assert not has_side_protection(aa), aa
    for aa in ("Lys", "Orn", "Dab", "Dap", "Hyl", "His", "Trp", "Arg", "Cit",
               "Cys", "Pen", "Sec", "Ser", "Thr", "Tyr", "Hyp",
               "Asp", "Glu", "Aad", "gGlu", "Asn", "Gln"):
        assert common_protections(aa), aa
        assert has_side_protection(aa), aa


def test_protection_candidates_match_functional_group():
    """候选保护基必须对应该残基的官能团 (胺/巯基/羟基/羧基/酰胺)."""
    assert "Boc" in common_protections("Lys")        # 胺
    assert "Dde" in common_protections("Lys")        # 正交胺
    for tok in ("Trt", "StBu", "Acm", "Mob", "Npys"):  # 巯基
        assert tok in common_protections("Cys"), tok
    for tok in ("tBu", "Mmt", "Bzl"):                  # 羟基
        assert tok in common_protections("Ser"), tok
    for tok in ("OMe", "OEt", "OBzl", "OtBu", "OMpe"):  # 羧基
        assert tok in common_protections("Asp"), tok
    for tok in ("Trt", "Dmb", "Mbh"):                  # 酰胺
        assert tok in common_protections("Asn"), tok
    # 胺类候选里不能混进羧基酯 (OtBu/OBzl/OMe/OEt)
    for aa in ("Lys", "His", "Trp", "Arg"):
        for tok in common_protections(aa):
            assert tok not in ("OtBu", "OBzl", "OMe", "OEt"), (aa, tok)
    # 巯基保护基 (StBu/Acm/Mob) 不能出现在胺类残基上
    for aa in ("Lys", "Orn", "Dab", "Dap", "Hyl"):
        for tok in common_protections(aa):
            assert tok not in ("StBu", "Acm", "Mob"), (aa, tok)


def test_protection_candidates_come_from_csv():
    """候选的唯一真源 = data/modifications.csv 的 side_chain_prot applies_to 列."""
    from tof import _SIDE_CHAIN_PROT_APPLIES_TO
    for tok, residues in _SIDE_CHAIN_PROT_APPLIES_TO.items():
        for aa in residues:
            assert tok in common_protections(aa), (tok, aa)
    # CSV 里没写 applies_to 的 token (如 Fmoc) 不作任何残基的候选
    assert "Fmoc" not in common_protections("Lys")


def test_occupied_side_chain_gets_no_auto_protection():
    """侧链已被接枝基团占用 (Lys(AEEA-gGlu)) → 不再自动加 Boc."""
    res = spps_cycles("H-Lys(AEEA-gGlu)-Phe-OH")
    lys = [c for c in res.cycles if c.residue == "Lys"][0]
    assert lys.protections == (), f"接枝的 Lys 不该有保护基: {lys.protections}"


def test_nonstandard_residue_auto_protection():
    """非标残基按同类型标准残基类比自动保护 (Orn≈Lys, Cit≈Arg, Hyp≈Ser)."""
    assert spps_cycles("H-Orn-Phe-OH").cycles[1].protections == ("Boc",)
    assert spps_cycles("H-Cit-Phe-OH").cycles[1].protections == ("Pbf",)
    assert spps_cycles("H-Hyp-Phe-OH").cycles[1].protections == ("tBu",)


# ------------------------------------------------------------
# 序列文本 ↔ 结构 (保护基下拉框靠它写回文本)
# ------------------------------------------------------------

def test_parse_spps_extracts_explicit_protection():
    """parse_spps: 序列里显式写的保护基 / 端基."""
    p = parse_spps("H-Gly-Lys(Dde)-Phe-OH")
    assert p.main_chain == ("Gly", "Lys", "Phe")
    assert p.side_protection == {1: ("Dde",)}
    assert p.prefix == "H-"
    assert p.c_suffix == "-OH"


def test_format_sequence_roundtrip():
    """format_sequence(parse(x)) == x (常见写法)."""
    for seq in ("H-Gly-Phe-Leu-Lys-OH", "GFLK", "H-Gly-Lys(Dde)-Phe-OH",
                "H-Lys(AEEA-gGlu)-Phe-OH"):
        p = parse_spps(seq)
        rebuilt = format_sequence(p)
        # 1-letter 输入会被规范化成 3-letter, 只要求能再次解析出同样的残基
        p2 = parse_spps(rebuilt)
        assert p2.main_chain == p.main_chain, seq
        assert p2.side_protection == p.side_protection, seq
        assert p2.c_suffix == p.c_suffix, seq


def test_format_sequence_applies_override():
    """下拉框选的保护基写回文本 (覆盖序列里手写的)."""
    p = parse_spps("H-Gly-Lys(Dde)-Phe-OH")
    assert format_sequence(p, {1: "Alloc"}) == "H-Gly-Lys(Alloc)-Phe-OH"
    # 空串 = 去掉该残基的保护基 (残基本身保留)
    assert format_sequence(p, {1: ""}) == "H-Gly-Lys-Phe-OH"
    # 没给到的下标沿用序列里写的
    assert format_sequence(p, {0: "Boc"}) == "H-Gly(Boc)-Lys(Dde)-Phe-OH"


# ------------------------------------------------------------
# CSV 导出
# ------------------------------------------------------------

def test_export_csv_has_bom_and_rows():
    """CSV: UTF-8 BOM + 表头 + 每个 cycle 一行."""
    res = spps_cycles("GFLK")
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "spps.csv")
        export_spps_csv(res, path)
        raw = Path(path).read_bytes()
        assert raw.startswith(b"\xef\xbb\xbf"), "应带 UTF-8 BOM (Excel 友好)"
        text = raw.decode("utf-8-sig")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    assert len(lines) == 3 + 4, f"应有 3 行头 + 4 行数据, got {len(lines)}"
    assert lines[2].startswith("cycle,")
    assert "463.2796" in text
    assert "146.1056" in text


# ------------------------------------------------------------
# GUI
# ------------------------------------------------------------

def test_gui_has_spps_tab_and_fills_table():
    """GUI: Notebook 有 SPPS / 序列清洗 / FIO 反向比对页签, 计算后表格有行."""
    from tof.gui import App
    app = App()
    try:
        tabs = [app.notebook.tab(i, "text") for i in app.notebook.tabs()]
        assert any("SPPS" in t for t in tabs), f"应有 SPPS 页签, got {tabs}"
        assert any("序列清洗" in t for t in tabs), f"应有序列清洗页签, got {tabs}"
        assert any("反向" in t for t in tabs), f"应有反向比对页签, got {tabs}"

        app.var_spps_seq.set("H-Gly-Phe-Leu-Lys-OH")
        app.var_spps_auto.set(True)
        app._spps_on_calc()
        rows = app.spps_tree.get_children()
        assert len(rows) == 4, f"应有 4 行, got {len(rows)}"
        vals = app.spps_tree.item(rows[-1])["values"]
        assert any("463.2796" in str(v) for v in vals), f"末行应含终产物质量: {vals}"
    finally:
        app.destroy()


def test_gui_spps_invalid_sequence_no_crash():
    """非法序列 → 弹错 + 不崩 + 表格清空."""
    import tof.gui as gui_mod
    from tof.gui import App
    original = gui_mod.messagebox.showerror
    gui_mod.messagebox.showerror = lambda *a, **kw: None
    app = App()
    try:
        app.var_spps_seq.set("XXXbad")
        app._spps_on_calc()
        assert len(app.spps_tree.get_children()) == 0
    finally:
        gui_mod.messagebox.showerror = original
        app.destroy()


def test_gui_spps_mode_switch_keeps_rows():
    """切换显示模式 (裸肽/带Fmoc/带Fmoc+侧链/全部) → 列变, 行数不变."""
    from tof.gui import App
    app = App()
    try:
        app.var_spps_seq.set("GFLK")
        app._spps_on_calc()
        for mode, ncols in (("裸肽", 6), ("带Fmoc", 6), ("带Fmoc+侧链", 6), ("全部", 10)):
            app.var_spps_mode.set(mode)
            assert len(app.spps_tree.get_children()) == 4, mode
            assert len(app.spps_tree["columns"]) == ncols, mode
    finally:
        app.destroy()


def test_gui_protection_dropdown_writes_back_to_sequence():
    """表格下拉改保护基 → 序列框实时同步 + 表格刷新."""
    from tof.gui import App
    app = App()
    try:
        app.var_spps_seq.set("H-Gly-Phe-Leu-Lys-OH")
        app._spps_on_calc()
        # cycle 1 = Lys (残基下标 3)
        app._spps_set_protection(3, "Dde")
        assert app.var_spps_seq.get() == "H-Gly-Phe-Leu-Lys(Dde)-OH"
        rows = app.spps_tree.get_children()
        vals = app.spps_tree.item(rows[0])["values"]
        assert "Dde" in [str(v) for v in vals], f"保护基列应显示 Dde: {vals}"
    finally:
        app.destroy()


def test_gui_unknown_protection_rejected():
    """自定义保护基不在表里 → 拒绝, 序列文本不变."""
    import tof.gui as gui_mod
    from tof.gui import App
    original = gui_mod.messagebox.showerror
    gui_mod.messagebox.showerror = lambda *a, **kw: None
    app = App()
    try:
        app.var_spps_seq.set("H-Gly-Phe-Leu-Lys-OH")
        app._spps_on_calc()
        app._spps_set_protection(3, "XYZ")
        assert app.var_spps_seq.get() == "H-Gly-Phe-Leu-Lys-OH"
    finally:
        gui_mod.messagebox.showerror = original
        app.destroy()


def test_gui_fill_to_main_puts_truncated_sequence():
    """一键填入: 截短序列进「杂质解析」页的序列框, 并切到第 1 页签."""
    from tof.gui import App
    app = App()
    try:
        app.var_spps_seq.set("H-Gly-Phe-Leu-Lys-OH")
        app._spps_on_calc()
        rows = app.spps_tree.get_children()
        app._spps_fill_to_main(rows[1])          # cycle 2 = Leu-Lys
        assert app.var_seq.get() == "H-Leu-Lys-OH"
        assert app.notebook.index(app.notebook.select()) == 0
        # 末位 cycle = 完整产物 (保留原 N 端前缀)
        app._spps_fill_to_main(rows[3])
        assert app.var_seq.get() == "H-Gly-Phe-Leu-Lys-OH"
    finally:
        app.destroy()


# ------------------------------------------------------------
# 入口
# ------------------------------------------------------------

def test_gui_fill_to_main_drops_fmoc_prefix():
    """Fmoc- 是保护基 (最终会脱掉) → 填进杂质解析页时用自由氨基.

    否则杂质解析页会把 Fmoc 的 222.0678 算进理论质量, 与 SPPS 裸肽列对不上.
    """
    from tof.gui import App
    app = App()
    try:
        app.var_spps_seq.set("Fmoc-Gly-Phe-Leu-Lys-OH")
        app._spps_on_calc()
        rows = app.spps_tree.get_children()
        app._spps_fill_to_main(rows[3])          # 末位 = 完整产物
        assert app.var_seq.get() == "H-Gly-Phe-Leu-Lys-OH"
    finally:
        app.destroy()


def test_gui_no_protection_editor_for_unprotectable_residue():
    """Phe 这种侧链不能带保护基的 → 不弹下拉框 (只提示)."""
    from tkinter import ttk
    from tof.gui import App
    app = App()
    try:
        app.notebook.select(1)      # SPPS 页签 (否则 tree 未映射, bbox 取不到)
        app.update()
        app.var_spps_seq.set("H-Gly-Phe-Leu-Lys-OH")
        app._spps_on_calc()
        app.update()
        rows = app.spps_tree.get_children()
        phe = [r for r in rows if app.spps_tree.item(r, "values")[1] == "Phe"][0]
        app._spps_open_prot_editor(phe)
        cbs = [c for c in app.spps_tree.winfo_children() if isinstance(c, ttk.Combobox)]
        assert not cbs, "Phe 不该弹下拉框"
        assert "Phe" in app.status_var.get(), app.status_var.get()
    finally:
        app.destroy()


def test_gui_protection_dropdown_opens_for_protectable_residue():
    """Lys 行 → 弹下拉, 候选 = 胺类保护基, 当前值 = 自动套的 Boc."""
    from tkinter import ttk
    from tof.gui import App
    app = App()
    try:
        app.notebook.select(1)
        app.update()
        app.var_spps_seq.set("H-Gly-Phe-Leu-Lys-OH")
        app._spps_on_calc()
        app.update()
        rows = app.spps_tree.get_children()
        lys = [r for r in rows if app.spps_tree.item(r, "values")[1] == "Lys"][0]
        app._spps_open_prot_editor(lys)
        cbs = [c for c in app.spps_tree.winfo_children() if isinstance(c, ttk.Combobox)]
        assert len(cbs) == 1, "应弹出一个下拉框"
        vals = list(cbs[0].cget("values"))
        assert "Boc" in vals and "Dde" in vals, vals
        assert "OtBu" not in vals, f"胺类不该混进羧基酯: {vals}"
        assert cbs[0].get() == "Boc", cbs[0].get()
    finally:
        app.destroy()


if __name__ == "__main__":
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"[PASS] {name}")
        except Exception as e:
            print(f"[FAIL] {name}: {type(e).__name__}: {e}")
            failed += 1
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
