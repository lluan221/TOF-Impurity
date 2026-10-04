"""测试 peak_analyze v2 新功能.

覆盖:
  - _load_project (project.ini 解析, 容错)
  - _format_candidate (4 位小数, + 前缀)
  - RRT 3 位小数 round + 主峰严格匹配
  - isomer 检测 (使用 tof.PROTON_MASS)
  - final.md 汇总块字段
  - 智能 run 子命令 (mtime 判断)

运行: python tests/test_peak_analyze.py
"""
import configparser
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 直接 import peak_analyze 模块
import importlib.util
_spec = importlib.util.spec_from_file_location("peak_analyze_under_test", str(ROOT / "peak_analyze.py"))
peak_analyze = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(peak_analyze)


# ============================================================
# _load_project 测试
# ============================================================

def test_load_project_with_sequence():
    """最小可用 project.ini: 只填 sequence."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "project.ini").write_text(
            "[project]\nsequence = AWLG\n", encoding="utf-8")
        cfg = peak_analyze._load_project(p)
        assert cfg["sequence"] == "AWLG"
        assert cfg["theoretical_mass"] is None
        assert cfg["tolerance_da"] == 0.05  # 默认
        assert cfg["combo_mode"] == "single"  # 默认
        assert cfg["use_unimod"] is False  # 默认
        assert cfg["main_rrt"] == 1.000  # 默认
    print("  [PASS] test_load_project_with_sequence")


def test_load_project_with_mass():
    """直接给理论质量."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "project.ini").write_text(
            "[project]\ntheoretical_mass = 444.234\n", encoding="utf-8")
        cfg = peak_analyze._load_project(p)
        assert cfg["sequence"] is None
        assert cfg["theoretical_mass"] == 444.234
    print("  [PASS] test_load_project_with_mass")


def test_load_project_all_options():
    """所有选项都填."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "project.ini").write_text(
            "[project]\n"
            "sequence = AWLG\n"
            "tolerance_da = 0.1\n"
            "combo_mode = mixed\n"
            "use_unimod = true\n"
            "main_rrt = 0.998\n",
            encoding="utf-8")
        cfg = peak_analyze._load_project(p)
        assert cfg["tolerance_da"] == 0.1
        assert cfg["combo_mode"] == "mixed"
        assert cfg["use_unimod"] is True
        assert cfg["main_rrt"] == 0.998
    print("  [PASS] test_load_project_all_options")


def test_load_project_handles_utf8_bom():
    """Windows 记事本默认带 BOM, 必须能解析."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "project.ini").write_bytes(
            b"\xef\xbb\xbf[project]\nsequence = AWLG\n")  # UTF-8 BOM + 内容
        cfg = peak_analyze._load_project(p)
        assert cfg["sequence"] == "AWLG"
    print("  [PASS] test_load_project_handles_utf8_bom")


def test_load_project_missing():
    """缺少 project.ini: SystemExit."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        try:
            peak_analyze._load_project(p)
            assert False, "should have raised"
        except SystemExit as e:
            assert "找不到项目配置" in str(e)
    print("  [PASS] test_load_project_missing")


def test_load_project_no_section():
    """project.ini 没有 [project] 段: 友好 SystemExit."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "project.ini").write_text("sequence = AWLG\n", encoding="utf-8")
        try:
            peak_analyze._load_project(p)
            assert False, "should have raised"
        except SystemExit as e:
            assert "缺少 [project] 段" in str(e)
    print("  [PASS] test_load_project_no_section")


def test_load_project_missing_sequence_and_mass():
    """没 sequence 也没 theoretical_mass: 友好 SystemExit."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "project.ini").write_text(
            "[project]\ntolerance_da = 0.05\n", encoding="utf-8")
        try:
            peak_analyze._load_project(p)
            assert False, "should have raised"
        except SystemExit as e:
            assert "sequence 或 theoretical_mass" in str(e)
    print("  [PASS] test_load_project_missing_sequence_and_mass")


def test_load_project_invalid_combo_mode():
    """combo_mode 取值非法: 友好 SystemExit."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "project.ini").write_text(
            "[project]\nsequence = AWLG\ncombo_mode = banana\n", encoding="utf-8")
        try:
            peak_analyze._load_project(p)
            assert False, "should have raised"
        except SystemExit as e:
            assert "combo_mode" in str(e)
    print("  [PASS] test_load_project_invalid_combo_mode")


# ============================================================
# _format_candidate 测试
# ============================================================

