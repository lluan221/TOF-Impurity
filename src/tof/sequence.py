"""序列 ↔ 分子量: 标准化 / 求质量 / m/z 预测 / 反推中性质量.

公共 API: ``sequence_mass``, ``predict_mz``, ``compute_neutral_mass``,
``_get_full_aa_dict``, ``_normalize_sequence``.

v7.0: ``build_peptide_dict`` 已删除 (2/3/4 肽字典与 K/I 数字设置重复).
"""
from __future__ import annotations

import re
import unicodedata
from typing import Dict, List, Optional, Tuple

from .constants import PROTON_MASS, WATER_MASS
from .residues import AA_1TO3, AMINO_ACID_RESIDUE, NONSTD_RESIDUE


def _get_full_aa_dict() -> Dict[str, float]:
    """合并标准 (20) + 非标 (9) 氨基酸, 共 29 个 (3-letter 键)."""
    full = dict(AMINO_ACID_RESIDUE)
    full.update(NONSTD_RESIDUE)
    return full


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


# ------------------------------------------------------------
# 序列清洗 (v8.2): 去掉 α/β/γ、alpha/beta/gamma、位置编号等装饰
# ------------------------------------------------------------
_GREEK_LETTERS = "αβγδεζηθικλμνξοπρστυφχψωςΑΒΓΔΕΖΗΘΙΚΛΜΝΞΟΠΡΣΤΥΦΧΨΩ"
_GREEK_WORDS = (
    "alpha", "beta", "gama", "gamma", "delta", "epsilon", "zeta", "eta",
    "theta", "iota", "kappa", "lambda", "mu", "nu", "xi", "omicron", "pi",
    "rho", "sigma", "tau", "upsilon", "phi", "chi", "psi", "omega", "alfa",
)
_GREEK_WORD_RE = re.compile(
    r"(?i)(?<![A-Za-z])(?:"
    + "|".join(sorted(_GREEK_WORDS, key=len, reverse=True))
    + r")(?![A-Za-z])[-\s]*")
_GREEK_CHAR_RE = re.compile(r"[" + re.escape(_GREEK_LETTERS) + r"][-\s]*")
_DECIMAL_RE = re.compile(r"\d+\.\d+")
_RANGE_RE = re.compile(
    r"[\(\[]\s*\d+\s*[-–—~]\s*\d+\s*[\)\]]"   # (1-13) / [1-42]
    r"|\b\d+\s*[-–—~]\s*\d+\b"                  # 1-13
    r"|[\(\[]\s*\d+\s*[\)\]]")                  # (4)
# 只删独立数字; C20 / 2BrZ / H2N 等字母-数字组合里的数字保留
_DIGIT_RE = re.compile(r"(?<![A-Za-z0-9])\d+(?![A-Za-z0-9])")
_DECIMAL_PLACEHOLDER = "\uE000"


def clean_sequence(text: str) -> str:
    """清洗带装饰的序列文本.

    去掉: 希腊字母 (α/β/γ ...)、英文写法 (alpha/beta/gamma ...)、
    位置/范围编号 ((1-13) / 1-42 / 末尾单独的 (4)).
    保留: 小数 (分子量)、残基 token 内的数字 (C20 / 2BrZ / H2N)、
    化学前缀 (Ac-/des-/D-/L-) 和括号里的真实侧链.

    多行输入逐行清洗; 清洗后为空的行丢弃.
    """
    if not isinstance(text, str):
        return ""
    s = text.replace("﻿", "")
    s = unicodedata.normalize("NFKC", s)

    decimals: List[str] = []

    def _protect_decimal(m):
        decimals.append(m.group(0))
        return _DECIMAL_PLACEHOLDER

    s = _DECIMAL_RE.sub(_protect_decimal, s)
    s = _GREEK_WORD_RE.sub("", s)
    s = _GREEK_CHAR_RE.sub("", s)
    s = _RANGE_RE.sub("", s)
    s = _DIGIT_RE.sub("", s)
    for value in decimals:
        s = s.replace(_DECIMAL_PLACEHOLDER, value, 1)

    lines: List[str] = []
    for line in s.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        line = re.sub(r"\s*-\s*", "-", line)
        line = re.sub(r"-{2,}", "-", line)
        line = re.sub(r"\(\s*\)|\[\s*\]", "", line)
        line = re.sub(r"^[\-–—,;:/\\|]+|[\-–—,;:/\\|]+$", "", line)
        line = re.sub(r"\s{2,}", " ", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)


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
