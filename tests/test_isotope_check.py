"""同位素自检测试."""
import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof.constants import ATOMIC
from tof.data import _mass_from_composition


def test_mass_from_composition_alanine():
    """Ala: C3H5NO1 → 71.0371 (表内值)."""
    mass = _mass_from_composition({"C": 3, "H": 5, "N": 1, "O": 1})
    assert abs(mass - 71.0371) < 0.001


def test_mass_from_composition_selenocysteine():
    """Sec 含 Se: 计算 = C3H5NO1Se1 ≈ 180.964 (与表内残基质量 150.9536 不一致, 因源数据有 typo)."""
    mass = _mass_from_composition({"C": 3, "H": 5, "N": 1, "O": 1, "Se": 1})
    assert "Se" in ATOMIC
    # Se vs 无 Se 差 ~80 Da (≈ Se 质量)
    mass_no_se = _mass_from_composition({"C": 3, "H": 5, "N": 1, "O": 1})
    assert abs(mass - mass_no_se - 79.9165) < 0.001


def test_mass_from_composition_dehydration():
    """脱水: -H2O 净效果 (H:-2, O:-1) ≈ -18.0106."""
    mass = _mass_from_composition({"H": -2, "O": -1})
    assert abs(mass - (-18.0106)) < 0.001


def test_mass_from_composition_h_removed_alias():
    """H_removed 是 H 的别名键, 按 H 原子量计入."""
    mass_normal = _mass_from_composition({"H": 4})
    mass_alias = _mass_from_composition({"H": 3, "H_removed": 1})
    assert abs(mass_normal - mass_alias) < 1e-6


def test_isotope_self_check_runs():
    """_isotope_self_check 返回警告数. 修正 AEEA / C20 composition 后
    预期 0 警告 (全部 mass 与 composition 自洽)."""
    from tof.data import _isotope_self_check

    # 捕获 stderr
    saved_stderr = sys.stderr
    sys.stderr = io.StringIO()
    try:
        n_warn = _isotope_self_check()
        captured_err = sys.stderr.getvalue()
    finally:
        sys.stderr = saved_stderr

    assert n_warn == 0, f"expected 0 warnings after data fix, got {n_warn}"
    # 0 警告时 stderr 可能为空白 (视实现而定), 不强求 "isotope" 关键字
    assert captured_err == "" or "isotope" in captured_err.lower()


if __name__ == "__main__":
    tests = [
        test_mass_from_composition_alanine,
        test_mass_from_composition_selenocysteine,
        test_mass_from_composition_dehydration,
        test_mass_from_composition_h_removed_alias,
        test_isotope_self_check_runs,
    ]
    failed = 0
    for fn in tests:
        try:
            fn()
            print(f"  [PASS] {fn.__name__}")
        except Exception as e:
            print(f"  [FAIL] {fn.__name__}: {type(e).__name__}: {e}")
            failed += 1
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)