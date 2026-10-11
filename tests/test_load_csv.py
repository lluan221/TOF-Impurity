"""CSV 数据层加载测试."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof import data, modifications, residues


def test_inline_fallback_when_forced():
    """TOF_DATA_FORCE_INLINE=1 时走 inline 路径."""
    os.environ["TOF_DATA_FORCE_INLINE"] = "1"
    try:
        data._init_data_layer()
        assert "inline" in data._DATA_LAYER_SOURCE
        assert len(residues.AMINO_ACID_RESIDUE) == 20
        # 9 原有 + 10 新增 (2026-09-16: Hyp/Cit/Hyl/Nle/Nva/Sar/βAla/Dab/Dap/Phg)
        assert len(residues.NONSTD_RESIDUE) == 19
    finally:
        del os.environ["TOF_DATA_FORCE_INLINE"]
        data._init_data_layer()  # 恢复 csv 模式


def test_csv_load_replaces_inline():
    """默认环境 (无 inline 强制) CSV 应覆盖 inline. dict 数量应与 CSV 一致."""
    os.environ.pop("TOF_DATA_FORCE_INLINE", None)
    data._init_data_layer()
    assert "csv" in data._DATA_LAYER_SOURCE
    assert len(residues.AMINO_ACID_RESIDUE) == 20
    assert len(residues.NONSTD_RESIDUE) == 19
    assert len(modifications.ALL_MODIFICATIONS) == 69  # v5.2: 63 → 69 (+二甲胺/Arg→Orn/Cys β-elim/Tyr(Me)/Bn/TFA 共价)


def test_nterm_cterm_side_chain_loaded():
    """N/C 端 + 侧链保护基 3 段都从 CSV 加载."""
    assert "Ac-" in modifications.N_TERM_PREFIXES
    assert "Boc-" in modifications.N_TERM_PREFIXES
    assert "-NH2" in modifications.C_TERM_SUFFIXES
    assert "-OH" in modifications.C_TERM_SUFFIXES
    assert "Boc" in modifications._SIDE_CHAIN_PROT_GROUPS
    assert len(modifications._SIDE_CHAIN_PROT_GROUPS) == 20


def test_composition_parsed_for_modifications():
    """所有带 composition 的修饰都能从 CSV 反查到非 None dict."""
    from tof.data import _load_composition_for_mod
    comp = _load_composition_for_mod("Oxidation (+O)")
    assert comp == {"O": 1.0}
    comp = _load_composition_for_mod("Sodium adduct (+Na-H)")
    assert comp == {"Na": 1.0, "H": -1.0}


def test_new_nonstd_residues_parse_and_compute_mass():
    """2026-09-16 新增的非标残基: 都能从 CSV 加载 + sequence_mass 可用."""
    from tof.sequence import sequence_mass
    # 验证每个新 AA 都能算质量
    for code in ("Hyp", "Cit", "Hyl", "Nle", "Nva", "Sar", "Bla", "Dab", "Dap", "Phg"):
        assert code in residues.NONSTD_RESIDUE, f"{code} 缺失"
        _, m = sequence_mass(code)  # 单个 3-letter token
        assert m > 50, f"{code} mass 异常: {m}"
    # 同位素自检: 已隐含在 _init_data_layer 末尾 (改 csv load 时跑)
    # 跑一遍 confirm 0 警告
    from tof.data import _isotope_self_check
    import io
    saved = sys.stderr
    sys.stderr = io.StringIO()
    try:
        n = _isotope_self_check()
        captured = sys.stderr.getvalue()
    finally:
        sys.stderr = saved
    assert n == 0, f"isotope 自检警告 {n} 条: {captured}"


if __name__ == "__main__":
    tests = [test_inline_fallback_when_forced, test_csv_load_replaces_inline,
             test_nterm_cterm_side_chain_loaded, test_composition_parsed_for_modifications,
             test_new_nonstd_residues_parse_and_compute_mass]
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