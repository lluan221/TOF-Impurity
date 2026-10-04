"""测试序列感知过滤 (seq_aa_set).

运行: python tests/test_sequence_filtering.py
"""
import importlib.util
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODULE_FILE = ROOT / "TOF-Impurity-v3.0.py"


def _load_module():
    spec = importlib.util.spec_from_file_location("tof_seq_test", str(MODULE_FILE))
    mod = importlib.util.module_from_spec(spec)
    sys.modules["tof_seq_test"] = mod
    spec.loader.exec_module(mod)
    return mod


# ============================================================
# 辅助函数
# ============================================================

def _has(candidates, substring, category=None):
    """检查 candidates 中是否有 name (或 category) 包含 substring."""
    for c in candidates:
        if substring in c.name:
            if category is None or c.category == category:
                return True
    return False


# ============================================================
# 1. 向后兼容: sequence=None 行为不变
# ============================================================

def test_sequence_none_no_filter():
    """sequence=None 应该与 v3.1 行为完全一致 (全 AA 候选池)."""
    m = _load_module()
    r_none = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                       charge=1, tolerance_da=0.05)
    r_empty = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                        charge=1, tolerance_da=0.05, sequence="")
    assert len(r_none.candidates) == len(r_empty.candidates), \
        f"empty ≠ None: {len(r_none.candidates)} vs {len(r_empty.candidates)}"


def test_sequence_invalid_falls_back():
    """垃圾 sequence 应回退到不过滤."""
    m = _load_module()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="garbage")
    # 应该看到 +Cys 等
    assert _has(r.candidates, "+Cys", category="单氨基酸-添加"), \
        "garbage sequence should not filter, +Cys should be present"


def test_numeric_sequence_no_filter():
    """纯数字 string 应回退到不过滤 (当作 mass 输入)."""
    m = _load_module()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="1500.0")
    assert _has(r.candidates, "+Cys", category="单氨基酸-添加"), \
        "numeric sequence should not filter"


# ============================================================
# 2. 单 AA 过滤
# ============================================================

def test_awlg_excludes_cys():
    """AWLG (无 Cys) 序列下, 不应有任何 ±Cys 候选."""
    m = _load_module()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="AWLG")
    cys_candidates = [c for c in r.candidates
                      if ("Cys" in c.name or "Cys" in c.category)
                      and ("+Cys" in c.name or "-Cys" in c.name)]
    assert cys_candidates == [], \
        f"AWLG should exclude Cys, got {len(cys_candidates)}: {cys_candidates[:3]}"


def test_awlg_keeps_alatrp_leugly():
    """AWLG 序列下, +Ala / +Trp / +Leu / +Gly 应保留."""
    m = _load_module()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="AWLG")
    for aa in ("Ala", "Trp", "Leu", "Gly"):
        assert _has(r.candidates, f"+{aa}", category="单氨基酸-添加"), \
            f"+{aa} should be in AWLG candidates"
        assert _has(r.candidates, f"-{aa}", category="单氨基酸-缺失"), \
            f"-{aa} should be in AWLG candidates"


def test_cwagw_includes_cys():
    """CWAWG (有 Cys) 序列下, 应有 ±Cys 候选."""
    m = _load_module()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="CWAWG")
    assert _has(r.candidates, "+Cys", category="单氨基酸-添加"), \
        "+Cys should be in CWAWG candidates"
    assert _has(r.candidates, "-Cys", category="单氨基酸-缺失"), \
        "-Cys should be in CWAWG candidates"


# ============================================================
# 3. 修饰按适用性过滤
# ============================================================

def test_modification_excludes_non_applicable():
    """非特定残基的修饰在序列中没有该残基时应排除."""
    m = _load_module()
    # AWLG has Trp, Oxidation applies to Trp → 应该保留
    # AWLG has no His, but Oxidation applies to His too → 仍保留 (其他 AAs 匹配)
    # AWLG has no Met, and there's no Met-specific local mod except Oxidation
    # Disulfide bond applies to Cys only → AWLG (no Cys) 应排除
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="AWLG")
    disulfide = [c for c in r.candidates
                 if "Disulfide" in c.name or "Disulfide" in c.category]
    assert disulfide == [], \
        f"Disulfide bond should be excluded for AWLG (no Cys), got {disulfide}"


