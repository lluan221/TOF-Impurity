"""Combo 模式四级测试."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import tof


def _build_result(combo_mode="single", delta_target=17.0265,
                  search_combinations=None, sequence=None):
    """构造一个 analyze 结果."""
    seq, mass = tof.sequence_mass("M")
    theoretical = mass - 16.0
    observed_mz = theoretical + delta_target + tof.PROTON_MASS
    kwargs = dict(theoretical_mass=theoretical, observed_mz=observed_mz,
                  charge=1, tolerance_da=0.05)
    if search_combinations is not None:
        kwargs["search_combinations"] = search_combinations
    else:
        kwargs["combo_mode"] = combo_mode
    if sequence is not None:
        kwargs["sequence"] = sequence
    return tof.analyze(**kwargs)


def test_off_returns_no_combo():
    r = _build_result("off")
    cats = {c.category for c in r.candidates}
    assert not any(c.startswith("组合") for c in cats)


def test_single_returns_combo_candidates():
    r = _build_result("single")
    combos = [c for c in r.candidates if c.category.startswith("组合")]
    assert len(combos) >= 1


def test_mixed_has_more_candidates_than_single():
    r_single = _build_result("single")
    r_mixed = _build_result("mixed")
    assert len(r_mixed.candidates) >= len(r_single.candidates)


def test_aggressive_has_more_than_mixed():
    r_mixed = _build_result("mixed")
    r_aggr = _build_result("aggressive")
    assert len(r_aggr.candidates) >= len(r_mixed.candidates)


def test_search_combinations_legacy_bool():
    """search_combinations=True 等价 single, False 等价 off."""
    r_true = _build_result(search_combinations=True)
    r_single = _build_result("single")
    r_false = _build_result(search_combinations=False)
    r_off = _build_result("off")
    # True 应与 single 候选数一致
    assert len(r_true.candidates) == len(r_single.candidates)
    # False 应与 off 一致
    assert len(r_false.candidates) == len(r_off.candidates)


def test_invalid_combo_mode_raises():
    try:
        tof.analyze(theoretical_mass=1000, observed_mz=1000, combo_mode="bogus")
    except ValueError as e:
        assert "combo_mode" in str(e)
    else:
        raise AssertionError("应抛 ValueError")


def test_sequence_filtering_keeps_gag_aas():
    """序列 GAG: 仅 Gly/Ala 的单 AA 候选."""
    r = _build_result("off", sequence="GAG", delta_target=0.0)
    for c in r.candidates:
        if c.category == "单氨基酸-添加":
            # 名称形如 '+Gly' '+Ala' — 不含 'Met' 'Trp' 等
            assert any(aa in c.name for aa in ("+Gly", "+Ala")), \
                f"非序列 AA 漏出: {c.name}"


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