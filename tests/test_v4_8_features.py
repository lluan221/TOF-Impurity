"""v4.8 新功能测试: 7 个独立组合搜索 flag + Checkbutton GUI."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import tkinter as tk
from tof.analyze import analyze


def test_analyze_with_flags():
    """7 个 flag 独立启用 — 默认全 False 时不调用任何 combo."""
    theo = 200.0
    mz = 201.0
    r_all_off = analyze(theoretical_mass=theo, observed_mz=mz, charge=1,
                        tolerance_da=0.05,
                        search_single_aa_mod=False,
                        search_peptide_mod=False,
                        search_multi_mod_k2=False,
                        search_multi_mod_k3=False,
                        search_two_aa=False,
                        search_peptide_two_mods=False,
                        search_multi_loss=False)
    # 应该没有 combo 类别的候选 (单 AA / 多肽段 / 修饰 仍在, 仅 combo 类被筛掉)
    cats = {c.category for c in r_all_off.candidates}
    assert "组合修饰" not in cats, "全 False 时不应有 combo 候选"


def test_analyze_flags_overrides_combo_mode():
    """同时传 flag 和 combo_mode, flag 优先."""
    # combo_mode="single" 会启用 single_aa_mod; 但 flag 全 False → 全关
    r = analyze(theoretical_mass=200.0, observed_mz=201.0, charge=1,
                tolerance_da=0.05,
                combo_mode="single",
                search_single_aa_mod=False,
                search_peptide_mod=False,
                search_multi_mod_k2=False,
                search_multi_mod_k3=False,
                search_two_aa=False,
                search_peptide_two_mods=False,
                search_multi_loss=False)
    cats = {c.category for c in r.candidates}
    assert "组合修饰" not in cats, "flag 全 False 应覆盖 combo_mode='single'"


def test_analyze_backcompat_combo_mode():
    """旧 combo_mode 字符串仍可独立使用 (向后兼容)."""
    r = analyze(theoretical_mass=200.0, observed_mz=201.0, charge=1,
                tolerance_da=0.05,
                combo_mode="single")
    # single 启用 _gen_combo_single_aa_mod
    cats = {c.category for c in r.candidates}
    assert "组合修饰" in cats, "combo_mode='single' 应启用 combo"


def test_analyze_individual_flag_enables_subset():
    """只勾选 K=2 修饰 — 其它 flag 不启用. 用 GAG + delta_m 匹配 +Gly+O 验证."""
    # GAG 三残基 ~203; m/z = (203 + 71 - 57) + 1.0073 = 218.07 → +Gly, 但单 AA flag 关闭, 不命中
    # 改: 触发 1AA + 2mod 组合. 设 delta_m ≈ +Gly + O → 71.04 + 15.99 = 87.03
    theo = 203.09  # GAG
    mz = (theo + 87.03) + 1.00728
    r = analyze(theoretical_mass=theo, observed_mz=mz, charge=1,
                tolerance_da=0.05,
                sequence="GAG",
                search_single_aa_mod=False,  # 关 1AA×1mod
                search_multi_mod_k2=True,    # 只在 K=2 修饰
                )
    cats = {c.category for c in r.candidates}
    # K=2 修饰会产生 "组合修饰-多修饰" 类别候选 (即使不命中)
    has_combo = any(c.startswith("组合修饰") for c in cats)
    assert has_combo, f"K=2 flag 应启用 combo 候选, got cats={cats}"


def test_analyze_multi_loss_flag():
    """search_multi_loss=True 启用多缺失."""
    gly = 57.02146
    ala = 71.03711
    theo = gly + ala + gly + 18.01056
    mz = (theo - gly - ala) + 1.00728
    r = analyze(theoretical_mass=theo, observed_mz=mz, charge=1,
                tolerance_da=0.05, sequence="GAG",
                search_single_aa_mod=False,
                search_multi_loss=True,
                loss_count=2, loss_mode="truncation", mod_count=0)
    ml = [c for c in r.candidates if "多缺失" in c.category]
    assert len(ml) >= 1


def test_gui_app_has_3_checkbox_vars_v4_9():
    """v4.9 重构: GUI App 改为 3 个组合搜索 BooleanVar + v4.8 别名."""
    from tof.gui import App
    app = App()
    try:
        # v4.9 新 3 flag
        for name in ("var_search_aa_loss", "var_search_aa_insertion",
                     "var_search_byproduct"):
            assert hasattr(app, name), f"missing {name}"
            assert isinstance(getattr(app, name), tk.BooleanVar), \
                f"{name} 应为 BooleanVar"
        # v4.8 旧 flag 仍以别名形式存在 (向后兼容)
        for name in ("var_search_multi_loss", "var_search_single_aa_mod"):
            assert hasattr(app, name), f"missing alias {name}"
    finally:
        app.destroy()


def test_gui_treeview_no_name_column():
    """v4.8: Treeview 删除名称列, 5 列."""
    from tof.gui import App, _TREE_COLS
    cols = [c[0] for c in _TREE_COLS]
    assert "name" not in cols, f"name 列应删除, got {cols}"
    assert cols == ["matched", "category", "description", "delta_m", "deviation"]


def test_gui_multi_loss_subframe_hidden_by_default():
    """v4.9: sub_multi_loss 已合并到 cb_frame 常驻, 改测 cb_frame + K Combobox 启用状态.
    旧 7-checkbox 布局 bug (sub_multi_loss 与 cb_frame 同 row 重叠) 已修.
    """
    from tof.gui import App
    app = App()
    try:
        # cb_frame 常驻挂载
        assert app.cb_frame.winfo_manager() == "grid"
        # 默认 ☑氨基酸缺失 → K Combobox 应为 readonly 启用
        assert str(app.cmb_aa_loss_count.cget("state")) == "readonly"
        # 取消勾 → Combobox 应禁用
        app.var_search_aa_loss.set(False)
        app._on_combo_toggle()
        assert str(app.cmb_aa_loss_count.cget("state")) == "disabled"
        # 重新勾上 → 恢复 readonly
        app.var_search_aa_loss.set(True)
        app._on_combo_toggle()
        assert str(app.cmb_aa_loss_count.cget("state")) == "readonly"
    finally:
        app.destroy()


if __name__ == "__main__":
    tests = [fn for fn in dir() if fn.startswith("test_") and callable(globals()[fn])]
    failed = 0
    for fn in tests:
        try:
            globals()[fn]()
            print(f"  [PASS] {fn}")
        except Exception as e:
            print(f"  [FAIL] {fn}: {type(e).__name__}: {e}")
            failed += 1
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)