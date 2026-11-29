"""v4.3 GUI 冒烟测试.

不真弹窗口, 测:
1. App 能实例化不崩
2. _parse_seq_or_mass 函数化版能识别 GAG / 复杂序列 / 纯数字
3. 完整流程: 创建表单 → 写值 → 调 _run_and_display → Treeview 有行 → 关闭
"""
import importlib.util
import sys
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof import analyze
from tof.gui import App


def test_app_can_be_instantiated_and_destroyed():
    """App 能实例化 + 不崩 + 销毁."""
    app = App()
    try:
        assert app.title().startswith("TOF-Impurity v")
        # Treeview 已建, 列数 = _TREE_COLS 长度
        assert len(app.tree["columns"]) >= 5
    finally:
        app.destroy()


def test_ctrl_c_not_bound_on_entry():
    """Ctrl+C 不能在 Entry 上被 Treeview 的 _copy_selection 拦截.

    回归测试 BUG #25: bind_all 会拦截所有 widget, 导致 Entry 里 Ctrl+C
    复制文本失效. 现在 Treeview 用局部 bind, Entry 保留原生 Ctrl+C 行为.
    """
    app = App()
    try:
        # bind_all 在 Entry 上仍会触发, 但 tree.bind 不会渗透到 Entry
        # 检查 entry_seq 是否没有 _copy_selection 绑定
        bindings = app.entry_seq.bind("<Control-c>")
        assert bindings == "", (
            f"Entry 不应绑定 Ctrl+C (回归 BUG #25), got {bindings!r}"
        )
    finally:
        app.destroy()


def test_ctrl_c_bound_on_treeview():
    """Ctrl+C 必须在 Treeview 上绑定 (供复制行用)."""
    app = App()
    try:
        bindings = app.tree.bind("<Control-c>")
        assert bindings != "", "Treeview 应绑定 Ctrl+C"
    finally:
        app.destroy()


def test_parse_seq_or_mass_gag():
    """_parse_seq_or_mass("GAG") → 返回 (mass, '3-letter') 序列.

    注意: sequence_mass 把 GAG 转成 'GlyAlaGly' (按残基 1-letter 顺序拼的 3-letter).
    """
    app = App()
    try:
        mass, seq = app._parse_seq_or_mass("GAG")
        assert 200 < mass < 210, f"got {mass}"
        assert "Gly" in seq and "Ala" in seq and len(seq) == 9, f"got {seq}"
    finally:
        app.destroy()


def test_parse_seq_or_mass_pure_mass():
    """_parse_seq_or_mass("1234.5") → 返回 (1234.5, '')."""
    app = App()
    try:
        mass, seq = app._parse_seq_or_mass("1234.5")
        assert mass == 1234.5
        assert seq == ""
    finally:
        app.destroy()


def test_parse_seq_or_mass_complex():
    """_parse_seq_or_mass('H-Tyr-Leu-OH') → 返回 (合理 mass, 非空)."""
    app = App()
    try:
        mass, seq = app._parse_seq_or_mass("H-Tyr-Leu-OH")
        assert mass is not None and mass > 250
        assert seq  # 非空
    finally:
        app.destroy()


def test_parse_seq_or_mass_bad():
    """_parse_seq_or_mass('XXXbad') → 返回 (None, '')."""
    app = App()
    try:
        mass, seq = app._parse_seq_or_mass("XXXbad")
        assert mass is None
    finally:
        app.destroy()


def test_full_analyze_flow_fills_treeview():
    """写表单值 → 调 _on_analyze → Treeview 有行 + status 文字更新."""
    # monkey-patch messagebox 防止测试无 mainloop 时弹窗阻塞/抛错
    import tof.gui as gui_mod
    original_err = gui_mod.messagebox.showerror
    gui_mod.messagebox.showerror = lambda *a, **kw: None

    app = App()
    try:
        app.var_seq.set("GAG")
        # GAG 理论 ~203.09 Da, +质子 = 204.09728 ≈ 204.10, 完美命中
        app.var_mz.set("204.10")
        app.var_charge.set("1")
        app.var_tol.set("0.5")
        app.var_ppm.set("")
        app.var_search_byproduct.set(True)  # v4.9: 副产物叠加 (原 var_search_single_aa_mod 别名)
        app.var_unimod.set(False)

        app._on_analyze()

        assert len(app.results) >= 1, \
            f"results 应有 1 项, status: {app.status_var.get()}"
        rows = app.tree.get_children()
        assert len(rows) > 0, f"Treeview 应有行, status: {app.status_var.get()}"
        # 状态栏应反映解析完成
        status = app.status_var.get()
        assert "解析耗时" in status or "候选" in status, f"got: {status}"
        # SessionState 已同步
        assert app.state.theoretical_mass is not None, \
            f"state.theoretical_mass is None, status: {status}"
        # GAG 解析后 sequence_mass 返回 'GlyAlaGly' (1-letter 拼 3-letter 的顺序)
        assert "Gly" in app.state.sequence and "Ala" in app.state.sequence, \
            f"state.sequence: {app.state.sequence}"
    finally:
        gui_mod.messagebox.showerror = original_err
        app.destroy()


