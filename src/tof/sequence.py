"""序列 ↔ 分子量: 标准化 / 求质量 / m/z 预测 / 反推中性质量.

公共 API: ``sequence_mass``, ``predict_mz``, ``compute_neutral_mass``,
``build_peptide_dict``, ``_get_full_aa_dict``, ``_normalize_sequence``.
"""
from __future__ import annotations

import itertools
from typing import Dict, List, Optional, Tuple

from .constants import PROTON_MASS, WATER_MASS
from .residues import AA_1TO3, AMINO_ACID_RESIDUE, NONSTD_RESIDUE


def _get_full_aa_dict() -> Dict[str, float]:
    """合并标准 (20) + 非标 (9) 氨基酸, 共 29 个 (3-letter 键)."""
    full = dict(AMINO_ACID_RESIDUE)
    full.update(NONSTD_RESIDUE)
    return full


def build_peptide_dict(n: int,
                       aa_dict: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    """构建 n 肽组合字典 (可重复组合, 无序).

    字典键示例: 'GlyGly' (2 肽), 'AlaGlyTrp' (3 肽).
    同质量的不同排列只存一条 (因 MS 只关心残基组成).
    """
    if aa_dict is None:
        aa_dict = _get_full_aa_dict()
    keys = list(aa_dict.keys())
    db: Dict[str, float] = {}
    for combo in itertools.combinations_with_replacement(keys, n):
        name = ''.join(combo)
        mass = sum(aa_dict[aa] for aa in combo)
        db[name] = round(mass, 4)
    return db


def _normalize_sequence(sequence: str) -> str:
    """序列标准化为 3-letter 格式.

    支持 3-letter ('AlaTrpLeuGly') 和 1-letter ('AWLG'). 解析顺序先 3-letter 再 1-letter.
    """
    seq = sequence.strip().replace(' ', '').replace('\n', '').replace('\t', '')
    if not seq:
        return ""

    full_dict = _get_full_aa_dict()

    if len(seq) % 3 == 0:
        parts3 = [seq[i:i + 3] for i in range(0, len(seq), 3)]
        if all(p in full_dict for p in parts3):
            return ''.join(parts3)

    seq_upper = seq.upper()
    if len(seq_upper) >= 1 and all(c in AA_1TO3 for c in seq_upper):
        return ''.join(AA_1TO3[c] for c in seq_upper)

    return seq  # 兜底: 原样返回, 后续 sequence_mass 报未知氨基酸


def sequence_mass(sequence: str) -> Tuple[str, float]:
    """从序列计算分子量.

    Returns:
        (归一化 3-letter 序列, 分子量 Da).
    Raises:
        ValueError: 含未知氨基酸.
    """
    seq = _normalize_sequence(sequence)
    if not seq:
        raise ValueError("序列为空")

    full_dict = _get_full_aa_dict()
    residue_sum = 0.0
    i = 0
    while i < len(seq):
        aa = seq[i:i + 3]
        if aa in full_dict:
            residue_sum += full_dict[aa]
            i += 3
        elif aa in AA_1TO3:
            residue_sum += full_dict[AA_1TO3[aa]]
            i += 1
        else:
            raise ValueError(f"未知氨基酸: '{aa}' (位置 {i // 3 + 1})")

    return seq, round(residue_sum + WATER_MASS, 4)


def predict_mz(neutral_mass: float,
               max_charge: int = 3,
               adduct: str = 'H') -> List[Tuple[int, float]]:
    """预测不同电荷态的 m/z.

    Args:
        neutral_mass: 中性分子质量 (Da).
        max_charge: 最大电荷数 (1..max_charge).
        adduct: 加合物 ('H' / 'Na' / 'K' / 'NH4').
    """
    adduct_mass = {'H': PROTON_MASS, 'Na': 22.9898,
                   'K': 38.9637, 'NH4': 18.0338}
    if adduct not in adduct_mass:
        raise ValueError(f"不支持的加合物: {adduct}")
    a = adduct_mass[adduct]
    return [(z, round((neutral_mass + z * a) / z, 4))
            for z in range(1, max_charge + 1)]


def compute_neutral_mass(mz: float, charge: int) -> float:
    """从 m/z 反推中性质量. 公式 M = |z|*mz - z*m_proton, 对正/负电荷均正确."""
    z = int(charge)
    if z == 0:
        raise ValueError("电荷数不能为 0")
    return round(abs(z) * float(mz) - z * PROTON_MASS, 4)