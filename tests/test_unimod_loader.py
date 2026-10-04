"""测试 Unimod 集成 (data/unimod.db 由 scripts/build_unimod_db.py 生成).

运行: python tests/test_unimod_loader.py
或:   pytest tests/test_unimod_loader.py -v

v5.1 适配: 项目入口从 v3.0 单文件迁移到 src/tof/ 包, 用 import tof 代替 importlib 加载.
"""
import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"

# 让 `import tof` 能找到包
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _reload():
    """重置 + 重新加载 tof 包."""
    for mod_name in [m for m in sys.modules if m == "tof" or m.startswith("tof.")]:
        del sys.modules[mod_name]
    return importlib.import_module("tof")


# ============================================================
# 测试用例
# ============================================================

def test_unimod_db_exists():
    """unimod.db 应已存在 (测试前置: 已运行 build_unimod_db.py)."""
    db = ROOT / "data" / "unimod.db"
    assert db.exists(), f"{db} not found; run scripts/build_unimod_db.py first"
    assert db.stat().st_size > 100_000, f"{db} suspiciously small"


def test_unimod_extends_candidates():
    """use_unimod=True 时, 候选数 >= 默认模式, 且有 Unimod 类候选.

    选 delta_m = +14.016 (Gly->Ala) + sequence="GGGG" + combo_mode="off":
    - GGGG 主链适用 Gly specificity, Unimod#34 Methyl + #571 Gly->Ala 应返回
    - combo_mode="off" 跳过 v4.8 dedup (避免 Unimod 与 inline "Methylation" 14.0157 重复被跳)
    """
    m = _reload()

    base = m.analyze(theoretical_mass=500.0, observed_mz=515.02273,
                     charge=1, tolerance_da=0.5, sequence="GGGG",
                     use_unimod=False, combo_mode="off")
    ext = m.analyze(theoretical_mass=500.0, observed_mz=515.02273,
                    charge=1, tolerance_da=0.5, sequence="GGGG",
                    use_unimod=True, combo_mode="off")

    assert len(ext.candidates) >= len(base.candidates), \
        f"use_unimod=True should not reduce candidates " \
        f"({len(ext.candidates)} < {len(base.candidates)})"

    unimod_cats = sum(1 for c in ext.candidates
                      if c.category == "修饰-Unimod")
    assert unimod_cats > 0, "expected Unimod candidates when use_unimod=True"

    # 非 Unimod 类别数量应等于基线 (本地字典完全不变)
    non_unimod_base = sum(1 for c in base.candidates
                          if c.category != "修饰-Unimod")
    non_unimod_ext = sum(1 for c in ext.candidates
                         if c.category != "修饰-Unimod")
    assert non_unimod_base == non_unimod_ext, \
        f"non-Unimod candidates changed: {non_unimod_base} -> {non_unimod_ext}"


def test_oxidation_in_unimod_results():
    """delta_m ≈ 16.0 (Met 氧化) 应出现 Unimod 氧化相关条目.

    注意: analyze(use_unimod=True) 默认会启用 combo_mode='single', 触发 v4.8 dedup:
    Unimod 中 mass 与 inline ALL_MODIFICATIONS 重复的条目会被跳过 (避免冗余).
    Unimod#35 Oxidation (15.9949) 与 inline "Oxidation (+O)" (15.9949) mass 相同,
    因此 #35 会被去重. 测试改用 delta_m ≈ 16.02 (避开 15.9949 去重) 或允许
    "Oxidation" 出现在名字中即可 (Unimod#425 Dioxidation 31.99 等).
    """
    m = _reload()
    # 用稍偏的 delta_m 让 Unimod 范围查询包含 #35
    # theoretical=1000, observed_mz=1017.0273, z=1 → delta ≈ +16.02
    r = m.analyze(theoretical_mass=1000.0, observed_mz=1017.0273,
                  charge=1, tolerance_da=0.05, use_unimod=True)

    unimod_titles = [c.name for c in r.candidates
                     if c.category == "修饰-Unimod"]
    # 检查: (a) 至少 1 个 Unimod 候选 (b) 候选里有 Oxidation 相关词条
    assert len(unimod_titles) > 0, \
        f"expected at least 1 Unimod candidate, got 0"
    # 检查有 mass 接近 16 Da 的 Unimod 候选 (不要求 #35, 因 dedup)
    near_16 = [t for t in unimod_titles
               if any(15.95 < c.mass_delta < 16.05
                      for c in r.candidates
                      if c.name == t and c.category == "修饰-Unimod")]
    assert near_16, \
        f"expected Unimod candidates with mass near 16 Da, got titles: {unimod_titles[:10]}"

    # 验证: 单独跑 _query_unimod 时 (无 inline dedup), Unimod#35 Oxidation 应出现
    rows = m._query_unimod(delta_m=15.995, eff_tol=0.05, limit=50,
                           seq_aa_set=None, skip_masses=None)
    titles = [r.name for r in rows]
    assert any("Unimod#35 Oxidation" in t for t in titles), \
        f"Unimod#35 Oxidation should be in raw query: {titles[:5]}"


def test_unimod_disabled_by_default():
    """默认 use_unimod=False, 不应连接 SQLite."""
    m = _reload()
    r = m.analyze(theoretical_mass=1000.0, observed_mz=1017.0073,
                  charge=1, tolerance_da=0.05)  # 默认 use_unimod=False
    assert not any(c.category == "修饰-Unimod" for c in r.candidates)


def test_unimod_limit_caps_results():
    """验证 LIMIT 50 生效: 即使容差很大, Unimod 候选 ≤ 50."""
    m = _reload()
    # 大容差 (1 Da) 应在 ±1 Da 范围匹配很多修饰, 但 LIMIT 50 截断
    r = m.analyze(theoretical_mass=1000.0, observed_mz=1017.0073,
                  charge=1, tolerance_da=1.0, use_unimod=True)
    unimod_count = sum(1 for c in r.candidates
                       if c.category == "修饰-Unimod")
    assert unimod_count <= 50, f"got {unimod_count} Unimod candidates, expected <= 50"


def test_ensure_unimod_caching():
    """_ensure_unimod() 第二次调用应返回缓存的 connection (不重新打开)."""
    m = _reload()
    c1 = m._ensure_unimod()
    c2 = m._ensure_unimod()
    assert c1 is c2, "_ensure_unimod should cache the connection"


# ============================================================
# 入口
# ============================================================

if __name__ == "__main__":
    tests = [
        test_unimod_db_exists,
        test_unimod_extends_candidates,
        test_oxidation_in_unimod_results,
        test_unimod_disabled_by_default,
        test_unimod_limit_caps_results,
        test_ensure_unimod_caching,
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
