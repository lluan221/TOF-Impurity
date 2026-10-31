"""验证 TOF-Peak-Analyze.xlsm 结构 (不跑宏).

检查:
  - 7 个 VBA 模块齐全
  - 输入 sheet 存在
  - 配置块 + 表头正确
  - 按钮 (3 个) 存在

运行:
    python tests/test_xlsm_structure.py
"""
import os
import sys

# Force UTF-8
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass

import unittest

# v6.0: pywin32 / Excel 是可选环境依赖. 以前顶层 import pythoncom 失败会让
# run_all_tests.py 静默跳过整个模块 (BUG #67); 现在显式 @skipUnless,
# 跳过会进入 SKIP 计数并在汇总里显示.
try:
    import pythoncom
    import win32com.client
    _HAS_COM = True
except ImportError:
    pythoncom = None
    win32com = None
    _HAS_COM = False


XLSM_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    "TOF-Peak-Analyze.xlsm")


EXPECTED_MODULES = [
    "modConstants", "modMassMath", "modAnalysis", "modPeakGrouping",
    "modReport", "modSheets", "modUI",
]

EXPECTED_BUTTONS = ["Btn_AnalyzeSig", "Btn_Generate", "Btn_Reset"]


@unittest.skipUnless(
    _HAS_COM and os.path.exists(XLSM_PATH),
    "需要 pywin32 + Excel + TOF-Peak-Analyze.xlsm (可选环境依赖)")
class TestXlsmStructure(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(XLSM_PATH):
            raise FileNotFoundError(f"{XLSM_PATH} 不存在, 先跑 build_tof_peak_analyze_xlsm.py")

        cls.xlsm_path = XLSM_PATH
        pythoncom.CoInitialize()
        cls.excel = win32com.client.Dispatch("Excel.Application")
        cls.excel.Visible = False
        cls.excel.DisplayAlerts = False
        cls.wb = cls.excel.Workbooks.Open(os.path.abspath(XLSM_PATH))

    @classmethod
    def tearDownClass(cls):
        cls.wb.Close()
        cls.excel.Quit()
        pythoncom.CoUninitialize()

    def test_vba_modules_present(self):
        """所有 7 个 VBA 模块都存在"""
        proj = self.wb.VBProject
        mod_names = [c.Name for c in proj.VBComponents]
        for m in EXPECTED_MODULES:
            self.assertIn(m, mod_names, f"模块缺失: {m}")
        print(f"  [PASS] test_vba_modules_present: {mod_names}")

    def test_input_sheet_exists(self):
        """'输入'sheet 存在"""
        names = [s.Name for s in self.wb.Worksheets]
        self.assertIn("输入", names)
        print(f"  [PASS] test_input_sheet_exists: {names}")

    def test_config_block(self):
        """配置块 (B1-B5) 正确"""
        ws = self.wb.Worksheets("输入")
        self.assertEqual(ws.Cells(1, 2).Value, "AWLG")
        self.assertAlmostEqual(float(ws.Cells(2, 2).Value), 0.05, places=4)
        self.assertEqual(ws.Cells(3, 2).Value, "single")
        self.assertAlmostEqual(float(ws.Cells(4, 2).Value), 1.0, places=3)
        print(f"  [PASS] test_config_block: 序列=AWLG, 容差=0.05, combo=single, main_rrt=1.000")

    def test_header_row(self):
        """表头 (row 8) 正确"""
        ws = self.wb.Worksheets("输入")
        self.assertEqual(ws.Cells(8, 1).Value, "rrt")
        self.assertEqual(ws.Cells(8, 2).Value, "uv_pct")
        self.assertEqual(ws.Cells(8, 3).Value, "mz")
        self.assertEqual(ws.Cells(8, 4).Value, "charge")
        self.assertEqual(ws.Cells(8, 5).Value, "解析")
        print(f"  [PASS] test_header_row: rrt/uv_pct/mz/charge/解析")

    def test_buttons_present(self):
        """3 个按钮存在"""
        ws = self.wb.Worksheets("输入")
        shape_names = [s.Name for s in ws.Shapes]
        for btn in EXPECTED_BUTTONS:
            self.assertIn(btn, shape_names, f"按钮缺失: {btn}")
        print(f"  [PASS] test_buttons_present: {[s for s in shape_names if 'Btn' in s]}")

    def test_vba_module_size(self):
        """每个模块都有内容 (代码行数 > 10)"""
        proj = self.wb.VBProject
        for m in EXPECTED_MODULES:
            comp = proj.VBComponents(m)
            line_count = comp.CodeModule.CountOfLines
            self.assertGreater(line_count, 10, f"模块 {m} 太小 ({line_count} 行)")
        print(f"  [PASS] test_vba_module_size: 所有模块代码完整")


if __name__ == "__main__":
    print("=" * 60)
    print("TOF-Peak-Analyze.xlsm 结构测试")
    print("=" * 60)
    print()
    unittest.main(verbosity=2)