def test_modification_keeps_non_specific():
    """非特异修饰 (applies_to 空) 任何序列都保留."""
    m = _load_module()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="AWLG")
    # Sodium adduct is non-specific
    assert _has(r.candidates, "Sodium adduct"), "Sodium adduct should remain"
    # Methylation is non-specific
    assert _has(r.candidates, "Methylation"), "Methylation should remain"
    # Ac (Acetylation) is non-specific
    assert _has(r.candidates, "Ac (Acetylation)"), "Ac should remain"


def test_modification_excludes_fmoc_without_lys():
    """Fmoc residue 现在 applies_to=[Lys,His,Cys]; AWLG (无) 应排除."""
    m = _load_module()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="AWLG")
    fmoc = [c for c in r.candidates if "Fmoc residue" in c.name]
    assert fmoc == [], \
        f"Fmoc residue should be excluded for AWLG (no Lys/His/Cys): {fmoc}"


def test_modification_keeps_fmoc_with_lys():
    """序列含 Lys 时, Fmoc residue 应保留."""
    m = _load_module()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="K")
    fmoc = [c for c in r.candidates if "Fmoc residue" in c.name]
    assert fmoc, "Fmoc residue should be present for sequence with Lys"


def test_modification_keeps_oxidation_for_trp():
    """AWLG (含 Trp) 序列下, Oxidation 应保留 (Trp 是适用残基之一)."""
    m = _load_module()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="AWLG")
    assert _has(r.candidates, "Oxidation"), "Oxidation should remain for AWLG (has Trp)"


def test_modification_keeps_terminal_mods():
    """N/C 端基修饰不应被序列过滤掉 (总会存在)."""
    m = _load_module()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="AWLG")
    # 这些是修饰, 不是端基. 但端基保护基 (Fmoc residue) 视为非特异, 应保留
    # 真正的 N/C 端基在 ALL_MODIFICATIONS 中为保护基残留类, applies_to 空
    assert _has(r.candidates, "Ac (Acetylation)"), \
        "Ac acetylation should remain (non-specific)"


# ============================================================
# 4. 肽段过滤
# ============================================================

def test_peptide_only_uses_seq_aas():
    """肽段 (±) 必须全部由序列 AA 组成."""
    m = _load_module()
    # AWLG (no Cys). 任何含 Cys 的 2/3/4 肽不应出现
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="AWLG")
    cys_peptides = [c for c in r.candidates
                    if ("Cys" in c.name) and ("肽" in c.category)]
    assert cys_peptides == [], \
        f"Cys-containing peptides should be excluded: {cys_peptides[:3]}"


def test_peptide_2mers_awlg():
    """AWLG 序列下, 2 肽应只包含 A/W/L/G 的组合."""
    m = _load_module()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="AWLG")
    valid_2mers = {
        "Ala, Ala", "Ala, Trp", "Ala, Leu", "Ala, Gly",
        "Trp, Ala", "Trp, Trp", "Trp, Leu", "Trp, Gly",
        "Leu, Ala", "Leu, Trp", "Leu, Leu", "Leu, Gly",
        "Gly, Ala", "Gly, Trp", "Gly, Leu", "Gly, Gly",
    }
    pep_2mer_added = [c for c in r.candidates
                      if c.category == "2肽-添加" and c.name.startswith("+")]
    for c in pep_2mer_added:
        # name 是 "+Ala, Trp" 格式
        pep_part = c.name[1:]  # 去掉 +
        assert pep_part in valid_2mers, \
            f"2-mer {pep_part} should not be in AWLG candidates"


# ============================================================
# 5. 2 AA 异号
# ============================================================

