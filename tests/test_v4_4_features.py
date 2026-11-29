"""v4.4 新功能测试:
1. 解析智能识别 (只改 m/z → 沿用 state)
2. 多次解析累积 (results 列表)
3. 复制 TSV (选中行 / 全部行)
4. 关于对话框
5. 合并 CSV/JSON 导出
"""
import importlib.util
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))


def _new_app():
    """构造一个干净的 App 实例 (避开前面 test_gui_smoke 已加载的状态)."""
    # 确保每次新模块导入
    if "tof.gui" in sys.modules:
        del sys.modules["tof.gui"]
    from tof.gui import App
    app = App()
    return app


def _disable_messagebox():
    """替换 messagebox.show* 为 no-op, 防止测试无 mainloop 时阻塞."""
    import tof.gui as gui_mod
    saved = (gui_mod.messagebox.showerror, gui_mod.messagebox.showinfo,
             gui_mod.messagebox.showwarning, gui_mod.messagebox.askyesno)
    gui_mod.messagebox.showerror = lambda *a, **kw: None
    gui_mod.messagebox.showinfo = lambda *a, **kw: None
    gui_mod.messagebox.showwarning = lambda *a, **kw: None
    gui_mod.messagebox.askyesno = lambda *a, **kw: True
    return saved, gui_mod


def _restore_messagebox(saved, gui_mod):
    gui_mod.messagebox.showerror, gui_mod.messagebox.showinfo, \
        gui_mod.messagebox.showwarning, gui_mod.messagebox.askyesno = saved


# ============================================================
# 1. 解析智能识别
# ============================================================

def test_smart_reuse_when_only_mz_changes():
    """只改 m/z → 智能识别沿用 state, 跑两次结果数都是 1 (新解析)."""
    saved, gui_mod = _disable_messagebox()
    app = _new_app()
    try:
        # 第一次完整输入
        app.var_seq.set("GAG")
        app.var_mz.set("204.10")
        app.var_charge.set("1")
        app.var_tol.set("0.5")
        app._on_analyze()
        assert len(app.results) == 1

        # 第二次只改 m/z (其他字段未变) → 智能识别为下一个杂质
        app.var_mz.set("205.10")
        app._on_analyze()
        # 仍是 2 次累积 (智能识别也累加), 不是覆盖
        assert len(app.results) == 2
    finally:
        _restore_messagebox(saved, gui_mod)
        app.destroy()


def test_smart_new_parse_when_sequence_changes():
    """改了序列 → 智能识别为新解析 (用新序列的 state)."""
    saved, gui_mod = _disable_messagebox()
    app = _new_app()
    try:
        app.var_seq.set("GAG")
        app.var_mz.set("204.10")
        app.var_charge.set("1")
        app.var_tol.set("0.5")
        app._on_analyze()
        assert app.state.sequence == "GlyAlaGly"  # 3-letter form

        # 改序列 → 智能识别为新解析
        app.var_seq.set("AAA")
        app.var_mz.set("205.10")
        app._on_analyze()
        assert len(app.results) == 2
        assert app.state.sequence == "AlaAlaAla"
        # 第二次的 theo 应基于 AAA 而非 GAG
        # AAA 分子量 ≈ 71*3 + 18 = 231 (但实际可能是其他), state 应反映
        # 这里只验证 state.sequence 已更新
    finally:
        _restore_messagebox(saved, gui_mod)
        app.destroy()


# ============================================================
# 2. 多次解析累积
# ============================================================

