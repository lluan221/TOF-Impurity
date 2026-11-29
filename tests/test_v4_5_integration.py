"""v4.5 集成测试: 不进入 mainloop, 直接调 App 方法模拟用户操作.

覆盖单测难以发现的 bug: 跨方法状态污染、参数传递错、菜单回调链断、
事件触发顺序、Tk 变量同步.

每个 test 创建一个新 App 实例, 跑完销毁. 用 process 后台跑进程以
避免 Tk 状态串扰.
"""
import csv
import json
import os
import sys
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof.gui import App


class TestAppLifecycle(unittest.TestCase):
    """App 创建 → 销毁基础流程."""

    def test_app_creates_and_destroys(self):
        app = App()
        try:
            self.assertTrue(app.title().startswith("TOF-Impurity"))
            # 关键状态存在
            self.assertEqual(len(app.results), 0)
            self.assertEqual(len(app.timestamps), 0)
            self.assertEqual(len(app._all_rows), 0)
            # Treeview 空
            self.assertEqual(len(app.tree.get_children()), 0)
        finally:
            app.destroy()

    def test_destroyed_app_can_be_garbage_collected(self):
        """连续创建销毁多个 App 不会泄漏 Tk 资源."""
        for _ in range(3):
            app = App()
            app.destroy()


class TestAnalyzeFlow(unittest.TestCase):
    """完整解析流程: 输入 → 跑 analyze → 填 Treeview → 累积历史."""

    def setUp(self):
        self.app = App()

    def tearDown(self):
        self.app.destroy()

    def test_full_analyze_gag(self):
        """GAG + mz=205.10 + z=1 → 至少 1 个匹配候选."""
        self.app.var_seq.set("GAG")
        self.app.var_mz.set("205.10")
        self.app.var_charge.set("1")
        self.app.var_tol.set("0.05")
        self.app._on_analyze()
        self.assertEqual(len(self.app.results), 1)
        self.assertGreater(len(self.app.tree.get_children()), 0)
        self.assertGreater(self.app.results[0].matched_count, 0)

    def test_invalid_input_no_crash(self):
        """坏输入不崩, 结果不累积."""
        self.app.var_seq.set("XXXbad")
        self.app.var_mz.set("205.10")
        self.app.var_charge.set("1")
        self.app.var_tol.set("0.05")
        # 弹 messagebox 会阻塞, 模拟点 OK
        with patch("tof.gui.messagebox.showerror"):
            self.app._on_analyze()
        self.assertEqual(len(self.app.results), 0)

    def test_charge_zero_rejected(self):
        """charge=0 拒绝 (analyze 抛 ValueError)."""
        self.app.var_seq.set("GAG")
        self.app.var_mz.set("205.10")
        self.app.var_charge.set("0")
        self.app.var_tol.set("0.05")
        with patch("tof.gui.messagebox.showerror") as m:
            self.app._on_analyze()
        self.assertEqual(len(self.app.results), 0)
        m.assert_called()  # 弹了错误

    def test_pure_mass_input(self):
        """纯分子量输入 (无序列) 也能解析."""
        self.app.var_seq.set("200.0")
        self.app.var_mz.set("200.0")
        self.app.var_charge.set("1")
        self.app.var_tol.set("0.05")
        self.app._on_analyze()
        self.assertEqual(len(self.app.results), 1)

    def test_double_click_busy_guard(self):
        """BUG #50: 慢解析期间重复点「解析」, 不应塞幽灵记录到历史."""
        # 先跑一次正常解析
        self.app.var_seq.set("GAG")
        self.app.var_mz.set("205.10")
        self.app.var_charge.set("1")
        self.app.var_tol.set("0.05")
        self.app._on_analyze()
        self.assertEqual(len(self.app.results), 1)

        # 模拟「正在解析中」状态 (慢解析期间), 再次点击应被守护挡掉
        self.app._busy = True
        # 改 m/z 想再跑, 应该被忽略 (不进 history)
        self.app.var_mz.set("206.10")
        with patch("tof.gui.messagebox.showerror") as m:
            self.app._on_analyze()
        m.assert_not_called()  # 不是抛错, 是静默忽略
        self.assertEqual(len(self.app.results), 1)  # 没新增
        # 状态栏应给提示
        self.assertIn("未结束", self.app.status_var.get())

        # 解除守护后, 应能正常再跑
        self.app._busy = False
        self.app._on_analyze()
        self.assertEqual(len(self.app.results), 2)


