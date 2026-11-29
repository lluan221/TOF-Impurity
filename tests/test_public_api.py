"""公共 API 烟雾测试."""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import tof


def test_sequence_mass_gag():
    """GAG 三肽 round-trip."""
    seq, mass = tof.sequence_mass("GAG")
    assert seq == "GlyAlaGly"
    assert abs(mass - 203.0907) < 0.01


def test_sequence_mass_3letter():
    """3-letter 序列."""
    seq, mass = tof.sequence_mass("AlaTrpLeu")
    assert seq == "AlaTrpLeu"
    assert mass > 300  # 三个残基


def test_compute_neutral_mass_positive_charge():
    """正电荷: M = m/z - m_proton."""
    m = tof.compute_neutral_mass(1000.5, 1)
    assert abs(m - 999.4927) < 0.01


def test_compute_neutral_mass_negative_charge():
    """负电荷: M = |z|*mz - z*proton = mz + proton (z=-1)."""
    m = tof.compute_neutral_mass(1000.5, -1)
    assert abs(m - 1001.5073) < 0.01


def test_parse_complex_sequence():
    """复杂序列: Ac-Gly-Aib-Lys(Boc)-NH2."""
    cs = tof.parse_complex_sequence("Ac-Gly-Aib-Lys(Boc)-NH2")
    assert cs.main_chain == ["Gly", "Aib", "Lys"]
    assert 2 in cs.side_protection
    assert ("Boc", 100.05246) in cs.side_protection[2]
    assert cs.n_term_correction == 42.01057
    assert abs(cs.c_term_correction - (-0.98401)) < 0.001
    expected = 57.0215 + 85.0527 + 128.0950 + 100.05246 + 18.0106 + 42.01057 - 0.98401
    assert abs(cs.total_mass - round(expected, 4)) < 0.01


def test_analyze_returns_result():
    """analyze 返回 AnalysisResult, 含 matched_count."""
    seq, mass = tof.sequence_mass("GAG")
    result = tof.analyze(theoretical_mass=mass, observed_mz=187.1, charge=1, tolerance_da=0.05)
    assert isinstance(result, tof.AnalysisResult)
    assert result.matched_count >= 0
    assert len(result.candidates) > 0


def test_predict_mz():
    """predict_mz 返回 [(z, m/z), ...]. neutral=500, H adduct.
    z=1: (500 + 1.0073) / 1 = 501.0073
    z=2: (500 + 2*1.0073) / 2 = 251.0073
    """
    out = tof.predict_mz(500.0, max_charge=2, adduct="H")
    assert out[0] == (1, 501.0073)
    assert out[1] == (2, 251.0073)


def test_aligned_table_runs():
    """aligned_table 返回字符串, 含标题 + 分隔线 + 行."""
    out = tof.aligned_table(
        headers=["状态", "名称", "质量"],
        rows=[["✓", "A", "1.0000"], ["", "B", "2.0000"]],
        aligns="<<><",
    )
    assert "状态" in out
    assert "A" in out
    assert "B" in out
    assert "-" in out  # 分隔线


def test_format_report_matches_print_report():
    """format_report + print 应与旧 print_report 输出一致 (字节级)."""
    saved = sys.stdout
    sys.stdout = io.StringIO()
    try:
        r = tof.analyze(200.0, 201.0073, 1, 0.5)
        tof.print_report(r)
        printed = sys.stdout.getvalue()
    finally:
        sys.stdout = saved
    formatted = tof.format_report(r)
    assert printed == formatted, \
        f"format_report 与 print_report 输出不一致:\n--- printed ---\n{printed}\n--- formatted ---\n{formatted}"


def test_result_to_rows_shape():
    """result_to_rows 返回 List[dict], 每行含 10 个键 (v8.3 + 可能性)."""
    r = tof.analyze(200.0, 201.0073, 1, 0.5)
    rows = tof.result_to_rows(r)
    assert isinstance(rows, list)
    if rows:
        row = rows[0]
        assert set(row.keys()) == {
            "idx", "name", "description", "m_offset", "delta_m",
            "deviation", "category", "matched",
            "plausibility", "plausibility_label",
        }
        assert isinstance(row["idx"], int)
        assert isinstance(row["matched"], bool)


if __name__ == "__main__":
    tests = [fn for fn in dir() if fn.startswith("test_") and callable(globals()[fn])]
    failed = 0
    for name in tests:
        try:
            globals()[name]()
            print(f"  [PASS] {name}")
        except Exception as e:
            print(f"  [FAIL] {name}: {type(e).__name__}: {e}")
            failed += 1
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)