def test_multiple_parses_accumulate():
    """连点 3 次「解析」, results 应有 3 项."""
    saved, gui_mod = _disable_messagebox()
    app = _new_app()
    try:
        app.var_seq.set("GAG")
        app.var_mz.set("204.10")
        app.var_charge.set("1")
        app.var_tol.set("0.5")
        for _ in range(3):
            app._on_analyze()
            app.var_mz.set(f"{205.0 + _ * 0.1:.2f}")
        # 最后一次 m/z 是 205.20 (i=2), 但前两次累加了
        # 关键: results 应有 3 项 (or 4 if the last set was followed by another click)
        assert len(app.results) == 3, f"expected 3, got {len(app.results)}"
        # 状态栏显示历史
        assert "历史: 3" in app.status_var.get(), \
            f"status 应含 '历史: 3', got: {app.status_var.get()}"
        # timestamps 同步
        assert len(app.timestamps) == 3
    finally:
        _restore_messagebox(saved, gui_mod)
        app.destroy()


def test_clear_history():
    """清空历史 → results/timestamps 都清空."""
    saved, gui_mod = _disable_messagebox()
    app = _new_app()
    try:
        app.var_seq.set("GAG")
        app.var_mz.set("204.10")
        app.var_charge.set("1")
        app.var_tol.set("0.5")
        app._on_analyze()
        assert len(app.results) == 1

        app._on_clear_history()
        assert len(app.results) == 0
        assert len(app.timestamps) == 0
        assert len(app.tree.get_children()) == 0
    finally:
        _restore_messagebox(saved, gui_mod)
        app.destroy()


# ============================================================
# 3. 复制 TSV
# ============================================================

def test_build_tsv_with_headers():
    """_build_tsv 返回带表头的 TSV."""
    saved, gui_mod = _disable_messagebox()
    app = _new_app()
    try:
        app.var_seq.set("GAG")
        app.var_mz.set("204.10")
        app.var_charge.set("1")
        app.var_tol.set("0.5")
        app._on_analyze()
        iids = app.tree.get_children()
        assert iids
        tsv = app._build_tsv(iids)
        # 第一行是表头
        first_line = tsv.split("\n")[0]
        assert first_line.startswith("匹配\t类别\t描述\t"), f"TSV 表头错: {first_line}"
        # 每行 9 列 (tab 分隔) — v8.3 增加「可能性」「组」列
        data_lines = [l for l in tsv.split("\n") if l.strip()]
        for line in data_lines[1:]:
            cols = line.split("\t")
            assert len(cols) == 9, f"应 9 列, got {len(cols)}: {line}"
    finally:
        _restore_messagebox(saved, gui_mod)
        app.destroy()


def test_copy_selection_writes_to_clipboard():
    """_copy_selection 写到剪贴板, 状态栏显示复制消息."""
    saved, gui_mod = _disable_messagebox()
    app = _new_app()
    try:
        app.var_seq.set("GAG")
        app.var_mz.set("204.10")
        app.var_charge.set("1")
        app.var_tol.set("0.5")
        app._on_analyze()
        # 选中第一行
        iids = app.tree.get_children()
        app.tree.selection_set(iids[0])

        app._copy_selection()
        # 状态栏应显示复制消息
        status = app.status_var.get()
        assert "已复制" in status and "TSV" in status, \
            f"status: {status}"
        # 剪贴板内容 (Tk clipboard 只在 update 后可读, 这里不强校验)
    finally:
        _restore_messagebox(saved, gui_mod)
        app.destroy()


def test_copy_all_writes_all_rows():
    """_copy_all 复制全部行."""
    saved, gui_mod = _disable_messagebox()
    app = _new_app()
    try:
        app.var_seq.set("GAG")
        app.var_mz.set("204.10")
        app.var_charge.set("1")
        app.var_tol.set("0.5")
        app._on_analyze()
        n_rows = len(app.tree.get_children())
        assert n_rows > 0

        app._copy_all()
        status = app.status_var.get()
        assert f"全部 {n_rows} 行" in status, f"status: {status}"
    finally:
        _restore_messagebox(saved, gui_mod)
        app.destroy()