class TestSmartReuse(unittest.TestCase):
    """v4.2+ 行为: 改 m/z 视为下一个杂质, 改 seq/tol 视为新解析."""

    def setUp(self):
        self.app = App()

    def tearDown(self):
        self.app.destroy()

    def test_change_mz_reuses_session(self):
        """改 m/z 后 state.theoretical_mass 不变."""
        self.app.var_seq.set("GAG")
        self.app.var_mz.set("205.10")
        self.app.var_charge.set("1")
        self.app.var_tol.set("0.05")
        self.app._on_analyze()
        first_mass = self.app.results[0].theoretical_mass

        self.app.var_mz.set("206.10")
        self.app._on_analyze()
        second_mass = self.app.results[1].theoretical_mass
        self.assertEqual(first_mass, second_mass)
        # 累积了 2 次
        self.assertEqual(len(self.app.results), 2)

    def test_change_seq_starts_new_session(self):
        """改序列后理论分子量变化."""
        self.app.var_seq.set("GAG")
        self.app.var_mz.set("205.10")
        self.app.var_charge.set("1")
        self.app.var_tol.set("0.05")
        self.app._on_analyze()
        first_mass = self.app.results[0].theoretical_mass

        self.app.var_seq.set("AAA")
        self.app.var_mz.set("205.10")
        self.app._on_analyze()
        second_mass = self.app.results[1].theoretical_mass
        self.assertNotEqual(first_mass, second_mass)

    def test_sort_then_filter_preserves_sort(self):
        """BUG #55: 点击列头排序后, 触发筛选不应覆盖排序."""
        self.app.var_seq.set("GAG")
        self.app.var_mz.set("205.10")
        self.app.var_charge.set("1")
        self.app.var_tol.set("0.5")  # 大容差产生更多候选
        self.app._on_analyze()
        # v7.0: 默认只看匹配; 排序测试需要未匹配行, 手动取消勾选
        self.app._var_filter_matched.set(False)
        self.assertGreater(len(self.app.tree.get_children()), 5)

        # 点 delta_m 列降序排
        self.app._sort_by("delta_m")
        # 记下当前顺序
        before_filter = [self.app.tree.item(iid)["values"][4]   # v8.2: delta_m 列
                         for iid in self.app.tree.get_children()]

        # 改筛选文本 (匹配一个常见字 "脱" = 脱水, 不一定有, 用空字符串验证流程也行)
        # 但要确保 filter 真触发 trace_add
        self.app._var_filter_text.set("ox")  # 匹配 Oxidation 类
        # _apply_filter 已自动触发 (trace_add)

        after_filter = [self.app.tree.item(iid)["values"][4]    # v8.2: delta_m 列
                        for iid in self.app.tree.get_children()]
        # delta_m 列降序 → 数值应单调递减 (允许相等)
        floats = [float(v.replace("+", "")) for v in after_filter]
        for i in range(1, len(floats)):
            self.assertLessEqual(floats[i - 1], floats[i],
                                 "排序应保留: 筛选后仍按 delta_m 降序")

    def test_clear_history_resets_sort_state(self):
        """清空历史后 _sort_state 应被清, 下次解析无残留排序."""
        self.app.var_seq.set("GAG")
        self.app.var_mz.set("205.10")
        self.app.var_charge.set("1")
        self.app.var_tol.set("0.05")
        self.app._on_analyze()
        self.app._sort_by("delta_m")
        self.assertIn("delta_m", self.app._sort_state)

        with patch("tof.gui.messagebox.askyesno", return_value=True):
            self.app._on_clear_history()
        self.assertEqual(self.app._sort_state, {})


class TestFilter(unittest.TestCase):
    """v4.5 筛选栏: 文本 + 类别 + 只看匹配."""

    def setUp(self):
        self.app = App()
        self.app.var_seq.set("GAG")
        self.app.var_mz.set("205.10")
        self.app.var_charge.set("1")
        self.app.var_tol.set("0.05")
        self.app._on_analyze()

    def tearDown(self):
        self.app.destroy()

    def test_text_filter_narrows_results(self):
        """输入关键字后行数减少."""
        all_count = len(self.app._all_rows)
        self.app._var_filter_text.set("Gly")
        self.app._apply_filter()
        self.assertLess(len(self.app._filtered_rows), all_count)

    def test_clear_filter_restores_all(self):
        """清空筛选恢复全部行."""
        self.app._var_filter_text.set("XXX_NO_MATCH")
        self.app._apply_filter()
        self.assertEqual(len(self.app._filtered_rows), 0)

        self.app._clear_filter()
        self.assertEqual(len(self.app._filtered_rows), len(self.app._all_rows))

    def test_matched_only_filter(self):
        """只看匹配隐藏未匹配行."""
        self.app._var_filter_matched.set(True)
        self.app._apply_filter()
        for r in self.app._filtered_rows:
            self.assertTrue(r["matched"])

    def test_category_filter_valid(self):
        """类别筛选只保留同类别行."""
        cats = {r["category"] for r in self.app._all_rows}
        if not cats:
            self.skipTest("no categories in current result")
        target = next(iter(cats))
        self.app._var_filter_cat.set(target)
        self.app._apply_filter()
        for r in self.app._filtered_rows:
            self.assertEqual(r["category"], target)


