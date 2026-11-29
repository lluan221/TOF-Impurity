"""v8.2: 与 M 比较 / SPPS 侧链连接方式 / 序列清洗."""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof import analyze  # noqa: E402
from tof.report import (format_m_offset, format_report,  # noqa: E402
                        result_to_grouped_rows)
from tof.sequence import clean_sequence  # noqa: E402
from tof.spps import (SIDE_CHAIN_MODE_POST, SIDE_CHAIN_MODE_PRE,  # noqa: E402
                      SIDE_CHAIN_MODE_STEPWISE, normalize_side_chain_mode,
                      spps_cycles)


def _assert_close(got, want, tol=5e-4, msg=""):
    assert abs(got - want) <= tol, f"{msg}: got {got!r}, want {want!r}"


# ------------------------------------------------------------
# 序列清洗
# ------------------------------------------------------------

def test_clean_greek_letters_and_words():
    assert clean_sequence("α-MSH(1-13)") == "MSH"
    assert clean_sequence("beta-Ala") == "Ala"
    assert clean_sequence("gamma-Glu") == "Glu"
    assert clean_sequence("alfa-MSH") == "MSH"
    assert clean_sequence("β-Amyloid (1-42)") == "Amyloid"


def test_clean_keeps_chemical_prefixes_and_side_chains():
    assert clean_sequence("Ac-α-MSH") == "Ac-MSH"
    assert clean_sequence("H-Gly-Phe-Leu-Lys-OH") == "H-Gly-Phe-Leu-Lys-OH"
    assert clean_sequence("Lys(AEEA-AEEA-gGlu-C20)") == "Lys(AEEA-AEEA-gGlu-C20)"


def test_clean_keeps_residue_embedded_digits_and_decimals():
    assert clean_sequence("C20") == "C20"
    assert clean_sequence("445.2326") == "445.2326"
    assert clean_sequence("H2N-Gly-OH") == "H2N-Gly-OH"


def test_clean_edge_cases():
    assert clean_sequence("") == ""
    assert clean_sequence(None) == ""
    assert clean_sequence("1-42") == ""
    assert clean_sequence("﻿α-MSH\r\nbeta-Ala") == "MSH\nAla"
    # 全角数字/括号
    assert clean_sequence("α-MSH（１－１３）") == "MSH"


# ------------------------------------------------------------
# 与 M 比较
# ------------------------------------------------------------

def _result():
    return analyze(445.2326, 445.2326 + 42.0106 + 1.007276, 1, 0.05,
                   sequence="AWLG")


def test_format_m_offset():
    assert format_m_offset(0.0) == "M"
    assert format_m_offset(42.0106) == "M+42.0106"
    assert format_m_offset(-18.0106) == "M-18.0106"


def test_rows_have_m_offset():
    rows = result_to_grouped_rows(_result())
    assert rows
    assert rows[0]["m_offset"] == rows[0]["delta_m"]


def test_report_contains_m_comparison():
    text = format_report(_result())
    assert "理论母体 M" in text
    assert "实测峰相对 M" in text
    assert "与 M 比较" in text
    assert "M+42.0106" in text


def test_export_csv_json_contains_m_comparison():
    from tof.report import export_to_csv, export_to_json
    r = _result()
    with tempfile.TemporaryDirectory() as d:
        csv_path = os.path.join(d, "r.csv")
        json_path = os.path.join(d, "r.json")
        export_to_csv(r, csv_path)
        export_to_json(r, json_path)
        text = Path(csv_path).read_text(encoding="utf-8-sig")
        assert "与 M 比较" in text
        assert "M+42.0106" in text
        data = json.loads(Path(json_path).read_text(encoding="utf-8"))
        assert data["parameters"]["observed_m_compare"] == "M+42.0106"
        assert any(c.get("m_compare") == "M+42.0106"
                   for c in data["matched"])


# ------------------------------------------------------------
# SPPS 侧链连接方式
# ------------------------------------------------------------

SEQ = "H-Ala-Lys(AEEA-gGlu)-Phe-OH"


def test_side_chain_mode_normalize():
    assert normalize_side_chain_mode(None) == SIDE_CHAIN_MODE_PRE
    assert normalize_side_chain_mode("预装") == SIDE_CHAIN_MODE_PRE
    assert normalize_side_chain_mode("先接") == SIDE_CHAIN_MODE_STEPWISE
    assert normalize_side_chain_mode("后接（主链完成后）") == SIDE_CHAIN_MODE_POST
    try:
        normalize_side_chain_mode("bogus")
    except ValueError:
        pass
    else:
        raise AssertionError("未知 mode 应 ValueError")


