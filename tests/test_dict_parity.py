"""数据层 (v8.0): CSV 唯一真源 + schema 校验.

运行: python tests/test_dict_parity.py
或:   pytest tests/test_dict_parity.py -v

v8.0 起不再有 inline 回退:
- 缺少 data/*.csv → DataLayerError
- header / schema_version 不符 → DataLayerError
"""
import importlib
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"

if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _reload():
    """重置并重新加载 tof 包 (CSV 数据层).

    这里故意重导模块, 因为要测 import 期行为 (缺 CSV / schema).
    注意: 重导会产生新的 module 对象; 其它测试不要持有顶层 tof 引用并期望
    它是"当前"模块 —— 与可变全局状态交互时在测试函数内 import.
    """
    for mod_name in [m for m in sys.modules if m == "tof" or m.startswith("tof.")]:
        del sys.modules[mod_name]
    return importlib.import_module("tof")


def test_default_loads_data():
    """默认应从 data/*.csv 加载."""
    m = _reload()
    assert m._DATA_LAYER_SOURCE.startswith("csv"), \
        f"expected CSV load, got {m._DATA_LAYER_SOURCE}"
    assert "amino_acids.csv" in m._DATA_LAYER_SOURCE


def test_csv_data_shape():
    """CSV 数据应当完整: 20 标准 + 19 非标 + 22 1-letter + 133 修饰 + 13 类别."""
    m = _reload()
    assert len(m.AMINO_ACID_RESIDUE) == 20
    assert len(m.NONSTD_RESIDUE) == 19
    assert len(m.AA_1TO3) == 22
    assert len(m.ALL_MODIFICATIONS) == 133
    assert len(m.MODIFICATIONS) == 13


def test_schema_headers_and_version():
    """真实 CSV 的 header / schema_version 应通过校验."""
    from tof import data
    aa = data._resolve_data_path("amino_acids.csv")
    mods = data._resolve_data_path("modifications.csv")
    assert aa and mods
    data._validate_header(aa, data.AMINO_HEADER, "amino_acids.csv")
    data._validate_header(mods, data.MOD_HEADER, "modifications.csv")
    data._validate_schema_version(mods)


def test_missing_csv_raises():
    """缺少 amino_acids.csv → DataLayerError (不再回落 inline)."""
    from tof import data
    orig = data._resolve_data_path

    def fake(name):
        if name == "amino_acids.csv":
            return None
        return orig(name)

    data._resolve_data_path = fake
    try:
        try:
            data._init_data_layer()
        except data.DataLayerError:
            pass
        else:
            raise AssertionError("缺少 CSV 应抛 DataLayerError")
    finally:
        data._resolve_data_path = orig
        data._init_data_layer()  # 恢复


def test_bad_header_raises():
    """header 列名不符 → DataLayerError."""
    from tof import data
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "bad.csv"
        p.write_text("wrong,header\nA,B\n", encoding="utf-8")
        try:
            data._validate_header(p, data.AMINO_HEADER, "bad.csv")
        except data.DataLayerError:
            return
        raise AssertionError("bad header 应抛 DataLayerError")


def test_bad_schema_version_raises():
    """schema_version 不是 2 → DataLayerError."""
    from tof import data
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "bad.csv"
        p.write_text("# TOF modifications table — schema_version=1\n", encoding="utf-8")
        try:
            data._validate_schema_version(p)
        except data.DataLayerError:
            return
        raise AssertionError("schema_version=1 应抛 DataLayerError")


def test_sequence_mass_unchanged():
    """sequence_mass() 与文档预期一致."""
    m = _reload()
    seq, mass = m.sequence_mass("AWLG")
    assert seq == "AlaTrpLeuGly"
    assert abs(mass - 445.2326) < 1e-3

    seq, mass = m.sequence_mass("AlaTrpLeuGly")
    assert abs(mass - 445.2326) < 1e-3

    seq, mass = m.sequence_mass("AUYG")
    assert seq == "AlaSecTyrGly"
    assert abs(mass - 460.0862) < 5e-4


def test_complex_sequence_unchanged():
    """复杂序列解析应当不受数据层影响."""
    m = _reload()
    cs = m.parse_complex_sequence("H-Gly-Aib-Lys(AEEA-AEEA-gGlu-C20)-NH2")
    assert cs.n_term == "自由氨基 (H-)"
    assert cs.c_term == "C-端酰胺 (-NH2)"
    assert cs.main_chain == ["Gly", "Aib", "Lys"]
    assert 2 in cs.side_chains
    assert cs.side_chains[2] == ["AEEA", "AEEA", "gGlu", "C20"]
    assert cs.total_mass > 0


if __name__ == "__main__":
    tests = [
        test_default_loads_data,
        test_csv_data_shape,
        test_schema_headers_and_version,
        test_missing_csv_raises,
        test_bad_header_raises,
        test_bad_schema_version_raises,
        test_sequence_mass_unchanged,
        test_complex_sequence_unchanged,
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