def test_sort_by_column_changes_order():
    """点击列标题: 升降序切换, 行顺序应改变."""
    app = App()
    try:
        app.var_seq.set("GAG")
        app.var_mz.set("205.10")
        app.var_charge.set("1")
        app.var_tol.set("0.5")
        app._on_analyze()
        # v7.0: 默认只看匹配; 排序测试需要未匹配行, 手动取消勾选
        app._var_filter_matched.set(False)
        # 第一次 sort_by → DESC, 第二次 → ASC
        app._sort_by("deviation")
        desc_deltas = [app.tree.item(i)["values"][5]   # v8.2: deviation 列
                       for i in app.tree.get_children()]
        app._sort_by("deviation")
        asc_deltas = [app.tree.item(i)["values"][5]    # v8.2: deviation 列
                      for i in app.tree.get_children()]
        # 升降序结果应不同 (排除只有 1 行的退化情况)
        assert len(desc_deltas) > 1, "需要至少 2 行才能验证排序"
        assert desc_deltas != asc_deltas, \
            f"DESC 与 ASC 应不同: desc={desc_deltas}\nasc={asc_deltas}"
    finally:
        app.destroy()


def test_window_fits_requested_content():
    """v7.0: 默认窗口必须装得下请求尺寸 (回归: SPPS 长标签曾把窗口撑到 1942px)."""
    app = App()
    try:
        app.update()
        # 内容请求尺寸不能超过屏幕 (旧 SPPS 标签曾请求 1942px)
        assert app.winfo_reqwidth() <= app.winfo_screenwidth(), \
            f"内容宽 {app.winfo_reqwidth()} > 屏幕宽 {app.winfo_screenwidth()}"
        assert app.winfo_reqheight() <= app.winfo_screenheight(), \
            f"内容高 {app.winfo_reqheight()} > 屏幕高 {app.winfo_screenheight()}"
        assert app.winfo_width() <= app.winfo_screenwidth()
        assert app.winfo_height() <= app.winfo_screenheight()
    finally:
        app.destroy()


def test_invalid_input_shows_error_no_crash():
    """非法输入: 弹 messagebox (拦截) + 程序不崩 + last_result 保持 None."""
    app = App()
    try:
        # 替换 messagebox.showerror 为空函数, 避免真的弹窗
        import tof.gui as gui_mod
        original = gui_mod.messagebox.showerror
        called = []
        gui_mod.messagebox.showerror = lambda *a, **kw: called.append((a, kw))
        try:
            app.var_seq.set("XXXbad")
            app.var_mz.set("205.10")
            app.var_charge.set("1")
            app.var_tol.set("0.05")
            app._on_analyze()
            assert len(called) >= 1, "应至少弹一次错误"
            assert len(app.results) == 0, "失败后 results 应保持空"
        finally:
            gui_mod.messagebox.showerror = original
    finally:
        app.destroy()


def test_reverse_example_button():
    """FIO 反向比对: 「载入示例」一键跑出 9 行."""
    app = App()
    try:
        app._on_reverse_load_example()
        assert len(app.rev_tree.get_children()) == 9
    finally:
        app.destroy()


def test_reverse_tab_runs():
    """FIO 反向比对页: 示例序列 + 示例峰 → Treeview 有 9 行."""
    app = App()
    try:
        app.rev_var_seq.set(
            "H-Gly-Ala-Lys(Boc)-Ser-Thr(tBu)-Gly-Arg(Pbf)-NH2")
        app.rev_var_cycle.set("5")
        app.rev_var_capped.set("2,4")
        text = (ROOT / "docs" / "fio_template"
                / "peaks_example.csv").read_text(encoding="utf-8")
        app.rev_peak_text.insert("1.0", text)
        app._on_reverse_run()
        assert len(app.rev_tree.get_children()) == 9
    finally:
        app.destroy()


# ============================================================
# 入口
# ============================================================

if __name__ == "__main__":
    tests = [
        test_app_can_be_instantiated_and_destroyed,
        test_parse_seq_or_mass_gag,
        test_parse_seq_or_mass_pure_mass,
        test_parse_seq_or_mass_complex,
        test_parse_seq_or_mass_bad,
        test_full_analyze_flow_fills_treeview,
        test_sort_by_column_changes_order,
        test_window_fits_requested_content,
        test_invalid_input_shows_error_no_crash,
        test_reverse_tab_runs,
        test_reverse_example_button,
    ]
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"[PASS] {fn.__name__}")
        except Exception as e:
            print(f"[FAIL] {fn.__name__}: {type(e).__name__}: {e}")
            failed += 1
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
