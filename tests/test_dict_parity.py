"""测试数据层 (CSV vs inline) 等价性 + 回退行为.

运行: python tests/test_dict_parity.py
或:   pytest tests/test_dict_parity.py -v

v5.1 适配: 项目入口从 v3.0 单文件迁移到 src/tof/ 包, 数据层从 JSON 改为 CSV.
- 默认从 data/amino_acids.csv + data/modifications.csv 加载
- TOF_DATA_FORCE_INLINE=1 强制走 inline (src/tof/residues.py + modifications.py)
- 残基数: 20 标准 + 19 非标 = 39 (v4.6 加 10 个非标: Hyp/Cit/Hyl/Nle/Nva/Sar/Bla/Dab/Dap/Phg)
- 修饰数: 63 (v5.1 +20)
"""
import importlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"

# 让 `import tof` 能找到包
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _reload(env_var_value=None):
    """重置 + 设置环境变量 + 重新加载 tof 包.

    关键: data 层在 src.tof.data._init_data_layer() 里 import 时就跑过一次,
    改 TOF_DATA_FORCE_INLINE 之后必须 del sys.modules['tof'] 才能让
    新的环境变量生效 (否则会复用缓存).
    """
    for mod_name in [m for m in sys.modules if m == "tof" or m.startswith("tof.")]:
        del sys.modules[mod_name]
    if env_var_value is not None:
        os.environ["TOF_DATA_FORCE_INLINE"] = env_var_value
    elif "TOF_DATA_FORCE_INLINE" in os.environ:
        del os.environ["TOF_DATA_FORCE_INLINE"]
    return importlib.import_module("tof")


# ============================================================
# 测试用例
# ============================================================

def test_default_loads_data():
    """默认 (无环境变量) 应从外部 data/*.csv 加载."""
    m = _reload()
    assert m._DATA_LAYER_SOURCE.startswith("csv"), \
        f"expected CSV load, got {m._DATA_LAYER_SOURCE}"
    assert "amino_acids.csv" in m._DATA_LAYER_SOURCE, \
        f"expected amino_acids.csv in source, got {m._DATA_LAYER_SOURCE}"


def test_force_inline_works():
    """TOF_DATA_FORCE_INLINE=1 应强制用 inline."""
    m = _reload("1")
    assert m._DATA_LAYER_SOURCE == "inline (forced)", \
        f"got {m._DATA_LAYER_SOURCE}"
    assert m.AMINO_ACID_RESIDUE["Ala"] == 71.03713
    assert m.NONSTD_RESIDUE["Sec"] == 150.95365


def test_csv_data_shape():
    """CSV 数据应当完整: 20 标准 + 19 非标 + 22 1-letter + 69 修饰 + 11 类别.

    v3.0 → v5.2 数量变化:
      NONSTD_RESIDUE: 9 → 19 (v4.6 加 10 个非标)
      ALL_MODIFICATIONS: 38 → 63 (v5.1 加 20 条 + 4 个新类别) → 69 (v5.2 加 6 条: 二甲胺/Arg→Orn/Cys β-elim/Tyr(Me)/Bn/TFA 共价)
      MODIFICATIONS 类别: 7 → 11 (缩合剂封端/磷酸/糖化/烷化 4 个新类)
    """
    m = _reload()
    assert len(m.AMINO_ACID_RESIDUE) == 20, \
        f"expected 20 standard, got {len(m.AMINO_ACID_RESIDUE)}"
    assert len(m.NONSTD_RESIDUE) == 19, \
        f"expected 19 nonstandard, got {len(m.NONSTD_RESIDUE)}"
    assert len(m.AA_1TO3) == 22, \
        f"expected 22 1-letter codes, got {len(m.AA_1TO3)}"
    assert len(m.ALL_MODIFICATIONS) == 69, \
        f"expected 69 mods, got {len(m.ALL_MODIFICATIONS)}"
    assert len(m.MODIFICATIONS) == 11, \
        f"expected 11 categories, got {len(m.MODIFICATIONS)}"


