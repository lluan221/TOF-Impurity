"""v7.0 回归测试: 降噪重构.

覆盖:
1. 删除 2/3/4 肽字典 — legacy 模式不再产生 24 万候选.
2. 保护基 ↔ 残基单一真源 (side_chain_prot).
3. 保护基候选按序列实际保护态过滤 (无保护基不出「丢失」).
4. 候选去重 (同一 name+mass 只留一条).
5. subset 缺失按位置枚举, 尊重重复个数.
6. 批量导入参数真正传给 analyze, 并保留完整序列文本.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import tof  # noqa: E402
from tof import modifications as M  # noqa: E402
from tof.analyze import (  # noqa: E402
    _enum_positional_subset_losses,
    analyze,
)
from tof.importers import batch_analyze  # noqa: E402
from tof.parse import parse_complex_sequence  # noqa: E402


def _at(seq: str, delta: float, **kwargs):
    theo = parse_complex_sequence(seq).total_mass
    return analyze(theo, theo + delta + 1.007276, 1,
                   sequence=seq, tolerance_da=0.05, **kwargs)


def test_peptide_dict_removed():
    """2/3/4 肽字典已删除, legacy 模式不再产生肽段候选."""
    assert not hasattr(tof, "PEPTIDE_DBS")
    r = tof.analyze(445.0, 503.0, 1, 0.05, combo_mode="off")
    assert len(r.candidates) < 1000, f"off 模式候选仍过多: {len(r.candidates)}"
    assert not [c for c in r.candidates if "肽-" in c.category]


def test_protection_applies_to_single_source():
    """每个保护基的 residue / 丢失条目都应与 side_chain_prot 的 applies_to 一致."""
    for token, applies in M._SIDE_CHAIN_PROT_APPLIES_TO.items():
        expected = list(applies)
        name = M.protection_residue_name(token)
        assert name in M.ALL_MODIFICATIONS, f"{name} 未派生"
        assert list(M.MODIFICATION_APPLIES_TO[name]) == expected, \
            f"{name}: {M.MODIFICATION_APPLIES_TO[name]} != {expected}"
        loss = M.protection_loss_name(token)
        assert list(M.MODIFICATION_APPLIES_TO[loss]) == expected, \
            f"{loss}: {M.MODIFICATION_APPLIES_TO[loss]} != {expected}"


def test_no_protection_loss_without_sequence_context():
    """无保护基序列: 不应出现 ivDde / Acm 丢失."""
    r = _at("H-Ala-Lys-Cys-OH", -206.13076,
            search_aa_loss=True, search_byproduct=True)
    assert r.matched_count == 0, \
        f"无保护基序列不应命中 ivDde 丢失: {[c.name for c in r.matched()]}"
    r2 = _at("H-Ala-Lys-Cys-OH", -71.03713,
             search_aa_loss=True, search_byproduct=True)
    assert not [c for c in r2.matched()
                if c.category == M.PROTECTION_LOSS_CATEGORY]


def test_explicit_protection_loss_only():
    """序列写了 Lys(ivDde) / Cys(Trt) 时, 只允许对应保护基丢失."""
    seq = "Fmoc-Ala-Lys(ivDde)-Cys(Trt)-OH"
    r = _at(seq, -206.13076, search_aa_loss=True, search_byproduct=True)
    names = [c.name for c in r.matched()]
    assert "ivDde 丢失" in names, names
    assert not [n for n in names if "Acm" in n or "StBu" in n or "Alloc" in n], names

    r2 = _at(seq, -242.10962, search_aa_loss=True, search_byproduct=True)
    assert "Trt 丢失" in [c.name for c in r2.matched()]


def test_fmoc_residue_requires_free_nterm():
    """Fmoc 是 N 端保护基: 自由 N 端可出现, Ac- 封端时排除."""
    free = _at("H-Ala-Lys-OH", 222.06812, search_byproduct=True)
    assert any("Fmoc residue" in c.name for c in free.candidates)
    blocked = _at("Ac-Ala-Lys-OH", 222.06812, search_byproduct=True)
    assert not any("Fmoc residue" in c.name for c in blocked.candidates)


def test_protection_candidate_shows_anchor_residue():
    """保护基候选的描述必须标出对应残基位置, 防止错误对应."""
    # H-Ala-Lys-Cys-OH → Boc 只能挂在 Lys2 或自由 N 端
    r = _at("H-Ala-Lys-Cys-OH", 100.05246, search_byproduct=True)
    boc = [c for c in r.matched() if c.name == "Boc residue"]
    assert boc, [c.name for c in r.matched()]
    assert "Lys2" in boc[0].description, boc[0].description

    # Ac- 封端后 N 端不可用 → 只应标 Lys2
    r2 = _at("Ac-Ala-Lys-Cys-OH", 100.05246, search_byproduct=True)
    boc2 = [c for c in r2.matched() if c.name == "Boc residue"]
    assert boc2 and "Lys2" in boc2[0].description, \
        [c.description for c in boc2]
    assert "N 端" not in boc2[0].description, boc2[0].description

    # 丢失候选标出实际挂保护基的残基
    r3 = _at("Fmoc-Ala-Lys(ivDde)-OH", -206.13076,
             search_aa_loss=True, search_byproduct=True)
    loss = [c for c in r3.matched() if c.name == "ivDde 丢失"]
    assert loss and "Lys2" in loss[0].description, \
        [c.description for c in loss]


def test_multi_protection_requires_distinct_sites():
    """两个保护基必须能分到不同残基位点, 不能同时挤在一个 N 端."""
    boc = M.ALL_MODIFICATIONS["Boc residue"][0]
    fmoc = M.ALL_MODIFICATIONS["Fmoc residue"][0]
    delta = boc + fmoc

    # GAG: 只有自由 N 端 → Boc/Fmoc 竞争同一个位点 → 组合应被抑制
    gly, ala = 57.02146, 71.03711
    theo = gly + ala + gly + 18.01056
    r = analyze(theo, theo + delta + 1.007276, 1, tolerance_da=0.01,
                sequence="GAG", search_aa_loss=False, search_aa_insertion=False,
                search_byproduct=True, byproduct_max_count=2)
    assert not any("Boc residue" in c.name and "Fmoc residue" in c.name
                   for c in r.candidates), \
        [c.name for c in r.candidates if "Boc residue" in c.name]

    # GAGK: N 端 + Lys4 两个位点 → 可分到不同位点, 允许
    theo2 = theo + 128.09501
    r2 = analyze(theo2, theo2 + delta + 1.007276, 1, tolerance_da=0.01,
                 sequence="GAGK", search_aa_loss=False, search_aa_insertion=False,
                 search_byproduct=True, byproduct_max_count=2)
    assert any("Boc residue" in c.name and "Fmoc residue" in c.name
               for c in r2.candidates), \
        [c.name for c in r2.candidates if "Boc residue" in c.name]


def test_candidates_deduplicated():
    """同一 (name, mass_delta) 不应重复出现."""
    seq = "Fmoc-Ala-Lys(ivDde)-Cys(Trt)-OH"
    theo = parse_complex_sequence(seq).total_mass
    r = analyze(theo, theo + 1.007276, 1, sequence=seq,
                search_aa_loss=True, search_byproduct=True)
    keys = [(c.name, round(c.mass_delta, 4)) for c in r.candidates]
    assert len(keys) == len(set(keys)), "存在重复候选"


def test_component_count_handles_loss_separators():
    """排序用的组分数: '-Lys -Fmoc -ivDde' 必须算 3 个组分."""
    from tof.analyze import MatchCandidate, _candidate_component_count
    def cc(name, cat="组合修饰-多缺失+多修饰"):
        return _candidate_component_count(MatchCandidate(
            name=name, description=name, mass_delta=0.0, deviation=0.0,
            category=cat, matched=True))
    assert cc("-Lys -Fmoc -ivDde") == 3
    assert cc("-Ala, Lys") == 2
    assert cc("-Ala, Lys + Acetate adduct") == 3
    assert cc("-Ala + Acm residue") == 2
    assert cc("Oxidation (+O)", "修饰-氧化") == 1


def test_subset_respects_residue_counts():
    """subset 按位置枚举: 序列只有 1 个 Gly 时不会丢 2 个 Gly."""
    from tof.residues import AMINO_ACID_RESIDUE
    one = [n for n, _ in _enum_positional_subset_losses(
        2, ("Gly", "Ala"), AMINO_ACID_RESIDUE)]
    assert "Gly, Gly" not in one, one
    two = [n for n, _ in _enum_positional_subset_losses(
        2, ("Gly", "Gly", "Ala"), AMINO_ACID_RESIDUE)]
    assert "Gly, Gly" in two, two


def test_batch_analyze_uses_v49_params_and_full_sequence():
    """批量导入: v4.9 参数生效, 复杂序列保留保护基文本."""
    theo = parse_complex_sequence("Fmoc-Ala-Lys(ivDde)-OH").total_mass
    mz = (theo - 206.13076) + 1.007276
    rows = [{"sequence": "Fmoc-Ala-Lys(ivDde)-OH",
             "mz": f"{mz:.4f}", "charge": "1"}]
    defaults = {
        "tolerance_da": 0.05,
        "search_aa_loss": True,
        "aa_loss_count": 1,
        "aa_loss_mode": "subset",
        "search_aa_insertion": False,
        "search_byproduct": True,
        "byproduct_max_count": 1,
    }
    results, failures = batch_analyze(rows, defaults=defaults)
    assert not failures, failures
    r = results[0]
    assert r.sequence == "Fmoc-Ala-Lys(ivDde)-OH", r.sequence
    assert "ivDde 丢失" in [c.name for c in r.matched()]
    assert not [c for c in r.candidates if "肽-" in c.category]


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