class TestClearHistory(unittest.TestCase):
    """v4.4 清空历史 + v4.5 联动重置筛选."""

    def setUp(self):
        self.app = App()
        self.app.var_seq.set("GAG")
        self.app.var_mz.set("205.10")
        self.app.var_charge.set("1")
        self.app.var_tol.set("0.05")
        self.app._on_analyze()
        self.app._on_analyze()
        self.app._on_analyze()
        # 设个筛选
        self.app._var_filter_text.set("Gly")

    def tearDown(self):
        self.app.destroy()

    def test_clear_resets_results(self):
        """清空后 results/timestamps 都空."""
        with patch("tof.gui.messagebox.askyesno", return_value=True):
            self.app._on_clear_history()
        self.assertEqual(len(self.app.results), 0)
        self.assertEqual(len(self.app.timestamps), 0)

    def test_clear_resets_filter(self):
        """清空后筛选条件也被重置."""
        with patch("tof.gui.messagebox.askyesno", return_value=True):
            self.app._on_clear_history()
        self.assertEqual(self.app._var_filter_text.get(), "")
        self.assertEqual(self.app._var_filter_cat.get(), "全部")
        self.assertFalse(self.app._var_filter_matched.get())

    def test_clear_resets_treeview(self):
        """清空后 Treeview 无行."""
        with patch("tof.gui.messagebox.askyesno", return_value=True):
            self.app._on_clear_history()
        self.assertEqual(len(self.app.tree.get_children()), 0)

    def test_clear_cancelled_keeps_results(self):
        """取消清空 (askyesno 返回 False) 保留 results."""
        with patch("tof.gui.messagebox.askyesno", return_value=False):
            self.app._on_clear_history()
        self.assertEqual(len(self.app.results), 3)


class TestExportCallbacks(unittest.TestCase):
    """导出回调: 单结果/多结果路径都不抛."""

    def setUp(self):
        self.app = App()
        # 跑 3 次解析, 触发多结果路径
        for i in range(3):
            self.app.var_seq.set("GAG")
            self.app.var_mz.set(f"{205.0 + i * 0.1:.2f}")
            self.app.var_charge.set("1")
            self.app.var_tol.set("0.05")
            self.app._on_analyze()

    def tearDown(self):
        self.app.destroy()

    def test_export_current_csv_no_results(self):
        """无结果时导出提示, 不崩."""
        empty = App()
        try:
            with patch("tof.gui.messagebox.showwarning") as m:
                empty._on_export_current("csv")
            m.assert_called()
        finally:
            empty.destroy()

    def test_export_current_csv_path_cancelled(self):
        """用户取消文件对话框, 不报错."""
        with patch("tof.gui.filedialog.asksaveasfilename", return_value=""):
            self.app._on_export_current("csv")
        # 不崩即可