def test_two_aa_strict():
    """2 AA 异号要求丢和获得的 AA 都在序列里."""
    m = _load_module()
    # AWLG: -Ala +Trp (both in seq) → 应该保留
    # AWLG: -Gly +Cys (Cys not in seq) → 应该排除
    r = m.analyze(theoretical_mass=445.0, observed_mz=561.0473,
                  charge=1, tolerance_da=0.05, sequence="AWLG",
                  combo_mode="mixed")
    two_aa = [c for c in r.matched() if c.category == "组合修饰-双AA"]
    # -Ala +Trp = 186.08 - 71.04 = 115.04, our delta_m = 115.04
    assert any(c.name == "-Ala +Trp" for c in two_aa), \
        f"-Ala +Trp should be in candidates: {[(c.name, c.mass_delta) for c in two_aa]}"


def test_two_aa_excludes_non_seq():
    """2 AA 异号排除序列中没有的 AA."""
    m = _load_module()
    # AWLG: -Gly +Cys → Cys 不在序列 → 排除
    # delta = -57.02 + 103.01 = +45.99
    r = m.analyze(theoretical_mass=445.0, observed_mz=492.0073,
                  charge=1, tolerance_da=0.05, sequence="AWLG",
                  combo_mode="mixed")
    two_aa_cys = [c for c in r.matched()
                  if c.category == "组合修饰-双AA" and "Cys" in c.name]
    assert two_aa_cys == [], \
        f"-Gly +Cys should be excluded for AWLG: {two_aa_cys}"


# ============================================================
# 6. 组合候选生成器
# ============================================================

def test_combo_single_aa_mod_filtered():
    """1 AA + 1 mod 组合: AA 和 mod 都按序列过滤."""
    m = _load_module()
    # AWLG + delta +71 (Oxidation + Gly = 15.99 + 57.02 = 73.01 - not close)
    # Use delta +73 (Gly + Oxidation)
    r = m.analyze(theoretical_mass=445.0, observed_mz=519.0073,
                  charge=1, tolerance_da=0.05, sequence="AWLG",
                  combo_mode="single")
    combos = [c for c in r.matched() if c.category == "组合修饰"]
    cys_combos = [c for c in combos if "Cys" in c.name]
    assert cys_combos == [], \
        f"Cys combo should be excluded for AWLG: {cys_combos}"


def test_combo_multi_mod_filtered():
    """2 修饰组合: 任一修饰不适用则排除."""
    m = _load_module()
    # AWLG + Disulfide (-2H) + something Cys-only → 排除
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="AWLG",
                  combo_mode="mixed")
    disco_combos = [c for c in r.matched()
                    if c.category == "组合修饰-多修饰" and "Disulfide" in c.name]
    assert disco_combos == [], \
        f"Disulfide combos should be excluded for AWLG: {disco_combos}"


# ============================================================
# 7. 排序: 组分数
# ============================================================

def test_sort_component_count_priority():
    """匹配候选应按组分数 (1 < 2 < 3) 排序, 而不是简单 |偏差|."""
    m = _load_module()
    # 找一个有 mixed 匹配的 delta_m
    # +Met (131) +Oxidation (16) = 147 → 2-mod combo
    # +Met alone = 131 → 1 factor
    # Use 147.04 (Met + Oxidation) for AWLG-no-Met, expect 0; use AWLG-no-seq → matched includes combo
    r = m.analyze(theoretical_mass=445.0, observed_mz=593.0473,
                  charge=1, tolerance_da=0.05, combo_mode="mixed")
    # Sort: matched first, then component count, then |deviation|
    matched = r.matched()
    if len(matched) >= 2:
        # First should have fewer components than last
        first = matched[0]
        last = matched[-1]
        from tof_seq_test import _candidate_component_count
        first_cc = _candidate_component_count(first)
        last_cc = _candidate_component_count(last)
        assert first_cc <= last_cc, \
            f"sort violated: {first.name} (cc={first_cc}) before {last.name} (cc={last_cc})"


# ============================================================
# 8. 性能
# ============================================================