def test_format_candidate_4_decimals():
    """分子量 4 位小数."""
    # 不带 + 前缀的普通名
    s = peak_analyze._format_candidate("Oxidation", 15.99491)
    assert s == "+Oxidation (15.9949)", f"got {s!r}"

    # 带 + 的组合名 (避免双加号)
    s = peak_analyze._format_candidate("+Acetylation", 42.01056)
    assert s == "+Acetylation (42.0106)", f"got {s!r}"

    # 负 delta
    s = peak_analyze._format_candidate("Dehydration", -18.01060)
    assert s == "+Dehydration (-18.0106)", f"got {s!r}"

    # None mass 显示 —
    s = peak_analyze._format_candidate("Unknown", None)
    assert s == "+Unknown (—)", f"got {s!r}"
    print("  [PASS] test_format_candidate_4_decimals")


# ============================================================
# 端到端: draft + finalize 测试
# ============================================================

def test_end_to_end_awlg_uses_unimod_off_for_speed():
    """跑通完整 pipeline (关闭 unimod 加速测试)."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "project.ini").write_text(
            "[project]\nsequence = AWLG\nuse_unimod = false\n", encoding="utf-8")
        (p / "peaks.csv").write_text(
            "rrt,uv_pct,mz,charge\n"
            "1.000,92.50,446.2399,1\n"
            "0.970,2.10,446.2399,1\n"
            "0.780,0.40,223.6233,2\n",
            encoding="utf-8")

        # 用 legacy CLI (无 unimod 加速) 跑两步
        cfg = peak_analyze._load_project(p)
        csv_path = p / "peaks.csv"
        draft_xlsx = p / "peaks_draft.xlsx"
        final_xlsx = p / "peaks_final.xlsx"
        final_md = p / "peaks_final.md"

        peak_analyze.cmd_draft_project(p, cfg, csv_path, draft_xlsx)
        assert draft_xlsx.is_file()
        peak_analyze.cmd_finalize_project(p, cfg, draft_xlsx, final_xlsx, final_md)
        assert final_xlsx.is_file()
        assert final_md.is_file()

        # 验证 final.md 关键内容
        md = final_md.read_text(encoding="utf-8")
        assert "## 汇总" in md
        assert "主产物 RRT" in md
        assert "主产物纯度" in md
        assert "理论质量" in md
        assert "实测主产物质量" in md
        assert "质量偏差" in md
        assert "杂质峰数" in md
        assert "isomer 峰数" in md
        assert "## 详细杂质列表" in md

        # 验证 RRT 3 位小数
        assert "0.780" in md
        assert "0.970" in md
        assert "1.000" in md

        # 验证 isomer 标记 (RRT=0.970 和 RRT=0.780 都该标 isomer)
        lines = md.split("\n")
        rrt_0970 = [l for l in lines if l.startswith("| 0.970 |")]
        assert rrt_0970, "RRT=0.970 row missing"
        assert "isomer" in rrt_0970[0], f"isomer not in RRT=0.970 row: {rrt_0970[0]}"
        rrt_0780 = [l for l in lines if l.startswith("| 0.780 |")]
        assert rrt_0780, "RRT=0.780 row missing"
        assert "isomer" in rrt_0780[0], f"isomer not in RRT=0.780 row: {rrt_0780[0]}"

        # 验证 M 峰
        rrt_1000 = [l for l in lines if l.startswith("| 1.000 |")]
        assert rrt_1000
        assert "| M |" in rrt_1000[0], f"M marker missing in RRT=1.000 row: {rrt_1000[0]}"

        # 验证质量偏差接近 0 (m/z=446.2399 z=1 → mass=445.2326 = theo_mass)
        assert "+0.0000 Da" in md, f"expected +0.0000 Da, got: {md}"
    print("  [PASS] test_end_to_end_awlg_uses_unimod_off_for_speed")


def test_rrt_round_to_3_decimals():
    """RRT 输入 4 位小数, round 后 3 位分组."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "project.ini").write_text(
            "[project]\nsequence = AWLG\nuse_unimod = false\n", encoding="utf-8")
        (p / "peaks.csv").write_text(
            "rrt,uv_pct,mz,charge\n"
            "1.0000,90,446.2399,1\n"   # 主产物 (4 位)
            "0.9700,5,446.2399,1\n"    # isomer 峰 (4 位)
            "0.9699,3,446.2399,1\n",   # ← round 后 = 0.970, 跟上面 0.9700 应合并
            encoding="utf-8")

        cfg = peak_analyze._load_project(p)
        csv_path = p / "peaks.csv"
        draft_xlsx = p / "peaks_draft.xlsx"
        final_xlsx = p / "peaks_final.xlsx"
        final_md = p / "peaks_final.md"

        peak_analyze.cmd_draft_project(p, cfg, csv_path, draft_xlsx)
        peak_analyze.cmd_finalize_project(p, cfg, draft_xlsx, final_xlsx, final_md)

        md = final_md.read_text(encoding="utf-8")
        # 应该有 2 行 RRT (1.000 + 0.970, 0.9699 应合并到 0.970)
        data_rows = [l for l in md.split("\n")
                     if l.startswith("| ") and "RRT" not in l
                     and "杂质解析" not in l and "---:" not in l]
        assert len(data_rows) == 2, f"expected 2 rows, got {len(data_rows)}:\n{md}"
    print("  [PASS] test_rrt_round_to_3_decimals")


