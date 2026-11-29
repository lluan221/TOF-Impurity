"""CSV 数据层加载测试."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof import data, modifications, residues


def test_csv_load():
    """CSV 加载后 dict 数量应与 CSV 一致."""
    data._init_data_layer()
    assert "csv" in data._DATA_LAYER_SOURCE
    assert len(residues.AMINO_ACID_RESIDUE) == 20
    assert len(residues.NONSTD_RESIDUE) == 19
    # v5.2: 63 → 69 (+二甲胺/Arg→Orn/Cys β-elim/Tyr(Me)/Bn/TFA 共价)
    # v6.2: 89 → 123 (+17 个保护基残留 + 17 个派生的「保护基丢失」)
    # v6.3: 123 → 129 (+伪脯未脱除 + 5 条 EDT 清除剂加合物)
    # v7.0: 129 → 133 (自动补齐 OMe/OEt/OBzl/OtBu 的正向 residue 条目; Z 用历史别名)
    assert len(modifications.ALL_MODIFICATIONS) == 133


def test_nterm_cterm_side_chain_loaded():
    """N/C 端 + 侧链保护基 3 段都从 CSV 加载."""
    assert "Ac-" in modifications.N_TERM_PREFIXES
    assert "Boc-" in modifications.N_TERM_PREFIXES
    assert "-NH2" in modifications.C_TERM_SUFFIXES
    assert "-OH" in modifications.C_TERM_SUFFIXES
    assert "Boc" in modifications._SIDE_CHAIN_PROT_GROUPS
    assert len(modifications._SIDE_CHAIN_PROT_GROUPS) == 37


def test_composition_parsed_for_modifications():
    """所有带 composition 的修饰都能从 CSV 反查到非 None dict."""
    from tof.data import _load_composition_for_mod
    comp = _load_composition_for_mod("Oxidation (+O)")
    assert comp == {"O": 1.0}
    comp = _load_composition_for_mod("Sodium adduct (+Na-H)")
    assert comp == {"Na": 1.0, "H": -1.0}


def test_pseudoproline_and_edt_entries():
    """v6.3: 伪脯未脱除 + EDT 清除剂加合物 — 质量/适用残基钉死."""
    data._init_data_layer()
    assert "isotope_warns=0" in data._DATA_LAYER_SOURCE, data._DATA_LAYER_SOURCE

    expected = {
        "Pseudoproline (Me,MePro) residue":      (40.03132, {"Ser", "Thr"}),
        "EDT adduct on Ser/Thr (+EDT-H2O)":      (75.98055, {"Ser", "Thr"}),
        "Cys-EDT mixed disulfide (+EDT-2H)":     (91.97546, {"Cys", "Pen"}),
        "Trp-EDT adduct (+EDT-2H)":              (91.97546, {"Trp"}),
        "Cys-EDT-tBu adduct":                    (148.03810, {"Cys", "Pen"}),
        "Trp-EDT-TFA cyclic adduct":             (171.96283, {"Trp"}),
    }
    for name, (mass, applies) in expected.items():
        assert name in modifications.ALL_MODIFICATIONS, f"{name} 未加载"
        got = modifications.ALL_MODIFICATIONS[name][0]
        assert abs(got - mass) < 1e-5, f"{name}: {got} != {mass}"
        assert set(modifications.MODIFICATION_APPLIES_TO[name]) == applies, \
            f"{name}: {modifications.MODIFICATION_APPLIES_TO[name]} != {applies}"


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


def test_boc_carbamate_adduct_uses_monoisotopic_mass():
    """+44 杂质: Boc 脱保护不完全 (氨基甲酸酯) 必须用 CO2 单同位素质量 43.98983,
    而不是平均分子量 44.0095; 且不限定残基 (所有游离胺都能成氨基甲酸酯)."""
    from tof.modifications import (ALL_MODIFICATIONS, MODIFICATION_APPLIES_TO,
                                   MODIFICATION_PRIORITY)
    name = "Boc deprotection incomplete (+CO2 carbamate)"
    assert name in ALL_MODIFICATIONS, f"缺少 {name}"
    assert abs(ALL_MODIFICATIONS[name][0] - 43.98983) < 1e-5, \
        ALL_MODIFICATIONS[name][0]
    assert ALL_MODIFICATIONS[name][1] == "保护基残留"
    assert MODIFICATION_APPLIES_TO[name] == []   # 空 = 所有游离胺
    assert MODIFICATION_PRIORITY[name] >= 70     # 高


if __name__ == "__main__":
    tests = [test_csv_load,
             test_nterm_cterm_side_chain_loaded, test_composition_parsed_for_modifications,
             test_pseudoproline_and_edt_entries,
             test_new_nonstd_residues_parse_and_compute_mass,
             test_boc_carbamate_adduct_uses_monoisotopic_mass]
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