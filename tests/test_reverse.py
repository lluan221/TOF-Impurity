"""v8.4 FIO 反向解析测试.

覆盖:
- 同位素顶点 (碳模式 vs 全元素卷积)
- 建库: 母体 / 截短 / 缺失 / 二肽块 / endo / DKP / 侧链残留 / 去重
- 匹配: 包络顶点 / 电荷提示先试再放开 / Na/K 加合物 / 同位素邻峰
- 峰表解析 / 项目目录 / CSV 导出 / 边界条件

运行: python tests/test_reverse.py
"""
import csv
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof.constants import PROTON_MASS
from tof.data import _load_composition_for_aa, _load_composition_for_mod
from tof.isotope import (C13_SHIFT, apex_index, apex_shift, carbon_count,
                         isotopologue_shifts)
from tof.reverse import (ImpurityEntry, MatchResult, Peak, ReverseLibrary,
                         build_library, export_matches_csv, load_project,
                         match_peaks, parse_peak_text, run_project,
                         write_project_template)
from tof.spps import spps_cycles

SEQ7 = "H-Gly-Ala-Lys(Boc)-Ser-Thr(tBu)-Gly-Arg(Pbf)-NH2"
SEQ20 = ("H-Gly-Leu-Tyr-Val-Glu-Phe-Asp-His-Met-Ile-Pro-Asn-Gln-Trp-"
         "Ala-Lys-Gly-Arg-Ser-Thr-OH")
EXAMPLE_PEAKS = ROOT / "docs" / "fio_template" / "peaks_example.csv"
TEMPLATE_INI = ROOT / "docs" / "fio_template" / "project.ini"


# ---------------------------------------------------------------- 同位素
_ISOTOPES = {
    "C": [(0.0, 0.9893), (1.00335484, 0.0107)],
    "H": [(0.0, 0.999885), (1.00627675, 0.000115)],
    "N": [(0.0, 0.99636), (0.99703489, 0.00364)],
    "O": [(0.0, 0.99757), (1.00421708, 0.00038), (2.00424499, 0.00205)],
    "S": [(0.0, 0.9499), (0.99938776, 0.0075),
          (1.99579590, 0.0425), (3.99580, 0.0001)],
}


def _conv(a, b):
    out = {}
    for s1, p1 in a.items():
        for s2, p2 in b.items():
            s = round(s1 + s2, 3)
            p = p1 * p2
            if s > 15.0 or p < 1e-10:   # 只看顶点附近; 防止 H/O 组合状态爆炸
                continue
            out[s] = out.get(s, 0.0) + p
    return out


def _elem_dist(n, iso):
    d = {0.0: 1.0}
    for _ in range(n):
        d = _conv(d, dict(iso))
        d = {s: p for s, p in d.items() if p > 1e-10}
    return d


def _exact_apex_shift(comp):
    d = {0.0: 1.0}
    for el, n in comp.items():
        if n > 0 and el in _ISOTOPES:
            d = _conv(d, _elem_dist(int(n), _ISOTOPES[el]))
    return max(d, key=d.get)


def _comp_for(aas):
    comp = {}
    for aa in aas:
        for k, v in (_load_composition_for_aa(aa) or {}).items():
            comp[k] = comp.get(k, 0) + v
    comp["H"] = comp.get("H", 0) + 2
    comp["O"] = comp.get("O", 0) + 1
    return comp


def test_isotope_apex_indices():
    assert apex_index(0) == 0
    assert apex_index(36) == 0
    assert apex_index(121) == 1
    assert apex_index(227) == 2
    assert abs(apex_shift(121) - C13_SHIFT) < 1e-9
    shifts = isotopologue_shifts(0, window=1)
    assert shifts == [(0, 0.0), (1, C13_SHIFT)], shifts
    shifts = isotopologue_shifts(121, window=1)
    assert [r for r, _ in shifts] == [0, 1, 1], shifts


def test_isotope_carbon_mode_matches_full_convolution():
    c7 = _comp_for(["Ser", "Lys", "Thr", "Arg", "Gly"])
    for k, v in _load_composition_for_mod("Fmoc-").items():
        c7[k] = c7.get(k, 0) + v
    for k, v in _load_composition_for_mod("-NH2").items():
        c7[k] = c7.get(k, 0) + v
    c20 = _comp_for(["Ala", "Gly", "Ser", "Lys", "Thr", "Arg", "Gly", "Leu",
                     "Tyr", "Val", "Glu", "Phe", "Asp", "His", "Met", "Ile",
                     "Pro", "Asn", "Gln", "Trp"])
    for k, v in _load_composition_for_mod("Fmoc-").items():
        c20[k] = c20.get(k, 0) + v
    c40 = dict(c20)
    for k, v in c20.items():
        c40[k] = c40.get(k, 0) + v
    for comp in (c7, c20, c40):
        n_c = carbon_count(comp)
        exact = _exact_apex_shift(comp)
        fast = apex_shift(n_c)
        assert abs(exact - fast) < 0.01, (n_c, exact, fast)


