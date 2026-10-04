"""氨基酸残基表 (inline 默认值, 可被 data.CSV 加载覆盖).

20 标准 + 9 非标, 3-letter 键.
注: Ile / Leu 同分异构, MS 无法区分.
"""
from typing import Dict

# 标准 20 氨基酸残基质量 (Da, monoisotopic, 5 位小数)
# 与 data/amino_acids.csv 一致; CSV 加载后会被覆盖. 仅作为 data/ 缺失时的回退.
AMINO_ACID_RESIDUE: Dict[str, float] = {
    'Ala': 71.03713,
    'Arg': 156.10115,
    'Asn': 114.04294,
    'Asp': 115.02695,
    'Cys': 103.00920,
    'Gln': 128.05860,
    'Glu': 129.04261,
    'Gly': 57.02147,
    'His': 137.05893,
    'Ile': 113.08411,
    'Leu': 113.08411,  # 与 Ile 同分异构, MS 无法区分
    'Lys': 128.09501,
    'Met': 131.04052,
    'Phe': 147.06845,
    'Pro': 97.05279,
    'Ser': 87.03204,
    'Thr': 101.04770,
    'Trp': 186.07935,
    'Tyr': 163.06336,
    'Val': 99.06845,
}

# 非标残基 (3-letter 或完整写法, 5 位小数)
NONSTD_RESIDUE: Dict[str, float] = {
    'Aad':  143.05827,  # α-aminoadipic acid
    'Aib':   85.05279,  # α-aminoisobutyric acid
    'Orn':  114.07935,  # ornithine
    'Pen':  131.04052,  # penicillamine
    'Sec':  150.95365,  # selenocysteine (1-letter: U)
    'Pyl':  237.14780,  # pyrrolysine (1-letter: O)
    'AEEA': 145.07393,  # 2-(2-aminoethoxy)acetic acid, PEG linker
    'C20':  324.26661,  # eicosanoic acid / 脂链
    'gGlu': 129.04261,  # γ-linked glutamic acid (与 Glu 残基同分异构)
    # 2026-09-16 新增 — 与 data/amino_acids.csv 同步
    'Hyp':  113.04770,  # 4-hydroxyproline
    'Cit':  157.08516,  # citrulline (Arg 脱亚胺)
    'Hyl':  144.08992,  # 5-hydroxylysine
    'Nle':  113.08411,  # norleucine (与 Ile/Leu 同分异构, MS 不可区分)
    'Nva':   99.06845,  # norvaline (与 Val 同分异构)
    'Sar':   71.03713,  # sarcosine (N-methyl-Gly, 与 Ala 同分异构)
    'Bla':   71.03713,  # β-alanine (与 Ala/Sar 同分异构; 用 ASCII 代码避 Greek letter 解析问题)
    'Dab':  100.06369,  # 2,4-diaminobutyric acid (click chemistry 把手)
    'Dap':   86.04803,  # 2,3-diaminopropionic acid (click chemistry 把手)
    'Phg':  133.05279,  # phenylglycine (D-Phg 在肽药中常见)
}

# 1-letter → 3-letter (序列输入快捷写法)
# 仅含标准 20 个 + 有 IUPAC 标准 1-letter 的非标 (Sec=U, Pyl=O)
AA_1TO3: Dict[str, str] = {
    'A': 'Ala', 'R': 'Arg', 'N': 'Asn', 'D': 'Asp', 'C': 'Cys',
    'E': 'Glu', 'Q': 'Gln', 'G': 'Gly', 'H': 'His', 'I': 'Ile',
    'L': 'Leu', 'K': 'Lys', 'M': 'Met', 'F': 'Phe', 'P': 'Pro',
    'S': 'Ser', 'T': 'Thr', 'W': 'Trp', 'Y': 'Tyr', 'V': 'Val',
    'U': 'Sec',
    'O': 'Pyl',
}