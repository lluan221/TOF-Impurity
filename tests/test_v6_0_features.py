"""v6.0 回归测试: 接管自审发现的 6 个 bug.

覆盖:
1. Free 哨兵: 序列清空保护基后可再次解析, 自动保护基不再覆盖 (#63)
2. 「填入杂质解析」保留侧链残基, 剥掉保护基 (#64)
3. 文本改动未点「计算」时, 保护基不会写到错残基 (#65)
4. 侧链已被接枝基团占用 → 不提供保护基候选 (#66)
5. run_all_tests 的 SKIP/import error 语义 (test_xlsm_structure 显式 skip)
6. 批量导入参数对话框按内容高度打开, 底部按钮不被裁 (#68)
7. data 层: applies_to 空格容错 + forced inline 完整还原
"""
import os
import sys
import tkinter as tk
from pathlib import Path
from tkinter import ttk

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof import (
    FREE_SIDE_CHAIN,
    format_sequence,
    is_protection,
    parse_complex_sequence,
    parse_spps,
    spps_cycles,
)


def _assert_close(got, want, tol=5e-4, msg=""):
    assert abs(got - want) <= tol, f"{msg}: got {got!r}, want {want!r}"


# ------------------------------------------------------------
# #63: 保护基可以清空 (Free 哨兵)
# ------------------------------------------------------------

def test_free_token_is_valid_but_not_a_protection_group():
    """Free 是 0 质量语法哨兵, 不在保护基表里, 也不影响总质量."""
    assert is_protection(FREE_SIDE_CHAIN)
    from tof import _SIDE_CHAIN_PROT_GROUPS
    assert FREE_SIDE_CHAIN not in _SIDE_CHAIN_PROT_GROUPS, \
        "Free 不该混进保护基质量表 (它不是保护基)"
    base = parse_complex_sequence("H-Lys-OH").total_mass
    free = parse_complex_sequence("H-Lys(Free)-OH")
    _assert_close(free.total_mass, base, msg="Lys(Free) mass")
    assert free.side_protection[0] == [("Free", 0.0)]


def test_free_suppresses_auto_protection():
    """Lys(Free) → 中间体只比裸肽多 N 端 Fmoc, 不再加 Boc."""
    res = spps_cycles("H-Gly-Phe-Leu-Lys(Free)-OH")
    assert res.cycles[0].protections == ("Free",)
    _assert_close(res.cycles[0].mass_intermediate - res.cycles[0].mass_bare,
                  222.0678, msg="Free intermediate-fmoc")


def test_format_sequence_free_override():
    """下拉清空 = 写 Free, 文本能再次解析且不会触发自动保护基."""
    p = parse_spps("H-Gly-Phe-Leu-Lys-OH")
    text = format_sequence(p, {3: FREE_SIDE_CHAIN})
    assert text == "H-Gly-Phe-Leu-Lys(Free)-OH", text
    assert spps_cycles(text).cycles[0].protections == ("Free",)


# ------------------------------------------------------------
# #64: 跨页面搬序列保留侧链 / 累计序列列
# ------------------------------------------------------------

def test_format_sequence_strip_protection_keeps_side_chain():
    """prot_map 全 "" = 剥保护基, 但侧链残基必须保留."""
    p = parse_spps("H-Lys(AEEA-gGlu)-Phe-OH")
    text = format_sequence(p, {i: "" for i in range(len(p.main_chain))},
                           prefix="H-")
    assert text == "H-Lys(AEEA-gGlu)-Phe-OH", text
    # 与 SPPS 裸肽列对得上
    _assert_close(parse_complex_sequence(text).total_mass, 567.29056,
                  msg="filled side chain mass")


def test_cycle_sequence_includes_side_chain():
    """`SppsCycle.sequence` 累计序列列必须显示 AEEA-gGlu, 否则和质量对不上."""
    res = spps_cycles("H-Lys(AEEA-gGlu)-Phe-OH")
    assert res.cycles[0].sequence == "Phe"
    assert res.cycles[1].sequence == "Lys(AEEA-gGlu)-Phe"


# ------------------------------------------------------------
# #68: 导入参数对话框按内容高度打开
# ------------------------------------------------------------

def test_import_params_dialog_buttons_visible():
    from tof.gui import App
    app = App()
    info = {}

    def inspect():
        wins = [w for w in app.winfo_children() if isinstance(w, tk.Toplevel)]
        for w in wins:
            w.update_idletasks()
            btns = []

            def walk(x):
                for c in x.winfo_children():
                    if isinstance(c, ttk.Button):
                        btns.append(c)
                    walk(c)

            walk(w)
            info["h"] = w.winfo_height()
            info["reqh"] = w.winfo_reqheight()
            info["btn_texts"] = sorted(str(b.cget("text")) for b in btns)
            info["btn_bottoms"] = [b.winfo_rooty() + b.winfo_height() for b in btns]
            info["win_bottom"] = w.winfo_rooty() + w.winfo_height()
            w.destroy()

    try:
        app.after(300, inspect)
        app._show_import_params()
    finally:
        app.destroy()
    assert info, "参数对话框没有出现"
    assert info["h"] >= info["reqh"], f"窗口被裁: {info}"
    assert "取消" in info["btn_texts"] and "开始导入" in info["btn_texts"], info
    assert max(info["btn_bottoms"]) <= info["win_bottom"], f"按钮在窗口外: {info}"