# ---------------------------------------------------------------- 建库
def test_library_parent_matches_spps():
    lib = build_library(SEQ7, 5, capped_cycles="2,4")
    main = next(e for e in lib.entries if e.kind == "产品")
    spps = spps_cycles(SEQ7).cycles[4].mass_fmoc
    assert abs(main.mass - spps) < 0.002, (main.mass, spps)
    assert lib.parent_carbon == 36
    assert main.form == "Fmoc" and main.delta == 0


def test_library_lys_deletion_merges_with_fmoc_truncation():
    lib = build_library(SEQ7, 5, capped_cycles="2,4")
    near = [e for e in lib.entries if abs(e.mass - 640.297) < 0.01]
    assert near, "缺少 640.297 附近的条目"
    assert any("缺失" in e.causes and
               any("脱保护不完全" in c for c in e.causes)
               for e in near), [(e.name, e.causes) for e in near]


def test_library_side_products():
    lib = build_library(SEQ7, 5, capped_cycles="2,4")

    def by_delta(d):
        return [e for e in lib.entries if abs(e.delta - d) < 0.02]

    co2 = by_delta(43.98983)
    assert co2 and "Lys3" in co2[0].sites, [(e.name, e.sites) for e in co2]
    tbu = by_delta(56.06264)
    assert tbu and {"Lys3", "Ser4", "Thr5"} <= set(tbu[0].sites)
    so3 = by_delta(79.95680)
    assert so3 and "Arg7" in so3[0].sites
    pbf = by_delta(252.08208)
    assert pbf and "Arg7" in pbf[0].sites


def test_library_dkp():
    lib = build_library(SEQ7, 5)
    dkp = [e for e in lib.entries
           if e.kind == "DKP" and e.name == "DKP(Lys-Ser)"]
    assert dkp and abs(dkp[0].mass - 215.127) < 0.002
    assert dkp[0].form == "DKP"


def test_library_block_deletion():
    seq = "H-Gly-Ala-Lys-Ser-[Thr-Gly]-Arg-NH2"
    lib = build_library(seq, 5)
    block = [e for e in lib.entries if e.kind == "缺失(二肽块)"]
    assert block, "没有二肽块缺失条目"
    names = [e.name for e in block]
    assert any("-Thr, Gly" in n for n in names), names
    assert block[0].plausibility >= 70


def test_library_capped_cycle_ac():
    lib = build_library(SEQ7, 5, capped_cycles="2")
    ac = [e for e in lib.entries if e.kind == "Ac截短"]
    assert any(e.name.startswith("Ac-Gly-Arg") for e in ac), [e.name for e in ac]
    lib0 = build_library(SEQ7, 5, capped_cycles="")
    assert not [e for e in lib0.entries if e.kind == "Ac截短"]


# ---------------------------------------------------------------- 匹配
def _example_peaks():
    text = EXAMPLE_PEAKS.read_text(encoding="utf-8")
    peaks, errors = parse_peak_text(text)
    assert not errors, errors
    return peaks


def test_match_example_peaks():
    lib = build_library(SEQ7, 5, capped_cycles="2,4")
    res = match_peaks(lib, _example_peaks(), max_results_per_peak=5)
    assert len(res.matches) == 9, len(res.matches)
    assert not res.unmatched, [(p.mz, p.charge) for p in res.unmatched]
    by_mz = {}
    for m in res.matches:
        by_mz.setdefault(round(m.peak.mz, 4), []).append(m)
    main = by_mz[769.3993][0]
    assert main.z == 1 and main.adduct == "H" and main.isotope_rank == 0
    assert "Fmoc-Lys-Ser-Thr-Gly-Arg" in main.entry.name
    assert by_mz[791.3812][0].adduct == "Na"
    assert by_mz[807.3552][0].adduct == "K"
    assert by_mz[770.4026][0].isotope_rank == 1
    assert by_mz[385.2033][0].z == 2


def test_charge_hint_opens_when_wrong():
    lib = build_library(SEQ20, 20)
    main = next(e for e in lib.entries if e.kind == "产品")
    z = 2
    mz = (main.mass + apex_shift(main.carbon) + z * PROTON_MASS) / z
    res = match_peaks(lib, [Peak(mz=mz, charge=1)], charges=(1, 2, 3, 4, 5))
    assert len(res.matches) == 1
    m = res.matches[0]
    assert m.z == 2 and m.charge_flag == "opened" and m.isotope_rank == 0