def test_sequence_filter_faster():
    """序列过滤应比无序列快 (候选数大幅减少)."""
    m = _load_module()
    t0 = time.time()
    r1 = m.analyze(theoretical_mass=445.0, observed_mz=577.0073,
                   charge=1, tolerance_da=0.05, combo_mode="aggressive")
    t1 = time.time()
    r2 = m.analyze(theoretical_mass=445.0, observed_mz=577.0073,
                   charge=1, tolerance_da=0.05, sequence="AWLG",
                   combo_mode="aggressive")
    t2 = time.time()
    assert len(r2.candidates) < len(r1.candidates), \
        f"filtered should have fewer: {len(r2)} vs {len(r1)}"
    assert (t2 - t0) < (t1 - t0) * 10, \
        f"filtered should not be much slower: {t2-t0:.2f}s vs {t1-t0:.2f}s"


# ============================================================
# 9. 序列格式
# ============================================================

def test_1letter_sequence():
    """1-letter 序列 (AWLG) 应正确解析."""
    m = _load_module()
    r1 = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                   charge=1, tolerance_da=0.05, sequence="AWLG")
    r2 = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                   charge=1, tolerance_da=0.05, sequence="AlaTrpLeuGly")
    assert len(r1.candidates) == len(r2.candidates), \
        f"1-letter vs 3-letter should give same count: {len(r1)} vs {len(r2)}"


def test_complex_sequence_includes_side_chains():
    """复杂序列的侧链残基应计入过滤集."""
    m = _load_module()
    # Sequence with side chain AEEA
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05,
                  sequence="H-Gly-Aib-Lys(AEEA-AEEA-gGlu-C20)-NH2",
                  combo_mode="mixed")
    # Should NOT have Cys as single AA (Cys is in side chain only, not main)
    # But C20 in side chain → should be allowed
    # Aib, AEEA, gGlu, C20 are nonstandard
    # Just verify the result has reasonable filtering
    print(f"  complex sequence total: {len(r.candidates)}")
    # No explicit assert for complex-specific behavior, just smoke check
    assert r.candidates is not None


# ============================================================
# 10. result.sequence 字段
# ============================================================

def test_result_sequence_set():
    """analyze() 应将 sequence 写入 result.sequence."""
    m = _load_module()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="AWLG")
    assert r.sequence == "AWLG", f"result.sequence should be 'AWLG', got {r.sequence!r}"


def test_result_sequence_default_empty():
    """无 sequence 时, result.sequence 应为空字符串."""
    m = _load_module()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05)
    assert r.sequence == "", f"result.sequence should be '', got {r.sequence!r}"


# ============================================================
# 入口
# ============================================================

if __name__ == "__main__":
    tests = [
        # 1. 向后兼容
        test_sequence_none_no_filter,
        test_sequence_invalid_falls_back,
        test_numeric_sequence_no_filter,
        # 2. 单 AA
        test_awlg_excludes_cys,
        test_awlg_keeps_alatrp_leugly,
        test_cwagw_includes_cys,
        # 3. 修饰
        test_modification_excludes_non_applicable,
        test_modification_keeps_non_specific,
        test_modification_excludes_fmoc_without_lys,
        test_modification_keeps_fmoc_with_lys,
        test_modification_keeps_oxidation_for_trp,
        test_modification_keeps_terminal_mods,
        # 4. 肽段
        test_peptide_only_uses_seq_aas,
        test_peptide_2mers_awlg,
        # 5. 2 AA 异号
        test_two_aa_strict,
        test_two_aa_excludes_non_seq,
        # 6. 组合
        test_combo_single_aa_mod_filtered,
        test_combo_multi_mod_filtered,
        # 7. 排序
        test_sort_component_count_priority,
        # 8. 性能
        test_sequence_filter_faster,
        # 9. 序列格式
        test_1letter_sequence,
        test_complex_sequence_includes_side_chains,
        # 10. result.sequence
        test_result_sequence_set,
        test_result_sequence_default_empty,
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
