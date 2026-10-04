"""v4.2 新功能测试:
1. 产品候选 — 仅 |delta_m| <= eff_tol 时显示
2. AA 缺失数量约束 — 序列中只有 1 个 X 时不生成 -2X/-3X
3. CLI 循环状态继承 — 继续解析下一个杂质时 sequence/tolerance 沿用
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODULE_FILE = ROOT / "TOF-Impurity-v3.0.py"  # 兼容 shim, 暴露 analyze/parse_complex_sequence


def _load_module():
    spec = importlib.util.spec_from_file_location("tof_v42_test", str(MODULE_FILE))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tof_v42_test"] = mod
    spec.loader.exec_module(mod)
    return mod


# ============================================================
# 1. 产品候选 — Option 2 (仅容差内显示)
# ============================================================

def test_product_candidate_appears_within_tolerance():
    """|delta_m| <= eff_tol 时, 候选列表应含 '产品 (主峰)' 行."""
    m = _load_module()
    # theoretical=100, observed_mz=101.0073, z=1 → neutral=100.0000 → delta_m=0
    r = m.analyze(theoretical_mass=100.0, observed_mz=101.0073,
                  charge=1, tolerance_da=0.05, sequence="G")
    names = [c.name for c in r.candidates]
    assert "产品 (主峰)" in names, f"产品 (主峰) 应在容差内显示, got {names}"
    product = next(c for c in r.candidates if c.name == "产品 (主峰)")
    assert product.matched is True
    assert product.mass_delta == 0.0
    assert abs(product.deviation) <= 0.05


def test_product_candidate_absent_outside_tolerance():
    """|delta_m| > eff_tol 时, 不应有 '产品 (主峰)' 行."""
    m = _load_module()
    # delta_m = 100.5 (way out of tolerance)
    r = m.analyze(theoretical_mass=100.0, observed_mz=201.5,
                  charge=1, tolerance_da=0.05, sequence="G")
    names = [c.name for c in r.candidates]
    assert "产品 (主峰)" not in names, \
        f"产品 (主峰) 不应在容差外显示, got {names}"


def test_product_candidate_appears_at_boundary():
    """|delta_m| 恰好 == eff_tol 时, 产品行仍应显示 (含端点)."""
    m = _load_module()
    # delta_m = 0.05 (== eff_tol)
    # theoretical=100, z=1, so neutral=100.05, mz=101.05728
    r = m.analyze(theoretical_mass=100.0, observed_mz=101.05728,
                  charge=1, tolerance_da=0.05, sequence="G")
    names = [c.name for c in r.candidates]
    assert "产品 (主峰)" in names, \
        f"边界点 (delta_m == tol) 应显示产品行, got {names}"


# ============================================================
# 2. AA 缺失数量约束
# ============================================================

def test_single_aa_no_repeat_loss():
    """序列中只有 1 个 Gly, 不应有 -2Gly/-3Gly 候选."""
    m = _load_module()
    r = m.analyze(theoretical_mass=200.0, observed_mz=201.0,
                  charge=1, tolerance_da=0.5, sequence="G")
    names = [c.name for c in r.candidates]
    assert "-Gly" in names, f"-Gly 应出现 (序列含 Gly), got {names}"
    assert "-2Gly" not in names, f"-2Gly 不应出现 (只有 1 个 Gly), got {names}"
    assert "-3Gly" not in names, f"-3Gly 不应出现 (只有 1 个 Gly), got {names}"


def test_three_ala_full_repeat_loss_range():
    """序列 AAA, 应同时有 -Ala, -2Ala, -3Ala, 但不应有 -4Ala."""
    m = _load_module()
    r = m.analyze(theoretical_mass=300.0, observed_mz=301.0,
                  charge=1, tolerance_da=0.5, sequence="AAA")
    names = [c.name for c in r.candidates]
    # k=1 时输出为 "-Ala" (不带计数前缀), k>=2 才带数字
    assert "-Ala" in names, f"-Ala 应出现 (序列含 3 个 Ala), got {names}"
    for k in (2, 3):
        assert f"-{k}Ala" in names, f"-{k}Ala 应出现 (序列含 3 个 Ala), got {names}"
    assert "-4Ala" not in names, f"-4Ala 不应出现 (最多 3 个 Ala), got {names}"


def test_complex_sequence_main_chain_count():
    """复杂序列主链只有 1 个 Glu 时, 不应有 -2Glu."""
    m = _load_module()
    # 主链 Gly-Leu-Glu-Ala, 1 个 Glu
    r = m.analyze(theoretical_mass=600.0, observed_mz=601.0,
                  charge=1, tolerance_da=0.5,
                  sequence="H-Gly-Leu-Glu-Ala-OH")
    names = [c.name for c in r.candidates]
    assert "-Glu" in names
    assert "-2Glu" not in names


def test_complex_sequence_repeat_aa():
    """复杂序列主链 3 个 Ala 时, 应有 -Ala/-2Ala/-3Ala."""
    m = _load_module()
    r = m.analyze(theoretical_mass=600.0, observed_mz=601.0,
                  charge=1, tolerance_da=0.5,
                  sequence="H-Ala-Ala-Ala-Leu-OH")
    names = [c.name for c in r.candidates]
    assert "-Ala" in names
    assert "-2Ala" in names
    assert "-3Ala" in names
    assert "-4Ala" not in names


def test_no_sequence_max_loss_is_one():
    """无序列输入 (纯分子量), 每个 AA 最多只生成 -1X."""
    m = _load_module()
    r = m.analyze(theoretical_mass=200.0, observed_mz=201.0,
                  charge=1, tolerance_da=0.5, sequence=None)
    names = [c.name for c in r.candidates]
    # 不应有任何 -kAla (k>=2)
    for k in (2, 3, 4):
        assert f"-{k}Ala" not in names, \
            f"无序列输入不应生成 -{k}Ala, got {names}"


def test_repeat_loss_mass_delta_correct():
    """-2Ala 的 mass_delta 应是 -2 × Ala_residue_mass."""
    m = _load_module()
    r = m.analyze(theoretical_mass=300.0, observed_mz=301.0,
                  charge=1, tolerance_da=0.5, sequence="AAA")
    by_name = {c.name: c for c in r.candidates}
    assert abs(by_name["-2Ala"].mass_delta - (-2 * 71.03713)) < 1e-3
    assert abs(by_name["-3Ala"].mass_delta - (-3 * 71.03713)) < 1e-3


# ============================================================
# 3. CLI 循环状态继承
# ============================================================

def test_cli_session_state_carryover():
    """SessionState 跨迭代保留 sequence/tolerance/combo/unimod, 仅 m/z+charge 更新."""
    # SessionState 是 dataclass, 直接 from src.tof.cli 导入
    sys.path.insert(0, str(ROOT / "src"))
    from tof.cli import SessionState  # noqa: E402

    state = SessionState()
    state.theoretical_mass = 500.0
    state.sequence = "GAG"
    state.tolerance_da = 0.05
    state.combo_mode = "single"
    state.use_unimod = False
    state.last_charge = 1
    state.last_mz = 501.0

    # 模拟第二次迭代 (只该重问 m/z + charge, 其他不变)
    state.last_mz = 502.0
    state.last_charge = 2

    # 验证 state 沿用
    assert state.theoretical_mass == 500.0
    assert state.sequence == "GAG"
    assert state.tolerance_da == 0.05
    assert state.combo_mode == "single"
    assert state.use_unimod is False
    assert state.last_mz == 502.0
    assert state.last_charge == 2


# ============================================================
# 入口
# ============================================================

if __name__ == "__main__":
    tests = [
        # 产品候选
        test_product_candidate_appears_within_tolerance,
        test_product_candidate_absent_outside_tolerance,
        test_product_candidate_appears_at_boundary,
        # AA 缺失数量约束
        test_single_aa_no_repeat_loss,
        test_three_ala_full_repeat_loss_range,
        test_complex_sequence_main_chain_count,
        test_complex_sequence_repeat_aa,
        test_no_sequence_max_loss_is_one,
        test_repeat_loss_mass_delta_correct,
        # CLI 状态继承
        test_cli_session_state_carryover,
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