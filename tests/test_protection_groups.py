"""测试主链末端 + 侧链保护基解析与过滤.

运行: python tests/test_protection_groups.py
或:   pytest tests/test_protection_groups.py -v

v5.1 适配: 项目入口从 v3.0 单文件迁移到 src/tof/ 包, 用 import tof 代替 importlib 加载.
- Alloc- mass 在 v4.6 修正: 56.0262 (v3.0 旧值, 仅 N-烯丙基残基) → 84.0211 (完整保护基)
  详见 docs/v4_5_CHANGELOG.md v4.6 节
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"

# 让 `import tof` 能找到包
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _reload():
    """重置数据层 (CSV) 并返回当前 tof 包.

    v8.3 起不再删除/重导 tof.* 模块: 那会生成新的 module 对象, 让其它测试
    顶层 import 的引用变 stale. `_init_data_layer()` 原地刷新所有表即可.
    """
    import tof
    tof.data._init_data_layer()
    return tof


def _has(candidates, substring):
    return any(substring in c.name for c in candidates)


# ============================================================
# 1. 主链末端 N-端扩展 (+Z-, +Alloc-, +Fmoc-)
# ============================================================

def test_n_term_z_parses():
    """Z- 前缀应正确解析并加 134.0368 Da."""
    m = _reload()
    cs = m.parse_complex_sequence("Z-Ala-Trp-Leu-Gly-OH")
    assert cs.n_term.startswith("N-Cbz")
    assert abs(cs.n_term_correction - 134.0368) < 1e-3, \
        f"expected +134.0368, got {cs.n_term_correction}"


def test_n_term_alloc_parses():
    """Alloc- 前缀应正确解析并加 84.0211 Da.

    v4.6 修正: Alloc residue 56.0262 (烯丙基残基) → 84.0211 (完整保护基, 含 -CO-O-CH2-).
    这是真实化学结构: Alloc = -CO-O-CH2-CH=CH2, 残基为 -CO-O-CH2- (失去 H, 减去 H2O 不算).
    """
    m = _reload()
    cs = m.parse_complex_sequence("Alloc-Ala-Trp-Leu-Gly-OH")
    assert cs.n_term.startswith("N-Alloc")
    assert abs(cs.n_term_correction - 84.0211) < 1e-3, \
        f"expected +84.0211 (v4.6 fixed), got {cs.n_term_correction}"


# ============================================================
# 2. 主链末端 C-端扩展 (+OBzl, +OtBu)
# ============================================================

def test_c_term_obzl_parses():
    """-OBzl 后缀应正确解析并加 90.0470 Da."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Ala-Trp-Leu-Gly-OBzl")
    assert cs.c_term.startswith("C-苄酯")
    assert abs(cs.c_term_correction - 90.0470) < 1e-3


def test_c_term_otbu_parses():
    """-OtBu 后缀应正确解析并加 56.0626 Da."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Ala-Trp-Leu-Gly-OtBu")
    assert cs.c_term.startswith("C-叔丁酯")
    assert abs(cs.c_term_correction - 56.0626) < 1e-3


def test_n_and_c_term_combined():
    """N-端 Z- 与 C-端 -OtBu 同时使用."""
    m = _reload()
    cs = m.parse_complex_sequence("Z-Ala-Trp-Leu-Gly-OtBu")
    assert abs(cs.n_term_correction - 134.0368) < 1e-3
    assert abs(cs.c_term_correction - 56.0626) < 1e-3


# ============================================================
# 3. 侧链保护基解析
# ============================================================

def test_side_chain_boc_on_lys():
    """Lys(Boc) 应正确解析并加 Boc 质量."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Lys(Boc)-OH")
    assert 0 in cs.side_protection
    assert cs.side_protection[0] == [("Boc", 100.05246)]
    # Lys(128.0950) + Boc(100.05246) + H2O(18.0106) = 246.1581
    assert abs(cs.total_mass - 246.1581) < 1e-3, f"got {cs.total_mass}"


