"""v4.5 新功能测试: 过滤 / 选择性导出 / CSV 批量导入."""
from __future__ import annotations

import csv
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof.analyze import AnalysisResult, MatchCandidate, analyze
from tof.importers import batch_analyze, parse_csv
from tof.report import (
    export_to_csv_multi,
    export_to_json_multi,
    result_to_rows,
)


def _mk_candidate(name: str, mass_delta: float, deviation: float,
                  category: str, matched: bool = True) -> MatchCandidate:
    return MatchCandidate(
        name=name, description=f"{name} desc",
        mass_delta=mass_delta, deviation=deviation,
        category=category, matched=matched,
    )


def _mk_result(seq: str, mz: float, charge: int = 1) -> AnalysisResult:
    return analyze(theoretical_mass=200.0, observed_mz=mz, charge=charge,
                   tolerance_da=0.05, sequence=seq, combo_mode="off")


class TestSelectiveExport(unittest.TestCase):
    """export_*_multi 的 selected_indices 参数."""

    def setUp(self):
        self.results = [_mk_result("GAG", 205.10 + i * 0.1) for i in range(3)]
        self.timestamps = [f"2026-09-14 12:0{i}:00" for i in range(3)]

    def test_csv_default_none_means_all(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.csv")
            export_to_csv_multi(self.results, path, self.timestamps)
            self.assertTrue(Path(path).exists())
            with open(path, encoding="utf-8-sig") as f:
                rows = list(csv.reader(f))
            # 找 "解析#" 行的数量
            data_rows = [r for r in rows if r and r[0].isdigit() and r[0] != "#"]
            self.assertGreater(len(data_rows), 0)

    def test_csv_with_selected_indices(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.csv")
            export_to_csv_multi(self.results, path, self.timestamps,
                                selected_indices=[0, 2])
            with open(path, encoding="utf-8-sig") as f:
                text = f.read()
            # 第 1 个和第 3 个 m/z 应出现, 第 2 个不应出现
            self.assertIn("205.1", text)
            self.assertIn("205.3", text)
            # 中间那个 (205.2) 不应出现
            self.assertNotIn("205.2", text)

    def test_json_with_selected_indices(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.json")
            export_to_json_multi(self.results, path, self.timestamps,
                                 selected_indices=[1])
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            self.assertEqual(data["session"]["count"], 1)
            self.assertEqual(data["parses"][0]["parameters"]["observed_mz"], 205.2)


class TestCsvImport(unittest.TestCase):
    """parse_csv + batch_analyze."""

    def test_parse_csv_basic(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.csv")
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["sequence", "mz", "charge"])
                w.writerow(["GAG", "205.0971", "1"])
                w.writerow(["GAG", "206.1000", "1"])
            rows = parse_csv(path)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["sequence"], "GAG")
            self.assertEqual(rows[0]["mz"], "205.0971")

    def test_parse_csv_case_insensitive_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.csv")
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["Sequence", "MZ", "Charge"])
                w.writerow(["GAG", "205.0971", "1"])
            rows = parse_csv(path)
            self.assertEqual(rows[0]["sequence"], "GAG")
            self.assertEqual(rows[0]["mz"], "205.0971")
            self.assertEqual(rows[0]["charge"], "1")

    def test_parse_csv_with_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.csv")
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["seq", "z", "mz", "label"])
                w.writerow(["GAG", "1", "205.0971", "main"])
            rows = parse_csv(path)
            self.assertEqual(rows[0]["sequence"], "GAG")
            self.assertEqual(rows[0]["charge"], "1")
            self.assertEqual(rows[0]["label"], "main")

    def test_parse_csv_skips_comment_lines(self):
        """以 # 开头的行视为注释, 跳过."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.csv")
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                f.write("# TOF-Impurity batch import\n")
                f.write("# Generated 2026-09-14\n")
                f.write("sequence,mz,charge\n")
                f.write("# in-line comment about row\n")
                f.write("GAG,205.1,1\n")
                f.write("# another comment\n")
                f.write("GAG,206.1,1\n")
            rows = parse_csv(path)
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["sequence"], "GAG")
            self.assertEqual(rows[1]["sequence"], "GAG")

    def test_parse_csv_handles_extra_cells(self):
        """数据行比 header 多 cell 时不崩 (防御)."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.csv")
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["sequence", "mz"])
                w.writerow(["GAG", "205.1", "extra_cell", "another"])
            rows = parse_csv(path)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["sequence"], "GAG")
            self.assertEqual(rows[0]["mz"], "205.1")

    def test_parse_csv_strips_utf8_bom_from_header(self):
        """Excel 导出的 CSV 第一个 header 可能带 BOM, 应正确处理."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.csv")
            # 模拟 Excel: 首字节 BOM (U+FEFF), 后续 utf-8 文本
            with open(path, "wb") as f:
                f.write(b"\xef\xbb\xbf")  # UTF-8 BOM
                f.write(b"sequence,mz,charge\n")
                f.write(b"GAG,205.1,1\n")
            rows = parse_csv(path)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["sequence"], "GAG")
            self.assertEqual(rows[0]["mz"], "205.1")
            self.assertEqual(rows[0]["charge"], "1")

    def test_batch_analyze_basic(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.csv")
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["sequence", "mz", "charge"])
                w.writerow(["GAG", "205.0971", "1"])
                w.writerow(["GAG", "206.1000", "1"])
            rows = parse_csv(path)
            results, failures = batch_analyze(rows)
            self.assertEqual(len(results), 2)
            self.assertEqual(len(failures), 0)
            self.assertGreater(results[0].matched_count, 0)

    def test_batch_analyze_skip_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.csv")
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["sequence", "mz", "charge"])
                w.writerow(["GAG", "205.0971", "1"])  # OK
                w.writerow(["GAG", "", "1"])          # 缺 mz
                w.writerow(["XXXBAD", "100.0", "1"])  # 序列无法解析
                w.writerow(["GAG", "206.1000", "1"])  # OK
            rows = parse_csv(path)
            results, failures = batch_analyze(rows)
            self.assertEqual(len(results), 2)
            self.assertEqual(len(failures), 2)
            # failures 的 row_idx 应是 1 和 2
            self.assertEqual(failures[0][0], 1)
            self.assertEqual(failures[1][0], 2)

    def test_batch_analyze_rejects_non_integer_charge(self):
        """charge=2.5 不能静默截断成 2, 必须失败."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.csv")
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["sequence", "mz", "charge"])
                w.writerow(["GAG", "205.0971", "2.5"])  # 非整数
                w.writerow(["GAG", "206.1000", "2"])    # OK
            rows = parse_csv(path)
            results, failures = batch_analyze(rows)
            self.assertEqual(len(results), 1)
            self.assertEqual(len(failures), 1)
            self.assertIn("charge", failures[0][1])

    def test_batch_analyze_accepts_integer_float_charge(self):
        """charge='2.0' (float 表示整数) 应被接受."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.csv")
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["sequence", "mz", "charge"])
                w.writerow(["GAG", "205.0971", "2.0"])
            rows = parse_csv(path)
            results, failures = batch_analyze(rows)
            self.assertEqual(len(results), 1)
            self.assertEqual(len(failures), 0)

    def test_batch_analyze_per_row_params(self):
        """每行的可选列覆盖默认值."""
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.csv")
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["sequence", "mz", "charge", "tolerance_da"])
                w.writerow(["GAG", "205.0971", "1", "0.50"])  # 大容差
                w.writerow(["GAG", "205.0971", "1", "0.001"])  # 小容差
            rows = parse_csv(path)
            results, _ = batch_analyze(rows)
            self.assertEqual(len(results), 2)
            # 大容差应匹配更多候选
            self.assertGreaterEqual(
                results[0].matched_count,
                results[1].matched_count
            )

    def test_batch_analyze_progress_callback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "in.csv")
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["sequence", "mz", "charge"])
                w.writerow(["GAG", "205.0971", "1"])
                w.writerow(["GAG", "206.1000", "1"])
            rows = parse_csv(path)
            calls = []
            batch_analyze(rows, progress_cb=lambda i, t: calls.append((i, t)))
            self.assertEqual(calls[0], (0, 2))
            self.assertEqual(calls[-1], (2, 2))


class TestResultToRowsShape(unittest.TestCase):
    """result_to_rows 的字段用于过滤, 验证必要字段都在."""

    def test_rows_have_filter_keys(self):
        r = _mk_result("GAG", 205.10)
        rows = result_to_rows(r)
        self.assertGreater(len(rows), 0)
        for row in rows:
            for key in ("name", "description", "category", "matched"):
                self.assertIn(key, row)


class TestAnalyzeInputValidation(unittest.TestCase):
    """BUG #51: analyze() 应拒绝非法边界值 (≤0 的 mz/theo/tol/ppm)."""

    def test_negative_theoretical_mass_rejected(self):
        with self.assertRaises(ValueError):
            analyze(theoretical_mass=-1.0, observed_mz=100.0, charge=1)

    def test_zero_theoretical_mass_rejected(self):
        with self.assertRaises(ValueError):
            analyze(theoretical_mass=0.0, observed_mz=100.0, charge=1)

    def test_negative_observed_mz_rejected(self):
        with self.assertRaises(ValueError):
            analyze(theoretical_mass=100.0, observed_mz=-1.0, charge=1)

    def test_zero_observed_mz_rejected(self):
        with self.assertRaises(ValueError):
            analyze(theoretical_mass=100.0, observed_mz=0.0, charge=1)

    def test_negative_tolerance_da_rejected(self):
        with self.assertRaises(ValueError):
            analyze(theoretical_mass=100.0, observed_mz=100.0,
                    charge=1, tolerance_da=-0.05)

    def test_negative_tolerance_ppm_rejected(self):
        """之前负 ppm 静默被忽略 (fallback 到 Da), 应显式抛错."""
        with self.assertRaises(ValueError):
            analyze(theoretical_mass=100.0, observed_mz=100.0,
                    charge=1, tolerance_ppm=-5.0)

    def test_zero_tolerance_ppm_falls_back_to_da(self):
        """tolerance_ppm=0 不是错, 是用户没设, 应回落到 Da-only (向后兼容)."""
        r = analyze(theoretical_mass=100.0, observed_mz=100.0,
                    charge=1, tolerance_da=0.5, tolerance_ppm=0.0)
        self.assertIsNotNone(r)
        self.assertGreater(len(r.candidates), 0)


if __name__ == "__main__":
    unittest.main()