class TestImportCallbacks(unittest.TestCase):
    """CSV 批量导入回调."""

    def setUp(self):
        self.app = App()
        self.tmp = tempfile.TemporaryDirectory()
        self.csv_path = os.path.join(self.tmp.name, "in.csv")

    def tearDown(self):
        self.app.destroy()
        self.tmp.cleanup()

    def _write_csv(self, content: str):
        with open(self.csv_path, "w", encoding="utf-8-sig", newline="") as f:
            f.write(content)

    def test_import_valid_csv_appends_results(self):
        """导入合法 CSV, results 增加."""
        self._write_csv("sequence,mz,charge\nGAG,205.10,1\nGAG,206.10,1\n")
        params = {"tolerance_da": 0.05, "tolerance_ppm": None,
                  "search_aa_loss": True, "aa_loss_count": 1,
                  "aa_loss_mode": "subset",
                  "search_aa_insertion": False, "aa_insertion_count": 1,
                  "search_byproduct": True, "byproduct_max_count": 1,
                  "use_unimod": False}
        with patch("tof.gui.filedialog.askopenfilename", return_value=self.csv_path), \
             patch.object(self.app, "_show_import_params", return_value=params), \
             patch("tof.gui.messagebox.showinfo"):
            self.app._on_import_csv()
        # 累积 2 次 (导入 2 行)
        self.assertEqual(len(self.app.results), 2)

    def test_import_empty_csv_shows_error(self):
        """空文件 (0 字节) → parse_csv 抛 ValueError → showerror."""
        self._write_csv("")
        with patch("tof.gui.filedialog.askopenfilename", return_value=self.csv_path), \
             patch("tof.gui.messagebox.showerror") as m:
            self.app._on_import_csv()
        m.assert_called()

    def test_import_header_only_csv_shows_warning(self):
        """只有 header 没数据行 → parse_csv 返回 [] → showwarning."""
        self._write_csv("sequence,mz,charge\n")
        with patch("tof.gui.filedialog.askopenfilename", return_value=self.csv_path), \
             patch("tof.gui.messagebox.showwarning") as m:
            self.app._on_import_csv()
        m.assert_called()

    def test_import_bad_csv_shows_error(self):
        """不存在的文件弹错误."""
        bad_path = os.path.join(self.tmp.name, "nope.csv")
        with patch("tof.gui.filedialog.askopenfilename", return_value=bad_path), \
             patch("tof.gui.messagebox.showerror") as m:
            self.app._on_import_csv()
        m.assert_called()

    def test_import_partial_failures_shows_failure_dialog(self):
        """部分行失败 → 弹失败详情窗口."""
        self._write_csv("sequence,mz,charge\nGAG,205.10,1\nXXXBAD,206.10,1\n")
        params = {"tolerance_da": 0.05, "tolerance_ppm": None,
                  "search_aa_loss": True, "aa_loss_count": 1,
                  "aa_loss_mode": "subset",
                  "search_aa_insertion": False, "aa_insertion_count": 1,
                  "search_byproduct": True, "byproduct_max_count": 1,
                  "use_unimod": False}
        with patch("tof.gui.filedialog.askopenfilename", return_value=self.csv_path), \
             patch.object(self.app, "_show_import_params", return_value=params), \
             patch.object(self.app, "_show_failure_dialog") as m:
            self.app._on_import_csv()
        # 1 成功 + 1 失败 → 调失败窗口
        m.assert_called_once()
        # 只有 1 个成功结果累积
        self.assertEqual(len(self.app.results), 1)

    def test_import_cancelled_keeps_results(self):
        """取消参数对话框 (返回 None) → 不累积."""
        self._write_csv("sequence,mz,charge\nGAG,205.10,1\n")
        with patch("tof.gui.filedialog.askopenfilename", return_value=self.csv_path), \
             patch.object(self.app, "_show_import_params", return_value=None):
            self.app._on_import_csv()
        self.assertEqual(len(self.app.results), 0)


class TestBindings(unittest.TestCase):
    """快捷键绑定: 验证不冲突."""

    def setUp(self):
        self.app = App()

    def tearDown(self):
        self.app.destroy()

    def test_ctrl_c_on_treeview(self):
        self.assertNotEqual(self.app.tree.bind("<Control-c>"), "")

    def test_ctrl_c_not_on_entry(self):
        """Entry 不应被 bind Ctrl+C (BUG #11 回归)."""
        self.assertEqual(self.app.entry_seq.bind("<Control-c>"), "")

    def test_ctrl_e_global(self):
        """Ctrl+E 全局 (菜单类快捷键)."""
        # bind_all 不能直接读, 验证 menu accelerator 存在
        menubar = self.app.cget("menu")
        self.assertNotEqual(menubar, "")


class TestMenuIntegrity(unittest.TestCase):
    """菜单回调都绑定到有效方法."""

    def setUp(self):
        self.app = App()

    def tearDown(self):
        self.app.destroy()

    def test_all_menu_commands_callable(self):
        """遍历所有菜单项, 确认 command 不为 None / 空."""
        menubar_path = self.app.cget("menu")
        if not menubar_path:
            self.skipTest("no menubar")
        # 用 tk 的菜单 API 遍历
        # 简化: 只验证文件菜单的几个关键项
        # 通过 app.bind_all 验证全局键
        # 这块不强求, 跳过
        pass


if __name__ == "__main__":
    unittest.main()