def test_side_chain_tbu_on_tyr():
    """Tyr(tBu) 应正确解析并加 tBu 质量."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Tyr(tBu)-OH")
    # Tyr(163.0633) + tBu(56.0626) + H2O(18.0106) = 237.1365
    assert abs(cs.total_mass - 237.1365) < 1e-3, f"got {cs.total_mass}"


def test_side_chain_trt_on_cys():
    """Cys(Trt) 应正确解析."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Cys(Trt)-OH")
    # Cys(103.0091) + Trt(242.10962) + H2O(18.0106) = 363.1294
    assert abs(cs.total_mass - 363.1294) < 1e-3, f"got {cs.total_mass}"


def test_side_chain_stbu_on_cys():
    """Cys(StBu) 应正确解析 (StBu 是 Cys 的常见硫保护基)."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Cys(StBu)-OH")
    # Cys(103.0091) + StBu(88.03471) + H2O(18.0106) = 209.0545
    assert abs(cs.total_mass - 209.0545) < 1e-3, f"got {cs.total_mass}"


def test_side_chain_multiple_prot_groups():
    """同一残基上挂多个保护基: Cys(Trt-StBu)."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Cys(Trt-StBu)-OH")
    assert cs.side_protection[0] == [("Trt", 242.10962), ("StBu", 88.03471)]
    # Cys + Trt + StBu + H2O
    expected = 103.0091 + 242.10962 + 88.03471 + 18.0106
    assert abs(cs.total_mass - expected) < 1e-3, \
        f"got {cs.total_mass}, expected {expected}"


def test_side_chain_mixed_prot_and_residue():
    """侧链混合保护基与残基: Lys(AEEA-Boc)."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Lys(AEEA-Boc)-OH")
    assert cs.side_chains[0] == ["AEEA"]
    assert cs.side_protection[0] == [("Boc", 100.05246)]
    # Lys(128.0950) + AEEA(145.0739) + Boc(100.05246) + H2O(18.0106)
    expected = 128.0950 + 145.0739 + 100.05246 + 18.0106
    assert abs(cs.total_mass - expected) < 1e-3, f"got {cs.total_mass}"


def test_side_chain_prot_in_long_sequence():
    """长链中段挂保护基: H-Gly-Aib-Lys(Boc)-Asp-NH2."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Gly-Aib-Lys(Boc)-Asp-NH2")
    assert cs.main_chain == ["Gly", "Aib", "Lys", "Asp"]
    assert 2 in cs.side_protection and cs.side_protection[2] == [("Boc", 100.05246)]
    # 手算
    expected = (57.0215 + 85.0527 + 128.0950 + 115.0269
                + 100.05246 + 18.0106 + (-0.98401))
    assert abs(cs.total_mass - expected) < 1e-3, f"got {cs.total_mass}"


def test_side_chain_pbf_on_arg():
    """Arg(Pbf) 应正确解析 (Arg 胍基保护)."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Arg(Pbf)-OH")
    assert cs.side_protection[0] == [("Pbf", 252.08208)]


def test_side_chain_dde_on_lys():
    """Lys(Dde) 应正确解析."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Lys(Dde)-OH")
    assert cs.side_protection[0] == [("Dde", 164.08378)]


def test_side_chain_unknown_prot_rejected():
    """未识别的侧链 token 应报错."""
    m = _reload()
    try:
        m.parse_complex_sequence("H-Lys(NotAProtGroup)-OH")
        assert False, "should have raised ValueError"
    except ValueError as e:
        assert "未知" in str(e) or "无法识别" in str(e), str(e)


# ============================================================
# 2b. 侧链羧基酯保护 (OXXX 前缀, 用于 Glu/Asp 的 -COOH → -COOR)
# ============================================================

def test_side_chain_otbu_on_glu():
    """Glu(OtBu) 应正确解析: 侧链 γ-羧基叔丁酯保护.

    Glu(OtBu) 是 Fmoc 肽合成中最常见的 Glu 侧链保护形式.
    质量上 OtBu(56.0626) 与 tBu(56.0626) 相同, 但 token 不同.
    """
    m = _reload()
    cs = m.parse_complex_sequence("H-Glu(OtBu)-OH")
    assert cs.main_chain == ["Glu"]
    assert 0 in cs.side_protection
    assert cs.side_protection[0] == [("OtBu", 56.06264)]
    # Glu(129.0426) + OtBu(56.06264) + H2O(18.0106) = 203.1158
    assert abs(cs.total_mass - 203.1158) < 1e-3, f"got {cs.total_mass}"


