"""v4.7 新功能测试: multi_loss 模式 (多 AA 缺失 + 多修饰组合)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import tof
from tof import (
    AMINO_ACID_RESIDUE,
    NONSTD_RESIDUE,
    ALL_MODIFICATIONS,
    _gen_combo_multi_loss,
    analyze,
)
from tof.analyze import _sequence_aa_counts, _sequence_ordered_components


def test_truncation_basic_match():
    """GAG N 端连续 2 个 (Gly+Ala) 应命中, 偏差 0."""
    gly = AMINO_ACID_RESIDUE["Gly"]
    ala = AMINO_ACID_RESIDUE["Ala"]
    delta_m = -(gly + ala)
    out = _gen_combo_multi_loss(
        delta_m=delta_m, eff_tol=0.05,
        loss_count=2, loss_mode="truncation",
        mod_count=0,
        seq_aa_counts=_sequence_aa_counts("GAG"),
        seq_aa_set=tof._sequence_aa_set("GAG"),
        seq_ordered=_sequence_ordered_components("GAG"),
    )
    assert len(out) == 2  # N 端 Gly+Ala + C 端 Ala+Gly
    for c in out:
        assert c.matched is True
        assert abs(c.deviation) <= 0.001
    # 名字里应该都含 Gly 和 Ala
    assert all("Gly" in c.name and "Ala" in c.name for c in out)


def test_subset_combo_2_of_3():
    """GAG: subset 选 2 个不同 AA → C(2,2)=1 (因为主链只有 Gly+Ala)."""
    gly = AMINO_ACID_RESIDUE["Gly"]
    ala = AMINO_ACID_RESIDUE["Ala"]
    delta_m = -(gly + ala)
    out = _gen_combo_multi_loss(
        delta_m=delta_m, eff_tol=0.05,
        loss_count=2, loss_mode="subset",
        mod_count=0,
        seq_aa_counts=_sequence_aa_counts("GAG"),
        seq_aa_set=tof._sequence_aa_set("GAG"),
    )
    assert len(out) == 1
    assert "Gly" in out[0].name
    assert "Ala" in out[0].name


def test_truncation_with_one_mod():
    """loss + 1 修饰同时命中. 用非特异修饰 (Ac, applies_to 空) 避开 seq 过滤."""
    gly = AMINO_ACID_RESIDUE["Gly"]
    ala = AMINO_ACID_RESIDUE["Ala"]
    # Ac (Acetylation) applies_to 空 → 不受 seq_aa_set 过滤
    mod_mass = ALL_MODIFICATIONS["Ac (Acetylation)"][0]
    delta_m = -(gly + ala) + mod_mass
    out = _gen_combo_multi_loss(
        delta_m=delta_m, eff_tol=0.05,
        loss_count=2, loss_mode="truncation",
        mod_count=1,
        seq_aa_counts=_sequence_aa_counts("GAG"),
        seq_aa_set=tof._sequence_aa_set("GAG"),
        seq_ordered=_sequence_ordered_components("GAG"),
    )
    assert len(out) >= 1
    # 至少一条命中且 name 含修饰名
    assert any("Ac (Acetylation)" in c.name for c in out)


def test_loss_count_clamped_to_6():
    """loss_count=99 → analyze() 自动 clamp 到 6, 不崩."""
    # 长 20 肽 + subset + loss=99 → clamp 到 6 → C(20,6)=38760
    seq = "GAGAGAGAGAGAGAGAGAGAG"  # 20 残基
    r = analyze(
        theoretical_mass=2000.0, observed_mz=2001.0,
        charge=1, tolerance_da=0.05,
        sequence=seq,
        combo_mode="multi_loss",
        loss_count=99, loss_mode="subset", mod_count=0,
    )
    ml = [c for c in r.candidates if "多缺失" in c.category]
    # subset mode + K=6 + 20 残基 = C(20,6)=38760 但大量偏差超容差 → 实际命中数应该适中
    assert len(r.candidates) > 0  # 程序不崩即通过


def test_analyze_multi_loss_combo_mode():
    """集成: combo_mode='multi_loss' + 参数应产出多缺失候选."""
    # 序列 GAG, 丢 N 端 Gly+Ala (-128.0586), z=1, m/z = (theo - loss) + H+
    theo = (AMINO_ACID_RESIDUE["Gly"] + AMINO_ACID_RESIDUE["Ala"]
            + AMINO_ACID_RESIDUE["Gly"] + 18.01056)
    loss_mass = AMINO_ACID_RESIDUE["Gly"] + AMINO_ACID_RESIDUE["Ala"]
    mz = (theo - loss_mass) + 1.00728
    r = analyze(
        theoretical_mass=theo, observed_mz=mz, charge=1,
        tolerance_da=0.05, sequence="GAG",
        combo_mode="multi_loss",
        loss_count=2, loss_mode="truncation", mod_count=0,
    )
    ml = [c for c in r.candidates if "多缺失" in c.category]
    assert len(ml) >= 1
    assert all(c.matched for c in ml)


def test_analyze_multi_loss_defaults():
    """只传 combo_mode='multi_loss', 其余默认 (loss=2/truncation/mod=0)."""
    theo = (AMINO_ACID_RESIDUE["Gly"] + AMINO_ACID_RESIDUE["Ala"]
            + AMINO_ACID_RESIDUE["Gly"] + 18.01056)
    loss_mass = AMINO_ACID_RESIDUE["Gly"] + AMINO_ACID_RESIDUE["Ala"]
    mz = (theo - loss_mass) + 1.00728
    r = analyze(
        theoretical_mass=theo, observed_mz=mz, charge=1,
        tolerance_da=0.05, sequence="GAG",
        combo_mode="multi_loss",
        # 不传 loss_count / loss_mode / mod_count
    )
    ml = [c for c in r.candidates if "多缺失" in c.category]
    assert len(ml) >= 1


def test_invalid_loss_mode_raises():
    """非法 loss_mode 应抛 ValueError."""
    try:
        analyze(
            theoretical_mass=200.0, observed_mz=201.0,
            charge=1, combo_mode="multi_loss",
            loss_mode="bogus",
        )
    except ValueError as e:
        assert "loss_mode" in str(e)
    else:
        raise AssertionError("应抛 ValueError")


def test_nonstd_residue_in_seq_usable():
    """非标 AA 出现在序列里, subset 模式应能识别."""
    # Cit (citrulline) 残基 157.08516
    # 序列 CitAla: 丢 Cit+Ala
    cit = NONSTD_RESIDUE["Cit"]
    ala = AMINO_ACID_RESIDUE["Ala"]
    delta_m = -(cit + ala)
    out = _gen_combo_multi_loss(
        delta_m=delta_m, eff_tol=0.05,
        loss_count=2, loss_mode="subset",
        mod_count=0,
        seq_aa_counts=_sequence_aa_counts("CitAla"),
        seq_aa_set=tof._sequence_aa_set("CitAla"),
    )
    assert len(out) >= 1
    assert any("Cit" in c.name and "Ala" in c.name for c in out)


def test_ordered_components_extracts_main_chain():
    """_sequence_ordered_components 应按位置返回主链 AA."""
    comps = _sequence_ordered_components("GAG")
    assert comps == ("Gly", "Ala", "Gly")


def test_estimate_seq_len_helper():
    """_estimate_seq_len 估算: 1-letter/3-letter/分子量/复杂序列."""
    from tof.gui import App
    # 1-letter
    assert App._estimate_seq_len("GAG") == 3
    # 3-letter (粗除 3)
    assert App._estimate_seq_len("GlyAlaGly") == 3
    # 分子量 fallback 10
    assert App._estimate_seq_len("500.0") == 10
    # 空 fallback 10
    assert App._estimate_seq_len("") == 10


if __name__ == "__main__":
    tests = [test_truncation_basic_match, test_subset_combo_2_of_3,
             test_truncation_with_one_mod, test_loss_count_clamped_to_6,
             test_analyze_multi_loss_combo_mode, test_analyze_multi_loss_defaults,
             test_invalid_loss_mode_raises, test_nonstd_residue_in_seq_usable,
             test_ordered_components_extracts_main_chain, test_estimate_seq_len_helper]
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