def test_three_modes_have_same_final_mass():
    finals = []
    for mode in (SIDE_CHAIN_MODE_PRE, SIDE_CHAIN_MODE_STEPWISE,
                 SIDE_CHAIN_MODE_POST):
        res = spps_cycles(SEQ, side_chain_mode=mode)
        finals.append((res.final_mass_bare, res.final_mass_fmoc,
                       res.final_mass_intermediate))
    _assert_close(finals[0][0], finals[1][0], msg="bare")
    _assert_close(finals[0][1], finals[2][1], msg="fmoc")
    _assert_close(finals[0][2], finals[2][2], msg="mid")


def test_preassembled_is_default_and_backward_compatible():
    a = spps_cycles(SEQ)
    b = spps_cycles(SEQ, side_chain_mode=SIDE_CHAIN_MODE_PRE)
    assert [c.cycle for c in a.cycles] == [c.cycle for c in b.cycles]
    assert len(a.cycles) == 3          # 预装: 只有 3 个主链 cycle
    assert a.cycles[1].sequence == "Lys(AEEA-gGlu)-Phe"


def test_stepwise_side_steps_follow_anchor():
    res = spps_cycles(SEQ, side_chain_mode=SIDE_CHAIN_MODE_STEPWISE)
    assert [c.cycle for c in res.cycles] == [1, 2, 3, 4, 5]
    kinds = [c.kind for c in res.cycles]
    assert kinds == ["main", "main", "side", "side", "main"]
    assert [c.residue for c in res.cycles] == ["Phe", "Lys", "AEEA", "gGlu", "Ala"]
    # 锚点残基在侧链没接上时带保护基; 第一段侧链接上时减掉
    assert res.cycles[1].protections == ("Boc",)
    _assert_close(res.cycles[1].mass_intermediate, 615.2946, msg="Lys+Boc")
    _assert_close(res.cycles[2].mass_intermediate, 660.3161, msg="AEEA")
    # 主链继续接到 N 端时侧链已完整
    assert res.cycles[4].sequence == "Ala-Lys(AEEA-gGlu)-Phe"


def test_post_side_steps_after_main_chain():
    res = spps_cycles(SEQ, side_chain_mode=SIDE_CHAIN_MODE_POST)
    assert [c.cycle for c in res.cycles] == [1, 2, 3, 4, 5]
    kinds = [c.kind for c in res.cycles]
    assert kinds == ["main", "main", "main", "side", "side"]
    # 主链阶段没有侧链
    assert res.cycles[2].sequence == "Ala-Lys-Phe"
    _assert_close(res.cycles[2].mass_bare, 364.2111, msg="full main chain")
    # 后接阶段逐段补侧链
    assert res.cycles[3].sequence == "Ala-Lys(AEEA)-Phe"
    assert res.cycles[4].sequence == "Ala-Lys(AEEA-gGlu)-Phe"


def test_no_side_chain_modes_identical():
    a = spps_cycles("H-Gly-Phe-Leu-Lys-OH", side_chain_mode=SIDE_CHAIN_MODE_PRE)
    b = spps_cycles("H-Gly-Phe-Leu-Lys-OH", side_chain_mode=SIDE_CHAIN_MODE_POST)
    assert [(c.cycle, c.residue, c.mass_bare, c.mass_intermediate)
            for c in a.cycles] == \
           [(c.cycle, c.residue, c.mass_bare, c.mass_intermediate)
            for c in b.cycles]


def test_multiple_side_chain_anchors():
    seq = "H-Lys(AEEA)-Gly-Lys(gGlu)-OH"
    res = spps_cycles(seq, side_chain_mode=SIDE_CHAIN_MODE_POST)
    # 3 主链 + 1 gGlu (N 端锚点先接) + 1 AEEA (C 端锚点后接)
    assert len(res.cycles) == 5
    assert [c.kind for c in res.cycles] == \
        ["main", "main", "main", "side", "side"]
    # 终产物包含两段侧链
    assert res.cycles[-1].sequence == "Lys(AEEA)-Gly-Lys(gGlu)"
    _assert_close(res.final_mass_bare, 128.09501 + 145.07393 + 57.02147
                  + 128.09501 + 129.04261 + 18.01056, msg="multi anchor")


def test_multiple_anchors_final_mass_same_across_modes():
    seq = "Ac-Ala-Lys(AEEA)-Gly-Lys(gGlu)-Phe-NH2"
    finals = {}
    for mode in (SIDE_CHAIN_MODE_PRE, SIDE_CHAIN_MODE_STEPWISE,
                 SIDE_CHAIN_MODE_POST):
        res = spps_cycles(seq, side_chain_mode=mode)
        finals[mode] = (res.final_mass_bare, res.final_mass_fmoc,
                        res.final_mass_intermediate)
    _assert_close(finals[SIDE_CHAIN_MODE_PRE][0],
                  finals[SIDE_CHAIN_MODE_POST][0], msg="Ac multi bare")
    _assert_close(finals[SIDE_CHAIN_MODE_STEPWISE][1],
                  finals[SIDE_CHAIN_MODE_POST][1], msg="Ac multi fmoc")
    _assert_close(finals[SIDE_CHAIN_MODE_PRE][2],
                  finals[SIDE_CHAIN_MODE_STEPWISE][2], msg="Ac multi mid")