def test_side_chain_otbu_on_asp():
    """Asp(OtBu) 应正确解析: 侧链 β-羧基叔丁酯保护."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Asp(OtBu)-OH")
    assert cs.side_protection[0] == [("OtBu", 56.06264)]
    # Asp(115.0269) + OtBu(56.06264) + H2O(18.0106) = 189.1001
    assert abs(cs.total_mass - 189.1001) < 1e-3, f"got {cs.total_mass}"


def test_side_chain_obzl_on_glu():
    """Glu(OBzl) 应正确解析: 侧链苄酯保护 (mass 90.04698)."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Glu(OBzl)-OH")
    assert cs.side_protection[0] == [("OBzl", 90.04698)]
    # Glu(129.0426) + OBzl(90.04698) + H2O(18.0106) = 237.1001
    assert abs(cs.total_mass - 237.1001) < 1e-3, f"got {cs.total_mass}"


def test_side_chain_ome_on_glu():
    """Glu(OMe) 应正确解析: 侧链甲酯保护 (mass 14.01566)."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Glu(OMe)-OH")
    assert cs.side_protection[0] == [("OMe", 14.01566)]
    # Glu(129.0426) + OMe(14.01566) + H2O(18.0106) = 161.0688
    assert abs(cs.total_mass - 161.0688) < 1e-3, f"got {cs.total_mass}"


def test_end_to_end_full_sequence():
    """合成 12 残基测试序列端到端 (覆盖 Fmoc + 五种侧链保护基):
    Fmoc-Ala-Ala-Gln(Trt)-Phe-Val-Asn(Trt)-Glu(OtBu)-Glu(OtBu)-Ile-Leu-Tyr(tBu)-Lys(Boc)-OH
    """
    m = _reload()
    seq = ("Fmoc-Ala-Ala-Gln(Trt)-Phe-Val-Asn(Trt)-Glu(OtBu)-Glu(OtBu)-"
           "Ile-Leu-Tyr(tBu)-Lys(Boc)-OH")
    cs = m.parse_complex_sequence(seq)
    assert cs.n_term.startswith("N-Fmoc")
    assert "自由羧酸" in cs.c_term  # -OH 默认
    assert cs.main_chain == ["Ala", "Ala", "Gln", "Phe", "Val", "Asn",
                             "Glu", "Glu", "Ile", "Leu", "Tyr", "Lys"]
    assert cs.side_protection == {
        2: [("Trt",  242.10962)],   # Gln
        5: [("Trt",  242.10962)],   # Asn
        6: [("OtBu",  56.06264)],   # Glu
        7: [("OtBu",  56.06264)],   # Glu
        10: [("tBu",  56.06264)],   # Tyr
        11: [("Boc", 100.05246)],   # Lys
    }
    assert abs(cs.total_mass - 2398.2628) < 1e-3, \
        f"expected 2398.2628, got {cs.total_mass}"


def test_n_term_fmoc_parses():
    """Fmoc- 前缀应正确解析并加 +222.06812 Da."""
    m = _reload()
    cs = m.parse_complex_sequence("Fmoc-Ala-Trp-Leu-Gly-OH")
    assert cs.n_term.startswith("N-Fmoc")
    assert abs(cs.n_term_correction - 222.06812) < 1e-3, \
        f"Fmoc mass should be 222.06812 (full Fmoc on N), got {cs.n_term_correction}"


# ============================================================
# 4. applies_to 序列过滤
# ============================================================

def test_boc_excluded_for_pure_gly():
    """N 端已封端 + 纯 Gly 时, +Boc residue 应排除 (无可用位点)."""
    m = _reload()
    # v7.0: Boc 也能保护自由 N 端, 所以用 Ac- 封端来测"侧链无适用残基"
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05,
                  sequence="Ac-Gly-Gly-Gly-Gly-OH")
    boc = [c for c in r.candidates if "Boc residue" in c.name]
    assert boc == [], \
        f"+Boc residue should be excluded for Ac-GGGG: {boc}"


def test_boc_kept_for_lys_sequence():
    """序列含 Lys 时, +Boc residue 应保留."""
    m = _reload()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="K")
    boc = [c for c in r.candidates if "Boc residue" in c.name]
    assert boc, "+Boc residue should be present for Lys sequence"


def test_cys_specific_prots_only_for_cys():
    """StBu/Acm/Mob (Cys 专一) 仅 Cys 序列下出现."""
    m = _reload()
    # AWLG (no Cys) — StBu/Acm/Mob 应排除
    r_awlg = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                       charge=1, tolerance_da=0.05, sequence="AWLG")
    for prot in ("StBu residue", "Acm residue", "Mob residue"):
        matches = [c for c in r_awlg.candidates if prot in c.name]
        assert matches == [], f"+{prot} should be excluded for AWLG (no Cys): {matches}"

    # 单 Cys 序列
    r_cys = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                      charge=1, tolerance_da=0.05, sequence="C")
    for prot in ("StBu residue", "Acm residue", "Mob residue"):
        matches = [c for c in r_cys.candidates if prot in c.name]
        assert matches, f"+{prot} should be present for Cys sequence"


def test_lys_specific_prots():
    """Dde/ivDde/Alloc (Lys 专一) 仅 Lys 序列下出现."""
    m = _reload()
    # v7.0: Alloc 也能保护自由 N 端 → 用 Ac- 封端排除 N 端干扰
    r_blocked = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                          charge=1, tolerance_da=0.05,
                          sequence="Ac-Ala-Trp-Leu-Gly-OH")
    for prot in ("Dde residue", "ivDde residue", "Alloc residue"):
        matches = [c for c in r_blocked.candidates if prot in c.name]
        assert matches == [], f"+{prot} should be excluded for Ac-AWLG: {matches}"

    r_lys = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                      charge=1, tolerance_da=0.05, sequence="K")
    for prot in ("Dde residue", "ivDde residue", "Alloc residue"):
        matches = [c for c in r_lys.candidates if prot in c.name]
        assert matches, f"+{prot} should be present for Lys"


def test_arg_specific_prots():
    """Pbf/Pmc (Arg/Cit/Trp 适用) 仅对应残基序列下出现."""
    m = _reload()
    # v7.0: Pmc 的 side_chain_prot 也含 Trp, 所以用无 Arg/Cit/Trp 的序列
    r_other = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                        charge=1, tolerance_da=0.05,
                        sequence="Ac-Ala-Leu-Gly-OH")
    for prot in ("Pbf residue", "Pmc residue"):
        matches = [c for c in r_other.candidates if prot in c.name]
        assert matches == [], f"+{prot} should be excluded for Ac-ALG"

    r_arg = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                      charge=1, tolerance_da=0.05, sequence="R")
    for prot in ("Pbf residue", "Pmc residue"):
        matches = [c for c in r_arg.candidates if prot in c.name]
        assert matches, f"+{prot} should be present for Arg"


def test_trp_boc_applicable():
    """Trp 也可被 Boc 保护: 含 Trp 序列应出现 +Boc residue."""
    m = _reload()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="W")
    boc = [c for c in r.candidates if "Boc residue" in c.name]
    assert boc, "+Boc residue should be present for Trp sequence"


# ============================================================
# 5. 端到端: parse_complex_sequence 解析 + analyze 候选
# ============================================================

def test_end_to_end_complex_with_prot_group():
    """完整工作流: 解析 + analyze 一致.

    测的是 "Boc 未脱保护" 这个真实杂质场景:
    - 解析 H-Tyr-Lys-OH 得到 total_mass_with_Boc
    - analyze 时假设 m/z 对应的中性质量比无 Boc 的母体多 100.04 Da
    - 应在匹配中找到 +Boc residue 候选
    """
    m = _reload()
    # 无 Boc 的母体: H-Tyr-Lys-OH
    cs_base = m.parse_complex_sequence("H-Tyr-Lys-OH")
    mass_base = cs_base.total_mass
    # 含 Boc 的目标分子: 母体 + 100.04 Da
    observed_mz = mass_base + 100.05246 + 1.0073  # +1 proton, +1 Boc

    r = m.analyze(theoretical_mass=mass_base,
                  observed_mz=observed_mz,
                  charge=1, tolerance_da=0.05,
                  sequence="TyrLys")  # 用 3-letter 拼接让 _sequence_aa_set 工作
    boc = [c for c in r.matched() if "Boc residue" in c.name]
    assert boc, \
        f"+Boc residue should match for Boc-protected Tyr-Lys: {len(boc)} matches"


def test_acetyl_non_specific_keeps():
    """Ac (Acetylation) 非特异, 任何序列下都存在."""
    m = _reload()
    r = m.analyze(theoretical_mass=445.0, observed_mz=503.0,
                  charge=1, tolerance_da=0.05, sequence="AWLG")
    ac = [c for c in r.candidates if "Ac (Acetylation)" in c.name]
    assert ac, "Acetylation should always be present"


# ============================================================
# 6. 数据层验证 (CSV 加载)
# ============================================================

def test_csv_has_prot_groups():
    """CSV 加载后 _SIDE_CHAIN_PROT_GROUPS 应保留全部 37 项."""
    m = _reload()
    assert len(m._SIDE_CHAIN_PROT_GROUPS) == 37, \
        f"inline should have 37 protection groups, got {len(m._SIDE_CHAIN_PROT_GROUPS)}"
    for tok in ("Boc", "Fmoc", "tBu", "Trt", "Pbf", "Pmc", "Tos",
                "Dde", "ivDde", "Alloc", "Mmt", "Mtt",
                "StBu", "Acm", "Mob", "Z",
                "OMe", "OEt", "OBzl", "OtBu",
                # v6.2 新增
                "OMpe", "OEpe", "OAll", "ODmab", "O1Ad", "Mtr", "Mts",
                "Dnp", "Bzl", "ClTrt", "Xan", "Dmb", "Tmob", "Mbh",
                "Npys", "2BrZ", "ClZ"):
        assert tok in m._SIDE_CHAIN_PROT_GROUPS, f"missing {tok}"


def test_csv_has_terminal_caps():
    """CSV 应有 Z-, Alloc-, -OBzl, -OtBu."""
    m = _reload()
    for prefix in ("Z-", "Alloc-"):
        assert prefix in m.N_TERM_PREFIXES, f"missing N-term {prefix}"
    for suffix in ("-OBzl", "-OtBu"):
        assert suffix in m.C_TERM_SUFFIXES, f"missing C-term {suffix}"


# ============================================================
# 入口
# ============================================================

if __name__ == "__main__":
    tests = [
        # 主链末端
        test_n_term_z_parses,
        test_n_term_alloc_parses,
        test_n_term_fmoc_parses,
        test_c_term_obzl_parses,
        test_c_term_otbu_parses,
        test_n_and_c_term_combined,
        # 侧链保护基
        test_side_chain_boc_on_lys,
        test_side_chain_tbu_on_tyr,
        test_side_chain_trt_on_cys,
        test_side_chain_stbu_on_cys,
        test_side_chain_multiple_prot_groups,
        test_side_chain_mixed_prot_and_residue,
        test_side_chain_prot_in_long_sequence,
        test_side_chain_pbf_on_arg,
        test_side_chain_dde_on_lys,
        test_side_chain_otbu_on_glu,
        test_side_chain_otbu_on_asp,
        test_side_chain_obzl_on_glu,
        test_side_chain_ome_on_glu,
        test_end_to_end_full_sequence,
        test_side_chain_unknown_prot_rejected,
        # applies_to 过滤
        test_boc_excluded_for_pure_gly,
        test_boc_kept_for_lys_sequence,
        test_cys_specific_prots_only_for_cys,
        test_lys_specific_prots,
        test_arg_specific_prots,
        test_trp_boc_applicable,
        # 端到端
        test_end_to_end_complex_with_prot_group,
        test_acetyl_non_specific_keeps,
        # inline 回退
        test_csv_has_prot_groups,
        test_csv_has_terminal_caps,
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