# ------------------------------------------------------------
# GUI: #63 / #64 / #65 / #66
# ------------------------------------------------------------

def test_gui_clear_protection_writes_free():
    from tof.gui import App
    app = App()
    try:
        app.var_spps_seq.set("H-Gly-Phe-Leu-Lys-OH")
        app._spps_on_calc()
        app._spps_set_protection(3, "")
        assert app.var_spps_seq.get() == "H-Gly-Phe-Leu-Lys(Free)-OH", \
            app.var_spps_seq.get()
        res = app._spps_result
        assert res.cycles[0].protections == ("Free",)
        _assert_close(res.cycles[0].mass_intermediate - res.cycles[0].mass_bare,
                      222.0678, msg="GUI clear protection")
    finally:
        app.destroy()


def test_gui_fill_side_chain_matches_bare_mass():
    from tof.gui import App
    app = App()
    try:
        app.var_spps_seq.set("H-Lys(AEEA-gGlu)-Phe-OH")
        app._spps_on_calc()
        app._spps_fill_to_main(app.spps_tree.get_children()[1])
        assert app.var_seq.get() == "H-Lys(AEEA-gGlu)-Phe-OH", app.var_seq.get()
        _assert_close(parse_complex_sequence(app.var_seq.get()).total_mass,
                      567.29056, msg="GUI fill side chain")
    finally:
        app.destroy()


def test_gui_stale_table_does_not_write_protection_to_wrong_residue():
    """表格旧行 iid + 文本已改: 先重算, 不能把 Dde 写到 Phe 上."""
    import tof.gui as gui_mod
    from tof.gui import App
    original = gui_mod.messagebox.showwarning
    gui_mod.messagebox.showwarning = lambda *a, **kw: None
    app = App()
    try:
        app.var_spps_seq.set("H-Gly-Phe-Leu-Lys-OH")
        app._spps_on_calc()
        old_lys_row = app.spps_tree.get_children()[0]   # cycle 1 = Lys
        app.var_spps_seq.set("H-Gly-Phe-Leu-Phe-OH")     # 改了文本, 没点计算
        # 直接调用 setter 时带 expected_aa → 残基变了必须拒绝
        before = app.var_spps_seq.get()
        app._spps_set_protection(3, "Dde", expected_aa="Lys")
        assert app.var_spps_seq.get() == before, "不该写入已改动的位置"
        # 打开下拉 → 自动重算, 旧行 cycle 1 现在是 Phe (无候选), 不弹框
        app._spps_open_prot_editor(old_lys_row)
        cbs = [c for c in app.spps_tree.winfo_children()
               if isinstance(c, ttk.Combobox)]
        assert not cbs, "Phe 不该弹保护基下拉"
        assert "Phe" in app.status_var.get(), app.status_var.get()
        assert "(Dde)" not in app.var_spps_seq.get()
    finally:
        gui_mod.messagebox.showwarning = original
        app.destroy()


def test_gui_occupied_side_chain_gets_no_protection_candidates():
    from tof.gui import App
    app = App()
    try:
        app.notebook.select(1)
        app.update()
        app.var_spps_seq.set("H-Lys(AEEA-gGlu)-Phe-OH")
        app._spps_on_calc()
        app.update()
        lys = [r for r in app.spps_tree.get_children()
               if app.spps_tree.item(r, "values")[1] == "Lys"][0]
        app._spps_open_prot_editor(lys)
        cbs = [c for c in app.spps_tree.winfo_children()
               if isinstance(c, ttk.Combobox)]
        assert not cbs, "侧链被占用时不该弹下拉"
        assert "占用" in app.status_var.get(), app.status_var.get()
    finally:
        app.destroy()


# ------------------------------------------------------------
# data 层修复
# ------------------------------------------------------------

def test_applies_to_strips_whitespace():
    from tof.data import _parse_applies_to
    assert _parse_applies_to(" Lys ; Orn ; His ") == ["Lys", "Orn", "His"]
    assert _parse_applies_to("") == []


def test_force_inline_at_runtime_restores_tables():
    """运行期强制 inline 必须真正还原, 不能只改 source 标签."""
    import tof.data as D
    from tof import AMINO_ACID_RESIDUE, MODIFICATIONS

    AMINO_ACID_RESIDUE["FakeAA"] = 1.0
    MODIFICATIONS.setdefault("临时类别", {})["X"] = 1.0
    old_env = os.environ.get("TOF_DATA_FORCE_INLINE")
    os.environ["TOF_DATA_FORCE_INLINE"] = "1"
    try:
        D._init_data_layer()
        assert D._DATA_LAYER_SOURCE == "inline (forced)"
        assert "FakeAA" not in AMINO_ACID_RESIDUE
        assert "临时类别" not in MODIFICATIONS
    finally:
        if old_env is None:
            os.environ.pop("TOF_DATA_FORCE_INLINE", None)
        else:
            os.environ["TOF_DATA_FORCE_INLINE"] = old_env
        D._init_data_layer()   # 恢复 CSV 态, 不影响后续测试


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
