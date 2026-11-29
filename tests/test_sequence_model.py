"""Phase 3: SequenceModel 统一解析测试.

覆盖:
1. 1-letter / 3-letter / 单残基 / 4-letter 残基。
2. 复杂序列 (N/C 端、侧链、保护基)。
3. analyze / SPPS / input_resolver 共用同一质量。
4. 错误输入。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from tof.input_resolver import resolve_sequence_or_mass  # noqa: E402
from tof.model.sequence import parse_sequence  # noqa: E402
from tof.spps import parse_spps, spps_cycles  # noqa: E402


def test_one_letter_equals_three_letter():
    a = parse_sequence("GAG")
    b = parse_sequence("GlyAlaGly")
    assert a.main_chain == b.main_chain == ("Gly", "Ala", "Gly")
    assert a.total_mass == b.total_mass
    assert a.normalized == b.normalized == "GlyAlaGly"


def test_single_residue_and_four_letter():
    assert parse_sequence("K").main_chain == ("Lys",)
    assert parse_sequence("Lys").main_chain == ("Lys",)
    assert parse_sequence("H-AEEA-OH").main_chain == ("AEEA",)


def test_complex_1letter_is_supported():
    """H-AWLG-OH 现在与 H-Ala-Trp-Leu-Gly-OH 等价."""
    a = parse_sequence("H-AWLG-OH")
    b = parse_sequence("H-Ala-Trp-Leu-Gly-OH")
    assert a.main_chain == b.main_chain
    assert a.total_mass == b.total_mass


def test_simple_with_c_term_suffix():
    m = parse_sequence("GFLK-NH2")
    assert m.main_chain == ("Gly", "Phe", "Leu", "Lys")
    assert m.c_term_token == "-NH2"
    assert m.c_term_correction < 0


def test_complex_protection_context():
    m = parse_sequence("Fmoc-Lys(ivDde)-Gly-OH")
    assert m.is_complex
    assert m.n_term_token == "Fmoc-"
    assert m.side_protection[0] == (("ivDde", 206.13076),)
    assert m.prot_scope["ivDde 丢失"] == ("Lys",)
    assert m.normalized == "Fmoc-Lys(ivDde)-Gly-OH"


def test_three_pages_same_mass():
    seq = "H-Ala-Lys-Cys-OH"
    model = parse_sequence(seq)
    resolved = resolve_sequence_or_mass(seq)
    spps = parse_spps(seq)
    spps_res = spps_cycles(seq)
    assert resolved.mass == model.total_mass
    assert spps.main_chain == model.main_chain
    assert spps_res.final_mass_bare == model.total_mass


def test_invalid_inputs():
    for raw in ("", "bad", "445.0", "H-Gly-Phe-Leu-Lys-HN2"):
        try:
            parse_sequence(raw)
        except ValueError:
            continue
        raise AssertionError(f"{raw!r} 应抛 ValueError")


def test_resolver_still_accepts_mass():
    r = resolve_sequence_or_mass("445.0")
    assert (r.mass, r.sequence) == (445.0, "")
    assert r.model is None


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
