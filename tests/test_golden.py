"""v7.0 行为基线 (golden tests).

目的: 后续重构 (拆分 analyze / 统一序列模型 / 数据层单一真源) 时,
如果输出发生非预期变化, 这些测试会立即报错.

规则:
- 期望值只在**有意的**行为变更时更新, 并在 docs/v4_5_CHANGELOG.md 写明.
- 只冻结 matched 候选 (以及少量 total/first-N), 不冻结全部噪声候选.
- 不依赖 GUI / 屏幕 / 时间, 可在任何环境跑.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof.analyze import analyze  # noqa: E402
from tof.importers import batch_analyze  # noqa: E402
from tof.input_resolver import resolve_sequence_or_mass  # noqa: E402
from tof.parse import parse_complex_sequence  # noqa: E402
from tof.sequence import sequence_mass  # noqa: E402
from tof.spps import spps_cycles  # noqa: E402


def _matched(r):
    """matched 候选 → 稳定排序的 (name, mass_delta, category)."""
    return sorted((c.name, round(c.mass_delta, 4), c.category)
                  for c in r.matched())


def _first_matched(r, n):
    return [(c.name, round(c.mass_delta, 4)) for c in r.matched()[:n]]


def test_golden_bare_boc_residue():
    """裸肽 + Boc 残留: 只命中 Boc residue (锚点 Lys2/N 端)."""
    seq = "H-Ala-Lys-Cys-OH"
    theo = parse_complex_sequence(seq).total_mass
    r = analyze(theo, theo + 100.05246 + 1.007276, 1, tolerance_da=0.05,
                sequence=seq, search_aa_loss=True, search_byproduct=True)
    assert _matched(r) == [
        ("Boc residue", 100.0525, "修饰-保护基残留"),
    ], _matched(r)


def test_golden_explicit_protection_loss():
    """显式 Fmoc-Lys(ivDde)-Cys(Trt): Δ=-ivDde 只命中 ivDde 丢失."""
    seq = "Fmoc-Ala-Lys(ivDde)-Cys(Trt)-OH"
    theo = parse_complex_sequence(seq).total_mass
    r = analyze(theo, theo - 206.13076 + 1.007276, 1, tolerance_da=0.05,
                sequence=seq, search_aa_loss=True, search_byproduct=True)
    assert _matched(r) == [
        ("ivDde 丢失", -206.1308, "修饰-保护基丢失"),
    ], _matched(r)


def test_golden_no_fake_protection_loss():
    """无保护基序列: Δ=-ivDde 不应命中任何保护基丢失."""
    seq = "H-Ala-Lys-Cys-OH"
    theo = parse_complex_sequence(seq).total_mass
    r = analyze(theo, theo - 206.13076 + 1.007276, 1, tolerance_da=0.05,
                sequence=seq, search_aa_loss=True, search_byproduct=True)
    assert r.matched_count == 0, _matched(r)
    assert len(r.candidates) == 58, len(r.candidates)


def test_golden_no_fake_acm_loss():
    """无 Acm 保护的 Cys: Δ=-Acm 只命中 -Ala / 常规组合, 不命中 Acm 丢失."""
    seq = "H-Ala-Lys-Cys-OH"
    theo = parse_complex_sequence(seq).total_mass
    r = analyze(theo, theo - 71.03713 + 1.007276, 1, tolerance_da=0.05,
                sequence=seq, search_aa_loss=True, search_byproduct=True)
    names = [c.name for c in r.matched()]
    assert "Acm 丢失" not in names, names
    assert _matched(r) == [
        ("-Ala", -71.0371, "单氨基酸-缺失"),
        ("-Cys + Double oxidation (+2O)", -71.0194, "组合修饰-多缺失+多修饰"),
        ("-Lys + IAM adduct on Cys", -71.0735, "组合修饰-多缺失+多修饰"),
    ], _matched(r)


def test_golden_multi_protection_site_alloc():
    """两个保护基必须能分到不同位点: GAG 不行, GAGK 可以."""
    delta = 100.05246 + 222.06812
    for seq, expected in (("GAG", False), ("GAGK", True)):
        _, theo = sequence_mass(seq)
        r = analyze(theo, theo + delta + 1.007276, 1, tolerance_da=0.01,
                    sequence=seq, search_aa_loss=False,
                    search_aa_insertion=False, search_byproduct=True,
                    byproduct_max_count=2)
        both = [c.name for c in r.candidates
                if "Boc residue" in c.name and "Fmoc residue" in c.name]
        assert bool(both) is expected, (seq, both)


def test_golden_truncation_two_loss():
    """N/C 端截短 K=2: -Ala, Lys 命中."""
    seq = "H-Ala-Lys-Cys-Asp-Glu-OH"
    theo = parse_complex_sequence(seq).total_mass
    delta = -(71.03713 + 128.09501)
    r = analyze(theo, theo + delta + 1.007276, 1, tolerance_da=0.05,
                sequence=seq, search_aa_loss=True, aa_loss_count=2,
                aa_loss_mode="truncation", search_byproduct=False)
    assert _matched(r) == [
        ("-Ala, Lys", -199.1321, "组合修饰-多缺失"),
    ], _matched(r)


def test_golden_subset_respects_counts():
    """subset K=2: 只有 1 个 Gly 时不出 -Gly,Gly; 2 个 Gly 时出."""
    d = -2 * 57.02146
    one = "Gly-Ala-Cys-OH"
    r1 = analyze(parse_complex_sequence(one).total_mass,
                 parse_complex_sequence(one).total_mass + d + 1.007276,
                 1, tolerance_da=0.05, sequence=one,
                 search_aa_loss=True, aa_loss_count=2,
                 aa_loss_mode="subset", search_byproduct=False)
    assert r1.matched_count == 0, [c.name for c in r1.matched()]

    two = "Gly-Gly-Ala-OH"
    r2 = analyze(parse_complex_sequence(two).total_mass,
                 parse_complex_sequence(two).total_mass + d + 1.007276,
                 1, tolerance_da=0.05, sequence=two,
                 search_aa_loss=True, aa_loss_count=2,
                 aa_loss_mode="subset", search_byproduct=False)
    names = [c.name for c in r2.matched()]
    assert "-Gly, Gly" in names, names


def test_golden_k2m2_noise_baseline():
    """K=2/M=2 subset: 记录候选总量 / 匹配数 / 前 5 条 (降噪基线).

    v9.0 更新: v8.3.1 把 +44 从平均 44.0095 改成单同位素 43.98983 后,
    候选 365→356, 匹配 266→257; v8.3.1 当时未跑全量, 本次一并同步基线.
    """
    seq = ("Fmoc-Lys(ivDde)-Gly-Gly-Gly-Ser-Ser-Ser-Ala-Leu-Leu-Arg-Arg-"
           "Arg-His-Tyr-Tyr-Tyr-Asn-Trp-Thr-Gln-Pro-NH2")
    theo = parse_complex_sequence(seq).total_mass
    r = analyze(theo, theo - 206.13076 + 1.007276, 1, tolerance_da=0.05,
                sequence=seq, search_aa_loss=True, aa_loss_count=2,
                aa_loss_mode="subset", search_byproduct=True,
                byproduct_max_count=2)
    assert len(r.candidates) == 356, len(r.candidates)
    assert r.matched_count == 257, r.matched_count
    assert _first_matched(r, 5) == [
        ("ivDde 丢失", -206.1308),
        ("-Tyr + Arg to Orn (deguanidination)", -206.093),
        ("-His, Lys + Acetate adduct", -206.1406),
        ("-His, Pro + Formylation (CHO)", -206.1168),
        ("-His, Leu + PEG-1 adduct (+CH2CH2O)", -206.1168),
    ], _first_matched(r, 5)


def test_golden_unimod_matches():
    """Unimod 启用时, Δ=+42.0106 的匹配列表 (含 Unimod#1 Acetyl)."""
    _, theo = sequence_mass("GAG")
    r = analyze(theo, theo + 42.0106 + 1.007276, 1, tolerance_da=0.05,
                sequence="GAG", search_aa_loss=False,
                search_aa_insertion=False, search_byproduct=False,
                use_unimod=True)
    expected = [
        ("Ac (Acetylation)", 42.0106, "修饰-保护基残留"),
        ("Unimod#1 Acetyl", 42.0106, "修饰-Unimod"),
        ("Unimod#1047 Ala->Xle", 42.047, "修饰-Unimod"),
        ("Unimod#1305 Propyl", 42.047, "修饰-Unimod"),
        ("Unimod#37 Trimethyl", 42.047, "修饰-Unimod"),
        ("Unimod#52 Guanidinyl", 42.0218, "修饰-Unimod"),
        ("Unimod#575 Gly->Val", 42.047, "修饰-Unimod"),
    ]
    assert _matched(r) == sorted(expected), _matched(r)


def test_golden_spps_cycles():
    """SPPS 逐 cycle: 4 个 cycle 的残基 / 保护基 / 三种质量."""
    res = spps_cycles("H-Gly-Phe-Leu-Lys-OH")
    got = [(c.cycle, c.residue, c.protections, round(c.mass_bare, 4),
            round(c.mass_fmoc, 4), round(c.mass_intermediate, 4))
           for c in res.cycles]
    expected = [
        (1, "Lys", ("Boc",), 146.1056, 368.1737, 468.2261),
        (2, "Leu", (), 259.1897, 481.2578, 581.3103),
        (3, "Phe", (), 406.2581, 628.3262, 728.3787),
        (4, "Gly", (), 463.2796, 685.3477, 785.4002),
    ]
    assert got == expected, got


def test_golden_batch_import():
    """批量导入: 复杂序列保留完整保护基文本, 只命中 ivDde 丢失."""
    theo = parse_complex_sequence("Fmoc-Ala-Lys(ivDde)-OH").total_mass
    mz = (theo - 206.13076) + 1.007276
    rows = [{"sequence": "Fmoc-Ala-Lys(ivDde)-OH",
             "mz": f"{mz:.4f}", "charge": "1"}]
    defaults = {
        "tolerance_da": 0.05,
        "search_aa_loss": True, "aa_loss_count": 1,
        "aa_loss_mode": "subset",
        "search_aa_insertion": False,
        "search_byproduct": True, "byproduct_max_count": 1,
    }
    results, failures = batch_analyze(rows, defaults=defaults)
    assert not failures, failures
    r = results[0]
    assert r.sequence == "Fmoc-Ala-Lys(ivDde)-OH", r.sequence
    assert _matched(r) == [
        ("ivDde 丢失", -206.1308, "修饰-保护基丢失"),
    ], _matched(r)


def test_golden_input_resolver():
    """统一输入解析: 复杂 / 1-letter / 纯质量."""
    x = resolve_sequence_or_mass("H-Ala-Lys-OH")
    assert (round(x.mass, 4), x.sequence) == (217.1427, "H-Ala-Lys-OH")
    x = resolve_sequence_or_mass("GAG")
    assert (round(x.mass, 4), x.sequence) == (203.0906, "GlyAlaGly")
    x = resolve_sequence_or_mass("445.0")
    assert (x.mass, x.sequence) == (445.0, "")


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