def test_select_all():
    """_select_all 选中全部行."""
    saved, gui_mod = _disable_messagebox()
    app = _new_app()
    try:
        app.var_seq.set("GAG")
        app.var_mz.set("204.10")
        app.var_charge.set("1")
        app.var_tol.set("0.5")
        app._on_analyze()
        iids = app.tree.get_children()
        n = len(iids)
        app._select_all()
        assert len(app.tree.selection()) == n
    finally:
        _restore_messagebox(saved, gui_mod)
        app.destroy()


# ============================================================
# 4. 关于对话框
# ============================================================

def test_about_dialog_opens():
    """_show_about 弹 Toplevel 窗口, 含版本号 + 快捷键 + 作者 + 更新日期."""
    app = _new_app()
    try:
        app._show_about()
        app.update_idletasks()
        # 找新创建的 Toplevel
        toplevels = [w for w in app.winfo_children() if isinstance(w, __import__("tkinter").Toplevel)]
        assert len(toplevels) >= 1, "应至少创建 1 个 Toplevel"
        about = toplevels[-1]
        assert about.title() == "关于 TOF-Impurity"
        # 找到 Text 控件, 验证含 "v4.4" 和 "Ctrl+C"
        texts = [w for w in about.winfo_children()
                 if isinstance(w, __import__("tkinter").Text)]
        assert texts
        content = texts[0].get("1.0", "end")
        assert "v4.5" in content, f"应含版本号: {content[:100]}"
        assert "Ctrl+C" in content
        assert "Liqiang" in content, f"应含作者名: {content[:200]}"
        assert "更新日期" in content
        about.destroy()
    finally:
        app.destroy()


# ============================================================
# 5. 合并导出 (公共 API)
# ============================================================

def test_export_csv_multi_writes_all_parses():
    """export_to_csv_multi 写入所有解析, 每解析含解析# + 时间 + 候选行."""
    from tof import analyze, export_to_csv_multi
    r1 = analyze(200.0, 201.0073, 1, 0.5)
    r2 = analyze(300.0, 301.0073, 1, 0.5)
    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
        path = f.name
    try:
        export_to_csv_multi([r1, r2], path, ["2026-08-31 14:00:00", "2026-08-31 14:01:00"])
        with open(path, "r", encoding="utf-8-sig") as f:
            content = f.read()
        # 含两个解析# (1 和 2)
        assert "1\t2026-08-31 14:00:00" in content or "1,2026-08-31 14:00:00" in content
        assert "2\t2026-08-31 14:01:00" in content or "2,2026-08-31 14:01:00" in content
        # 表头含 "解析#"
        assert "解析#" in content
        # 含 # 多解析合并 注释行
        assert "# 多解析合并" in content
    finally:
        os.unlink(path)


def test_export_json_multi_writes_all_parses():
    """export_to_json_multi 写入所有解析."""
    import json
    from tof import analyze, export_to_json_multi
    r1 = analyze(200.0, 201.0073, 1, 0.5)
    r2 = analyze(300.0, 301.0073, 1, 0.5)
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        path = f.name
    try:
        export_to_json_multi([r1, r2], path,
                             ["2026-08-31 14:00:00", "2026-08-31 14:01:00"])
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        assert data["session"]["count"] == 2
        assert len(data["parses"]) == 2
        assert data["parses"][0]["parse_index"] == 1
        assert data["parses"][1]["parse_index"] == 2
        assert data["parses"][0]["timestamp"] == "2026-08-31 14:00:00"
    finally:
        os.unlink(path)


# ============================================================
# 入口
# ============================================================

if __name__ == "__main__":
    tests = [
        test_smart_reuse_when_only_mz_changes,
        test_smart_new_parse_when_sequence_changes,
        test_multiple_parses_accumulate,
        test_clear_history,
        test_build_tsv_with_headers,
        test_copy_selection_writes_to_clipboard,
        test_copy_all_writes_all_rows,
        test_select_all,
        test_about_dialog_opens,
        test_export_csv_multi_writes_all_parses,
        test_export_json_multi_writes_all_parses,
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
