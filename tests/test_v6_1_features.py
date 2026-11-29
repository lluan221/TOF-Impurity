"""v6.1 回归测试: 端基笔误 / Dde·ivDde 质量 / 保护基丢失 / 4肽误报.

覆盖问题:
1. '-HN2' 只提示不解析; N 端 NH2- / H2N- 是自由氨基等价写法.
2. Dde = 164.08378, ivDde = 206.13076.
3. Fmoc-Lys(ivDde)- 整段丢失 → "-Lys + Fmoc 丢失 + ivDde 丢失".
4. v4.9 只勾缺失 1 个 AA 时不再冒出 2/3/4 肽候选.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof import modifications as M
from tof.analyze import analyze
from tof.parse import parse_complex_sequence
from tof.spps import parse_spps

FULL = ("Fmoc-Lys(ivDde)-Gly-Gly-Gly-Ser-Ser-Ser-Ala-Leu-Leu-Arg-Arg-Arg-"
        "His-Tyr-Tyr-Tyr-Asn-Trp-Thr-Gln-Pro-NH2")
TRUNC = ("NH2-Gly-Gly-Gly-Ser-Ser-Ser-Ala-Leu-Leu-Arg-Arg-Arg-His-Tyr-Tyr-Tyr-"
         "Asn-Trp-Thr-Gln-Pro-NH2")


def test_hn2_typo_hint_only():
    """'-HN2' 抛 ValueError 提示 '-NH2', 不按酰胺解析."""
    for fn in (parse_complex_sequence, parse_spps):
        try:
            fn("H-Gly-Phe-Leu-Lys-HN2")
        except ValueError as e:
            assert "-NH2" in str(e), f"提示应含 -NH2: {e}"
        else:
            raise AssertionError(f"{fn.__name__} 不应接受 '-HN2'")


def test_free_amine_prefixes_equivalent():
    """NH2- / H2N- / H- 三种自由氨基写法质量一致."""
    base = parse_complex_sequence("H-Gly-Phe-OH").total_mass
    for seq in ("NH2-Gly-Phe-OH", "H2N-Gly-Phe-OH"):
        got = parse_complex_sequence(seq).total_mass
        assert abs(got - base) < 1e-4, f"{seq}: {got} != {base}"
    # C 端 -NH2 仍然有效 (-0.9841)
    amide = parse_complex_sequence("H-Gly-Phe-NH2").total_mass
    assert abs((amide - base) - (-0.98401)) < 1e-4, f"amide delta {amide - base}"


def test_dde_ivdde_masses():
    """Dde / ivDde 取代基质量 + 自动派生的「丢失」条目."""
    assert M._SIDE_CHAIN_PROT_GROUPS["Dde"] == 164.08378
    assert M._SIDE_CHAIN_PROT_GROUPS["ivDde"] == 206.13076
    for token, mass in (("Dde", 164.08378), ("ivDde", 206.13076)):
        name = M.protection_loss_name(token)
        got, cat = M.ALL_MODIFICATIONS[name]
        assert got == -mass, f"{name}: {got}"
        assert cat == M.PROTECTION_LOSS_CATEGORY, f"{name} category: {cat}"


def test_full_and_truncated_masses():
    """完整肽 3023.5202 / 截短肽 2467.2263."""
    assert abs(parse_complex_sequence(FULL).total_mass - 3023.5202) < 0.001
    assert abs(parse_complex_sequence(TRUNC).total_mass - 2467.2263) < 0.001


def test_fmoc_lys_ivdde_loss_candidate():
    """复现 #3: 实测 2468.226 / z=1 → 命中 Fmoc-Lys(ivDde) 整段丢失."""
    theo = parse_complex_sequence(FULL).total_mass
    r = analyze(theoretical_mass=theo, observed_mz=2468.226, charge=1,
                  tolerance_da=0.05, sequence=FULL,
                  search_aa_loss=True, aa_loss_count=1,
                  aa_loss_mode="subset", search_aa_insertion=False,
                  search_byproduct=True, byproduct_max_count=1)
    hits = [c for c in r.matched()
            if "-Fmoc" in c.name and "-ivDde" in c.name]
    assert hits, f"未命中整段丢失: {[c.name for c in r.matched()]}"
    best = hits[0]
    assert abs(best.mass_delta - (-556.29384)) < 1e-3, best.mass_delta
    assert "Fmoc-Lys(ivDde)" in best.description, best.description


def test_v4_9_no_peptide_candidates():
    """v4.9 模式 (K=1) 不应出现 2/3/4 肽候选."""
    r = analyze(theoretical_mass=1000.0, observed_mz=700.0, charge=1,
                  tolerance_da=0.05, sequence="GlyAlaGly",
                  search_aa_loss=True, aa_loss_count=1,
                  search_aa_insertion=False, search_byproduct=True,
                  byproduct_max_count=1)
    pep = [c for c in r.candidates if c.category.endswith(("肽-缺失", "肽-添加"))]
    assert pep == [], f"v4.9 不应有肽段候选: {[c.name for c in pep][:5]}"


def test_no_multi_prot_loss_without_protections():
    """无保护基序列: 不会有任何「保护基丢失」候选 (v7.0 起比 v6.1 更严格).

    v6.1 仍允许单个 -Fmoc 来自通用副产物盲搜; v7.0 改为按序列实际保护基过滤,
    所以 -Fmoc / -ivDde / 多保护基组合都不会出现.
    """
    from tof.residues import AMINO_ACID_RESIDUE
    base = 1000.0
    prot_sum = (M.ALL_MODIFICATIONS["Fmoc 丢失"][0]
                + M.ALL_MODIFICATIONS["ivDde 丢失"][0])
    target_neutral = base - AMINO_ACID_RESIDUE["Gly"] + prot_sum
    r = analyze(theoretical_mass=base, observed_mz=target_neutral + 1.00728,
                charge=1, tolerance_da=0.05, sequence="GlyAlaGly",
                search_aa_loss=True, aa_loss_count=1,
                search_aa_insertion=False, search_byproduct=True,
                byproduct_max_count=2)
    bad = [c for c in r.matched()
           if "-Fmoc" in c.name and "-ivDde" in c.name]
    assert bad == [], f"无保护基序列不应有多保护基丢失: {[c.name for c in bad]}"
    any_loss = [c for c in r.matched() if c.category == M.PROTECTION_LOSS_CATEGORY]
    assert any_loss == [], f"无保护基序列不应有任何保护基丢失: {[c.name for c in any_loss]}"


if __name__ == "__main__":
    failed = 0
    for fn_name in sorted(n for n in dir() if n.startswith("test_")):
        fn = globals()[fn_name]
        try:
            fn()
            print(f"[PASS] {fn_name}")
        except Exception as e:
            print(f"[FAIL] {fn_name}: {type(e).__name__}: {e}")
            failed += 1
    sys.exit(1 if failed else 0)
