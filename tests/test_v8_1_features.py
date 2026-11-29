"""v8.1: 候选分组 / 置信层 / 显示上限."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof.analyze import AnalysisResult, MatchCandidate  # noqa: E402
from tof.report import confidence_label, result_to_grouped_rows  # noqa: E402


def _result(cands, tol=0.05) -> AnalysisResult:
    return AnalysisResult(
        theoretical_mass=1000.0, observed_mz=1001.0, charge=1,
        observed_neutral=1000.0, delta_m=0.0,
        tolerance_da=tol, tolerance_ppm=None,
        candidates=cands, matched_count=sum(c.matched for c in cands),
        summary="", sequence="",
    )


def test_confidence_label():
    assert confidence_label(0.0, 0.05) == "精确"
    assert confidence_label(0.004, 0.05) == "精确"
    assert confidence_label(0.02, 0.05) == "近似"
    # 容差小于 0.005 时, 精确阈值跟容差走
    assert confidence_label(0.002, 0.001) == "近似"


def test_group_same_mass_keeps_best_and_count():
    c1 = MatchCandidate(name="B", description="B", mass_delta=100.0,
                        deviation=0.0, category="组合修饰", matched=True)
    c2 = MatchCandidate(name="A", description="A", mass_delta=100.0,
                        deviation=0.0, category="组合修饰-多缺失", matched=True)
    c3 = MatchCandidate(name="C", description="C", mass_delta=100.1,
                        deviation=0.04, category="修饰-其他", matched=True)
    rows = result_to_grouped_rows(_result([c1, c2, c3]))
    assert len(rows) == 2
    assert rows[0]["alternative_count"] == 1
    assert rows[0]["confidence"] == "精确"
    assert "另 1 种" in rows[0]["description"]
    assert rows[1]["confidence"] == "近似"


def test_import_row_ppm_default_and_override():
    """批量导入: 缺 tolerance_ppm 列时用对话框默认值; 有列时行内优先."""
    from tof.importers import ImportRow
    base = {"sequence": "GAG", "mz": "204.09", "charge": "1"}
    ir = ImportRow.from_dict(dict(base), {"tolerance_ppm": 20.0})
    assert ir.tolerance_ppm == 20.0
    ir2 = ImportRow.from_dict({**base, "tolerance_ppm": "5"}, {"tolerance_ppm": 20.0})
    assert ir2.tolerance_ppm == 5.0


def test_group_max_rows_and_unmatched():
    cands = [
        MatchCandidate(name=f"M{i}", description=f"M{i}",
                       mass_delta=100.0 + i * 0.01, deviation=0.0,
                       category="组合修饰", matched=True)
        for i in range(5)
    ]
    cands.append(MatchCandidate(name="U", description="U", mass_delta=200.0,
                                deviation=1.0, category="修饰-其他",
                                matched=False))
    rows = result_to_grouped_rows(_result(cands), max_rows=3, max_unmatched=5)
    assert len(rows) == 4
    assert sum(r["matched"] for r in rows) == 3
    assert rows[-1]["matched"] is False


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