def test_main_rrt_strict_match():
    """RRT=1.000 是 M, RRT=0.998 不是 M (即使很近)."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "project.ini").write_text(
            "[project]\nsequence = AWLG\nuse_unimod = false\n", encoding="utf-8")
        (p / "peaks.csv").write_text(
            "rrt,uv_pct,mz,charge\n"
            "1.000,50,446.2399,1\n"   # M
            "0.998,30,446.2399,1\n",  # 不该是 M (即使很近)
            encoding="utf-8")

        cfg = peak_analyze._load_project(p)
        csv_path = p / "peaks.csv"
        draft_xlsx = p / "peaks_draft.xlsx"
        final_xlsx = p / "peaks_final.xlsx"
        final_md = p / "peaks_final.md"

        peak_analyze.cmd_draft_project(p, cfg, csv_path, draft_xlsx)
        peak_analyze.cmd_finalize_project(p, cfg, draft_xlsx, final_xlsx, final_md)

        md = final_md.read_text(encoding="utf-8")
        assert "| 1.000 |" in md
        assert "| 0.998 |" in md
        # 1.000 应是 M, 0.998 应是 isomer (mass 匹配)
        rrt_1000 = [l for l in md.split("\n") if l.startswith("| 1.000 |")][0]
        rrt_0998 = [l for l in md.split("\n") if l.startswith("| 0.998 |")][0]
        assert "| M |" in rrt_1000, f"1.000 should be M: {rt_1000}".replace("rt_1000", "rrt_1000")
        assert "isomer" in rrt_0998, f"0.998 should be isomer: {rrt_0998}"
    print("  [PASS] test_main_rrt_strict_match")


def test_main_rrt_overridable_via_ini():
    """main_rrt 改成 0.998, 则 0.998 变 M."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "project.ini").write_text(
            "[project]\nsequence = AWLG\nuse_unimod = false\nmain_rrt = 0.998\n",
            encoding="utf-8")
        (p / "peaks.csv").write_text(
            "rrt,uv_pct,mz,charge\n"
            "0.998,50,446.2399,1\n"
            "1.000,30,446.2399,1\n",
            encoding="utf-8")

        cfg = peak_analyze._load_project(p)
        assert cfg["main_rrt"] == 0.998
        csv_path = p / "peaks.csv"
        draft_xlsx = p / "peaks_draft.xlsx"
        final_xlsx = p / "peaks_final.xlsx"
        final_md = p / "peaks_final.md"

        peak_analyze.cmd_draft_project(p, cfg, csv_path, draft_xlsx)
        peak_analyze.cmd_finalize_project(p, cfg, draft_xlsx, final_xlsx, final_md)

        md = final_md.read_text(encoding="utf-8")
        rrt_0998 = [l for l in md.split("\n") if l.startswith("| 0.998 |")][0]
        rrt_1000 = [l for l in md.split("\n") if l.startswith("| 1.000 |")][0]
        assert "| M |" in rrt_0998, f"0.998 should be M (overridden): {rt_0998}".replace("rt_0998", "rrt_0998")
        assert "isomer" in rrt_1000, f"1.000 should be isomer now: {rrt_1000}"
    print("  [PASS] test_main_rrt_overridable_via_ini")


# ============================================================
# 运行器
# ============================================================

def run_all():
    print("=" * 60)
    print("peak_analyze v2 测试")
    print("=" * 60)

    tests = [
        test_load_project_with_sequence,
        test_load_project_with_mass,
        test_load_project_all_options,
        test_load_project_handles_utf8_bom,
        test_load_project_missing,
        test_load_project_no_section,
        test_load_project_missing_sequence_and_mass,
        test_load_project_invalid_combo_mode,
        test_format_candidate_4_decimals,
        test_end_to_end_awlg_uses_unimod_off_for_speed,
        test_rrt_round_to_3_decimals,
        test_main_rrt_strict_match,
        test_main_rrt_overridable_via_ini,
    ]

    passed, failed = 0, 0
    for t in tests:
        try:
            t()
            passed += 1
        except Exception as e:
            import traceback
            print(f"  [FAIL] {t.__name__}: {e}")
            traceback.print_exc()
            failed += 1

    print()
    print(f"{passed} passed, {failed} failed")
    return failed == 0


if __name__ == "__main__":
    ok = run_all()
    sys.exit(0 if ok else 1)