def test_mono_basis_misses_apex():
    lib = build_library(SEQ20, 20)
    main = next(e for e in lib.entries if e.kind == "产品")
    z = 2
    mz = (main.mass + apex_shift(main.carbon) + z * PROTON_MASS) / z
    res = match_peaks(lib, [Peak(mz=mz, charge=z)], charges=(z,),
                      peak_basis="mono")
    assert not res.matches and len(res.unmatched) == 1


def test_unmatched_peak():
    lib = build_library(SEQ7, 5)
    res = match_peaks(lib, [Peak(mz=12345.678, charge=1)])
    assert not res.matches and len(res.unmatched) == 1


# ---------------------------------------------------------------- 解析 / 项目
def test_parse_peak_text_forms():
    peaks, errors = parse_peak_text(
        "# comment\n"
        "rrt,uv_pct,mz,charge,intensity,rt\n"
        "1.000,100,769.3993,1,1250000,5.32\n"
        "0.850,12.4,682.3673,1,155000,5.10\n")
    assert not errors, errors
    assert len(peaks) == 2
    assert peaks[0].rrt == 1.0 and peaks[0].charge == 1
    plain, errs2 = parse_peak_text("385.2033,2\n216.1343\n")
    assert not errs2, errs2
    assert len(plain) == 2
    assert plain[0].charge == 2 and plain[0].rrt is None
    assert plain[1].charge is None
    blank, errs3 = parse_peak_text(
        "rrt,uv_pct,mz,charge,intensity,rt\n"
        ",,769.3993,1,,\n")
    assert not errs3, errs3
    assert len(blank) == 1 and blank[0].rrt is None and blank[0].charge == 1
    bad, errs = parse_peak_text("abc,def\n1,2,3")
    assert not bad and len(errs) == 2, (bad, errs)


def test_write_project_template():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "S05"
        write_project_template(p, sample="S05", sequence=SEQ7,
                               fio_cycle=5, capped_cycles="2,4")
        assert (p / "project.ini").is_file()
        assert (p / "peaks.csv").is_file()
        project, peaks, errors = load_project(p)
        assert not errors and not peaks
        assert project.sample == "S05" and project.fio_cycle == 5
        assert project.sequence == SEQ7


def test_project_runner_and_export():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "project.ini").write_text(
            TEMPLATE_INI.read_text(encoding="utf-8"), encoding="utf-8")
        (p / "peaks.csv").write_text(
            EXAMPLE_PEAKS.read_text(encoding="utf-8"), encoding="utf-8")
        project, peaks, errors = load_project(p)
        assert not errors, errors
        assert len(peaks) == 9
        result = run_project(p)
        assert len(result.matches) == 9
        out = p / "out.csv"
        export_matches_csv(result.matches, out, sample="S05", fio_cycle=5)
        with out.open(encoding="utf-8-sig", newline="") as f:
            rows = list(csv.DictReader(f))
        assert len(rows) == 9
        assert rows[0]["sample"] == "S05"
        assert rows[0]["z"] == "1"


# ---------------------------------------------------------------- 边界
def test_boundaries():
    for bad_cycle in (0, 8, -1):
        try:
            build_library(SEQ7, bad_cycle)
        except ValueError:
            pass
        else:
            raise AssertionError(f"fio_cycle={bad_cycle} 应报错")
    for fn, args in [
        (build_library, ("", 1)),
        (match_peaks, (None, [])),
    ]:
        try:
            fn(*args, tolerance_da=0) if fn is match_peaks else fn(*args)
        except (ValueError, TypeError):
            pass
        else:
            raise AssertionError(f"{fn.__name__}{args} 应报错")
    lib = build_library(SEQ7, 5)
    for kwargs in ({"tolerance_da": 0}, {"charges": (0,)},
                   {"charge_mode": "bad"}, {"adducts": ("X",)}):
        try:
            match_peaks(lib, [], **kwargs)
        except ValueError:
            pass
        else:
            raise AssertionError(f"match_peaks({kwargs}) 应报错")
    try:
        build_library(SEQ7, 5, truncation_forms="xyz")
    except ValueError:
        pass
    else:
        raise AssertionError("未知截短形式应报错")
    # 超限参数应被 clamp 而不是崩
    build_library(SEQ7, 5, max_deletions=6, endo_max=5)


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items())
             if k.startswith("test_") and callable(v)]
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