def test_export_spps_csv_has_step_column():
    from tof.spps import export_spps_csv
    res = spps_cycles(SEQ, side_chain_mode=SIDE_CHAIN_MODE_POST)
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "spps.csv")
        export_spps_csv(res, path)
        text = Path(path).read_text(encoding="utf-8-sig")
    assert "步骤" in text
    assert "侧链1" in text
    assert "侧链连接方式" in text


# ------------------------------------------------------------
# GUI
# ------------------------------------------------------------

def test_gui_clean_tab_exists_and_fills_analysis():
    from tof.gui import App
    app = App()
    try:
        tabs = [app.notebook.tab(i, "text") for i in app.notebook.tabs()]
        assert any("序列清洗" in t for t in tabs), tabs
        assert any("反向" in t for t in tabs), tabs
        app.clean_input.insert("1.0", "α-MSH(1-13)")
        app._on_clean_to_analyze()
        assert app.var_seq.get() == "MSH"
        assert app.notebook.index(app.notebook.select()) == 0
    finally:
        app.destroy()


def test_gui_clean_import_uses_edited_result():
    """v8.3.1: 清洗结果框可编辑, 导入解析必须用手工修正后的文本."""
    import tkinter as tk
    from tof.gui import App
    app = App()
    try:
        app.clean_input.insert("1.0", "α-MSH(1-13)")
        app._on_clean()
        app.clean_output.delete("1.0", tk.END)
        app.clean_output.insert("1.0", "Ac-Lys(Boc)")
        app._on_clean_to_analyze()
        assert app.var_seq.get() == "Ac-Lys(Boc)", app.var_seq.get()
    finally:
        app.destroy()


def test_gui_spps_default_post_mode():
    from tof.gui import App
    app = App()
    try:
        assert app.var_spps_side_mode.get() == "后接（主链完成后）"
        app.var_spps_seq.set(SEQ)
        app._spps_on_calc()
        rows = app.spps_tree.get_children()
        assert len(rows) == 5, len(rows)
        assert "侧1:" in str(app.spps_tree.item(rows[3], "values")[1])
    finally:
        app.destroy()


def test_gui_post_fill_last_side_step():
    from tof.gui import App
    app = App()
    try:
        app.var_spps_seq.set(SEQ)
        app._spps_on_calc()
        rows = app.spps_tree.get_children()
        app._spps_fill_to_main(rows[-1])
        assert app.var_seq.get() == "H-Ala-Lys(AEEA-gGlu)-Phe-OH", app.var_seq.get()
    finally:
        app.destroy()


def test_gui_post_allows_protection_on_side_chain_anchor():
    """后接模式: 锚点的侧链官能团还没接, 应允许改保护基."""
    from tkinter import ttk
    from tof.gui import App
    app = App()
    try:
        app.notebook.select(1)
        app.update()
        app.var_spps_seq.set(SEQ)
        app._spps_on_calc()
        app.update()
        lys = [r for r in app.spps_tree.get_children()
               if app.spps_tree.item(r, "values")[1] == "Lys"][0]
        app._spps_open_prot_editor(lys)
        cbs = [c for c in app.spps_tree.winfo_children()
               if isinstance(c, ttk.Combobox)]
        assert cbs, "后接模式锚点应弹保护基下拉"
        assert cbs[0].get() == "Boc"
    finally:
        app.destroy()


def test_gui_side_step_protection_is_blocked():
    from tkinter import ttk
    from tof.gui import App
    app = App()
    try:
        app.notebook.select(1)
        app.update()
        app.var_spps_seq.set(SEQ)
        app._spps_on_calc()
        app.update()
        side = [r for r in app.spps_tree.get_children()
                if "侧1:" in str(app.spps_tree.item(r, "values")[1])][0]
        app._spps_open_prot_editor(side)
        cbs = [c for c in app.spps_tree.winfo_children()
               if isinstance(c, ttk.Combobox)]
        assert not cbs, "侧链步骤不该弹保护基下拉"
        assert "侧链步骤" in app.status_var.get(), app.status_var.get()
    finally:
        app.destroy()


if __name__ == "__main__":
    failed = 0
    for name in sorted(n for n in dir() if n.startswith("test_")):
        fn = globals()[name]
        try:
            fn()
            print(f"[PASS] {name}")
        except Exception as e:
            print(f"[FAIL] {name}: {type(e).__name__}: {e}")
            failed += 1
    sys.exit(1 if failed else 0)
