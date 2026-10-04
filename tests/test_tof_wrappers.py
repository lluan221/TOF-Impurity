"""测试 TOF-Parse.py 和 TOF-Report.py 包装层.

覆盖:
  - 模板创建 (peaks.xlsx 不存在时)
  - peaks.xlsx 读取 + draft 生成
  - peaks.csv 兼容
  - draft → final 完整流程
  - 错误处理 (缺 project.ini, 缺 peaks_draft.xlsx)
  - 数字格式 (4 位 mass, 3 位 RRT)

运行: python tests/test_tof_wrappers.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _venv_python() -> str:
    """返回 venv 的 python.exe 路径."""
    candidates = [
        ROOT.parent / "PythonProject" / ".venv" / "Scripts" / "python.exe",
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return sys.executable  # 兜底用当前


def _run_module(module_name: str, workdir: Path) -> tuple:
    """运行 python -m <module> 在 workdir 下, 返回 (exit, stdout, stderr)."""
    py = _venv_python()
    proc = subprocess.run(
        [py, str(ROOT / f"{module_name}.py")],
        cwd=str(workdir),
        capture_output=True, text=True, encoding="utf-8",
    )
    return proc.returncode, proc.stdout, proc.stderr


def _make_project_dir(td: Path) -> Path:
    """在临时目录建一个项目, 含 project.ini."""
    p = Path(td)
    (p / "project.ini").write_text(
        "[project]\nsequence = AWLG\nuse_unimod = false\n", encoding="utf-8")
    return p


def _make_peaks_xlsx(path: Path, rows: list):
    """写 peaks.xlsx (用 openpyxl)."""
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "MS信号"
    ws.append(["rrt", "uv_pct", "mz", "charge"])
    for r in rows:
        ws.append(r)
    wb.save(path)


# ============================================================
# TOF-Parse 测试
# ============================================================

def test_parse_creates_template_when_no_input():
    """首次运行 (无 peaks.xlsx/csv): 应自动创建 peaks.xlsx 模板."""
    with tempfile.TemporaryDirectory() as td:
        p = _make_project_dir(Path(td))
        # 复制 TOF-Parse.py 到临时目录 (因为 _app_dir 用 cwd, 但实际 TOF-Parse.py 路径是 ROOT)
        # 实际我们用 _run_module (cwd=临时目录), 但 .py 是从 ROOT 加载
        # 这模拟了双击 TOF-Parse.exe (exe 路径固定, cwd 任意) 的场景

        exit, out, err = _run_module("TOF-Parse", p)
        assert exit == 0, f"exit={exit}, out={out}, err={err}"
        assert "首次运行" in out, f"unexpected: {out}"
        assert (p / "peaks.xlsx").is_file(), "peaks.xlsx not created"
    print("  [PASS] test_parse_creates_template_when_no_input")


def test_parse_reads_xlsx():
    """peaks.xlsx 存在: 读取并生成 draft.xlsx."""
    with tempfile.TemporaryDirectory() as td:
        p = _make_project_dir(Path(td))
        _make_peaks_xlsx(p / "peaks.xlsx", [
            (1.000, 92.50, 446.2399, 1),
            (0.970, 2.10, 446.2399, 1),
            (0.780, 0.40, 223.6233, 2),
        ])

        exit, out, err = _run_module("TOF-Parse", p)
        assert exit == 0, f"exit={exit}, out={out}, err={err}"
        assert "读取: peaks.xlsx" in out
        assert (p / "peaks_draft.xlsx").is_file()
    print("  [PASS] test_parse_reads_xlsx")


def test_parse_reads_csv_as_fallback():
    """peaks.csv 存在但 peaks.xlsx 不存在: 读 CSV."""
    with tempfile.TemporaryDirectory() as td:
        p = _make_project_dir(Path(td))
        (p / "peaks.csv").write_text(
            "rrt,uv_pct,mz,charge\n1.000,90,446.2399,1\n", encoding="utf-8")

        exit, out, err = _run_module("TOF-Parse", p)
        assert exit == 0, f"exit={exit}, out={out}, err={err}"
        assert "peaks.csv" in out
        assert (p / "peaks_draft.xlsx").is_file()
    print("  [PASS] test_parse_reads_csv_as_fallback")


def test_parse_missing_project_ini():
    """缺 project.ini: 友好错误, exit 1."""
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        # 不建 project.ini
        exit, out, err = _run_module("TOF-Parse", p)
        assert exit == 1, f"expected exit 1, got {exit}"
        assert "project.ini" in out or "project.ini" in err
    print("  [PASS] test_parse_missing_project_ini")


# ============================================================
# TOF-Report 测试
# ============================================================

def test_report_generates_final_from_draft():
    """完整流程: peaks.xlsx → TOF-Parse → draft → TOF-Report → final."""
    with tempfile.TemporaryDirectory() as td:
        p = _make_project_dir(Path(td))
        _make_peaks_xlsx(p / "peaks.xlsx", [
            (1.000, 92.50, 446.2399, 1),
            (0.970, 2.10, 446.2399, 1),  # isomer
            (0.780, 0.40, 223.6233, 2),   # isomer (z=2)
        ])

        # Pass 1
        exit, out, _ = _run_module("TOF-Parse", p)
        assert exit == 0
        assert (p / "peaks_draft.xlsx").is_file()

        # Pass 2
        exit, out, _ = _run_module("TOF-Report", p)
        assert exit == 0, f"exit={exit}, out={out}"
        assert "完成" in out
        assert (p / "peaks_final.xlsx").is_file()
        assert (p / "peaks_final.md").is_file()

        # 验证 final.md 内容
        md = (p / "peaks_final.md").read_text(encoding="utf-8")
        assert "M" in md
        assert "isomer" in md
        assert "0.780" in md  # 3 位 RRT
        assert "445.2326" in md  # 4 位 mass (理论质量)
    print("  [PASS] test_report_generates_final_from_draft")


def test_report_missing_draft():
    """TOF-Report 找不到 draft.xlsx: 友好错误."""
    with tempfile.TemporaryDirectory() as td:
        p = _make_project_dir(Path(td))
        # 没 draft
        exit, out, err = _run_module("TOF-Report", p)
        assert exit == 1
        assert "peaks_draft.xlsx" in out or "peaks_draft.xlsx" in err
    print("  [PASS] test_report_missing_draft")


# ============================================================
# 4 位小数 / 3 位 RRT 数字格式
# ============================================================

def test_final_md_4_decimal_mass_and_3_decimal_rrt():
    """final.md 中质量 4 位, RRT 3 位."""
    with tempfile.TemporaryDirectory() as td:
        p = _make_project_dir(Path(td))
        _make_peaks_xlsx(p / "peaks.xlsx", [
            (1.000, 92.50, 446.2399, 1),
            (0.970, 2.10, 488.2509, 1),  # +42.0106 → +Ac
        ])

        _run_module("TOF-Parse", p)
        _run_module("TOF-Report", p)

        md = (p / "peaks_final.md").read_text(encoding="utf-8")
        # RRT 3 位
        assert "| 1.000 |" in md
        assert "| 0.970 |" in md
        # 质量 4 位 (Acetylation 42.0106)
        assert "42.0106" in md
    print("  [PASS] test_final_md_4_decimal_mass_and_3_decimal_rrt")


# ============================================================
# 运行器
# ============================================================

def run_all():
    print("=" * 60)
    print("TOF-Parse / TOF-Report 包装层测试")
    print("=" * 60)

    tests = [
        test_parse_creates_template_when_no_input,
        test_parse_reads_xlsx,
        test_parse_reads_csv_as_fallback,
        test_parse_missing_project_ini,
        test_report_generates_final_from_draft,
        test_report_missing_draft,
        test_final_md_4_decimal_mass_and_3_decimal_rrt,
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