def test_csv_vs_inline_parity():
    """CSV 模式与 inline 模式下, analyze() 输出的 inline 候选子集应当相等.

    设计: v5.1 起, inline (src/tof/modifications.py) 只作 fallback, 故意保留为旧版.
    CSV (data/modifications.csv) 是最新版 (v5.1 = 63 修饰, inline = 43 修饰).
    所以 inline 候选 ⊆ CSV 候选. 同时所有 inline 候选在 CSV 模式下的 mass/matched
    应当完全一致 (除非 inline 与 CSV 同名条目 mass 漂移).

    性能: 纯分子量 analyze 会展开 24 万候选 (~2s). 故只用 1 个有 sequence 的小 case
    (GAG 三肽, ~40 候选).
    """
    m_inline = _reload("1")
    m_csv = _reload()  # 默认 CSV

    # GAG 三残基: 2*Gly + Ala + H2O = 203.09206
    # +Ac: delta_m ≈ 42.01 Da (mass 246.11024 - 203.09206 - 1.00728 = 42.0109, ✓)
    th_m, ob_mz, z, tol, seq = 203.09206, 246.11024, 1, 0.05, "GAG"

    r_in = m_inline.analyze(th_m, ob_mz, z, tol, sequence=seq)
    r_cs = m_csv.analyze(th_m, ob_mz, z, tol, sequence=seq)

    # CSV 应该 >= inline
    assert len(r_cs.candidates) >= len(r_in.candidates), \
        f"CSV should have >= inline candidates: " \
        f"csv={len(r_cs.candidates)}, inline={len(r_in.candidates)}"

    # inline 的每个 (mass_delta, category, matched) 三元组都应能在 CSV 模式找到
    in_keys = sorted((round(c.mass_delta, 4), c.category, c.matched)
                     for c in r_in.candidates)
    cs_keys = sorted((round(c.mass_delta, 4), c.category, c.matched)
                     for c in r_cs.candidates)
    in_multiset = {k: in_keys.count(k) for k in set(in_keys)}
    cs_multiset = {k: cs_keys.count(k) for k in set(cs_keys)}
    for key, in_count in in_multiset.items():
        cs_count = cs_multiset.get(key, 0)
        assert cs_count >= in_count, \
            f"inline key {key} appears {in_count} times but CSV only {cs_count} times"

    # inline 模式下没出现的修饰, CSV 模式应有 (v5.1 +20)
    csv_only_names = {c.name for c in r_cs.candidates} - {c.name for c in r_in.candidates}
    assert len(csv_only_names) > 0, "CSV 应该比 inline 多至少 1 个新修饰"


def test_sequence_mass_unchanged():
    """sequence_mass() 在 CSV 模式下应当与文档预期一致."""
    m = _reload()

    # AWLG: Ala(71.0371) + Trp(186.0793) + Leu(113.0841) + Gly(57.0215) + H2O(18.0106)
    # = 445.2326
    seq, mass = m.sequence_mass("AWLG")
    assert seq == "AlaTrpLeuGly"
    assert abs(mass - 445.2326) < 1e-3, f"got {mass}"

    # 3-letter 输入
    seq, mass = m.sequence_mass("AlaTrpLeuGly")
    assert abs(mass - 445.2326) < 1e-3

    # 非标: U→Sec
    seq, mass = m.sequence_mass("AUYG")
    assert seq == "AlaSecTyrGly"
    # 71.0371 + 150.9536 + 163.0633 + 57.0215 + 18.0106 = 460.0861
    # v5.1 实测 460.0862 (1e-4 差异, NIST 5 位精度可接受)
    assert abs(mass - 460.0862) < 5e-4, f"got {mass}"


def test_complex_sequence_unchanged():
    """复杂序列解析应当不受数据层影响."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Gly-Aib-Lys(AEEA-AEEA-gGlu-C20)-NH2")
    assert cs.n_term == "自由氨基 (H-)"
    assert cs.c_term == "C-端酰胺 (-NH2)"
    assert cs.main_chain == ["Tyr", "Aib", "Lys"]
    assert 2 in cs.side_chains and cs.side_chains[2] == ["AEEA", "AEEA", "gGlu", "C20"]
    assert cs.total_mass > 0


def test_fallback_no_data_dir():
    """当 data/ 找不到时 (TOF_DATA_FORCE_INLINE=1), 应回落到 inline 不报错."""
    m = _reload("1")
    r = m.analyze(1500.0, 751.5158, 2, 0.05)
    assert r.candidates  # 非空
    assert r.matched_count >= 0


def test_peptide_dbs_built_from_loaded_data():
    """PEPTIDE_DBS 应基于加载后的残基字典构建.

    v5.1: 20 + 19 = 39 AA, 2-肽组合数 = C(40, 2) = 780
           3-肽组合数 (有重复位置) = C(41, 3) = 10660
           4-肽组合数 = C(42, 4) = 111930
    (PEPTIDE_DBS 用 multiset combinations, 公式 C(n+k-1, k))
    """
    m = _reload()
    assert len(m.PEPTIDE_DBS[2]) == 780, f"got {len(m.PEPTIDE_DBS[2])}"
    assert len(m.PEPTIDE_DBS[3]) == 10660, f"got {len(m.PEPTIDE_DBS[3])}"
    assert len(m.PEPTIDE_DBS[4]) == 111930, f"got {len(m.PEPTIDE_DBS[4])}"


# ============================================================
# 入口 (允许作为脚本直接运行, 无需 pytest)
# ============================================================

if __name__ == "__main__":
    tests = [
        test_default_loads_data,
        test_force_inline_works,
        test_csv_data_shape,
        test_csv_vs_inline_parity,
        test_sequence_mass_unchanged,
        test_complex_sequence_unchanged,
        test_fallback_no_data_dir,
        test_peptide_dbs_built_from_loaded_data,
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
