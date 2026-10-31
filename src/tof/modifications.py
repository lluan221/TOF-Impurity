"""修饰表 + N/C 端基 + 侧链保护基 (inline 默认值, 可被 data.CSV 加载覆盖)."""
from typing import Dict, List, Tuple

# 按类别的修饰字典 (嵌套) — 仅在 data layer 缺失时用
MODIFICATIONS: Dict[str, Dict[str, float]] = {
    '氧化': {
        'Oxidation (+O)':         15.9949,
        'Double oxidation (+2O)': 31.9898,
        'Triple oxidation (+3O)': 47.9847,
    },
    '脱水/环化': {
        'Dehydration (-H2O)':               -18.0106,
        'Aspartimide formation (-H2O)':     -18.0106,
        'Asparaginimide formation (-NH3)': -17.0265,
        'Glutaminimide formation (-NH3)':   -17.0265,
        # v5.2: Cys β-elimination → DehydroAla (脱硫脱硫氢)
        'Cys β-elimination (-H2S)':        -33.9877,
    },
    '盐加合物': {
        'Sodium adduct (+Na-H)':    21.9819,
        'Potassium adduct (+K-H)':  37.9559,
        'Ammonium adduct (+NH4-H)': 18.0338,
        'TFA adduct':               113.9929,
        'Acetate adduct':           59.0139,
        'Formate adduct':           44.9977,
        # CO₂ 中性加成: 氨基成 R-NH-COOH (氨基甲酸) 或冻干时残留 HCO₃⁻
        'Carbon dioxide adduct (+CO2)': 44.0095,
    },
    '保护基残留': {
        'Boc residue':       100.0399,
        'Fmoc residue':      222.0678,
        'tBu residue':        56.0626,
        'Trt residue':       242.1096,
        'Pbf residue':       252.0916,
        'Pmc residue':       194.1055,
        'Tos residue':       154.0191,
        'Dde residue':       146.0844,
        'ivDde residue':     174.1157,
        # Alloc 系列: C₄H₅O₂ 取代 H (完整保护基, 含 -COOCH₂CH=CH₂ 中的 -CO-O-CH₂-)
        'Alloc residue':      84.0211,
        # Alloc 部分脱保护: Pd(0) 仅脱 -COO-, 烯丙基残留成 N-烯丙基
        'Allyl residue':      40.0313,
        # Alloc 过还原: 烯丙基被 H₂ 全还原为丙基
        'Propyl residue':     42.0470,
        # Fmoc β-消除: 脱 CO₂ 后只留二苯并富烯骨架
        'Fmoc fluorene residue': 165.0704,
        'Mmt residue':       246.1049,
        'Mtt residue':       213.1154,
        'StBu residue':       88.0354,
        'Acm residue':        71.0371,
        'Mob residue':       108.0211,
        'Z (Cbz) residue':   134.0368,
        # v5.2: Tyr(OMe) 碱性脱甲基 (-CH2)
        'Tyr(Me) demethylation (-CH2)': -14.0157,
        # v5.2: 苄基化 (Bn-Cl + N-H/O-H/S-H → N-Bn/O-Bn/S-Bn, 净 +C7H6)
        'Benzylation (+Bn)':  90.0470,
        # v5.2: TFA 共价修饰 (TFA 酰氯与 N-H/O-H 反应, 净 +CF3CO-H)
        'TFA covalent modification (+CF3CO)': 95.9823,
        'Ac (Acetylation)':   42.0106,
        'Formylation (CHO)':  28.0101,
    },
    '氨基酸转化': {
        'Deamidation (Asn→Asp / Gln→Glu)': 0.9840,
        'Citrulline (Arg→Cit)':            0.9840,
        # v4.9: Fmoc 脱保护时 piperidine 与 Asp/Glu 侧链 -COOH 形成酰胺
        # 反应: R-COOH + HN(C5H10) → R-CO-N(C5H10) + H2O
        # 净元素: +C5H9N - O = 67.0786 Da (C5H10N 残基 - OH)
        'Piperidine amide (Asp/Glu)':     67.0786,
        # v5.2: 二甲胺 (DMF 降解/DMA 残留) 与 Asp/Glu 侧链 -COOH 形成 N,N-二甲基酰胺
        # 反应: R-COOH + HN(CH3)2 → R-CO-N(CH3)2 + H2O
        # 净元素: +C2H5N - O = 27.0473 Da
        'Dimethylamine amide (Asp/Glu)': 27.0473,
        # v5.2: Arg 脱胍 → Orn (arginase / 强酸水解), 净 -CH(NH)NH = -C:1;N:-2;H:-3
        'Arg to Orn (deguanidination)': -43.0296,
    },
    '二硫键': {
        'Disulfide bond (-2H)': -2.0157,
    },
    '其他': {
        'Methylation (+CH2)':     14.0157,
        'Dimethylation (+2CH2)':  28.0313,
        'Carbamylation (+CONH2)': 43.0058,
        'Glycation (+C2H2O)':     58.0055,
    },
}

# 扁平化: name -> (mass, category). 模块加载时构建.
ALL_MODIFICATIONS: Dict[str, Tuple[float, str]] = {
    name: (round(float(mass), 4), category)
    for category, items in MODIFICATIONS.items()
    for name, mass in items.items()
}

# 修饰适用残基: name -> [3-letter AA, ...]
# 空列表表示非特异修饰, 任何序列都适用
# 非空列表: 至少与序列 AA 集合有一个交集才适用
MODIFICATION_APPLIES_TO: Dict[str, List[str]] = {
    # 氧化
    'Oxidation (+O)':         ['Met', 'Trp', 'His', 'Cys', 'Tyr', 'Phe'],
    'Double oxidation (+2O)': ['Met', 'Trp', 'Cys'],
    'Triple oxidation (+3O)': ['Met'],
    # 脱水/环化
    'Dehydration (-H2O)':               ['Ser', 'Thr', 'Asp', 'Asn', 'Glu', 'Gln'],
    'Aspartimide formation (-H2O)':     ['Asp'],
    'Asparaginimide formation (-NH3)': ['Asn'],
    'Glutaminimide formation (-NH3)':   ['Gln'],
    'Cys β-elimination (-H2S)':         ['Cys'],
    # 盐加合物 (非特异)
    'Sodium adduct (+Na-H)':    [],
    'Potassium adduct (+K-H)':  [],
    'Ammonium adduct (+NH4-H)': [],
    'TFA adduct':               [],
    'Acetate adduct':           [],
    'Formate adduct':           [],
    # 保护基残留
    'Boc residue':     ['Lys', 'His', 'Trp', 'Cys', 'Ser', 'Thr', 'Tyr', 'Asp', 'Glu'],
    'Fmoc residue':    ['Lys', 'His', 'Cys'],
    'tBu residue':     ['Ser', 'Thr', 'Tyr', 'Asp', 'Glu', 'Cys'],
    'Trt residue':     ['Cys', 'His', 'Asn', 'Gln'],
    'Pbf residue':     ['Arg'],
    'Pmc residue':     ['Arg'],
    'Tos residue':     ['Arg', 'His'],
    'Dde residue':     ['Lys'],
    'ivDde residue':   ['Lys'],
    'Alloc residue':   ['Lys'],
    'Allyl residue':   ['Lys'],
    'Propyl residue':  ['Lys'],
    'Fmoc fluorene residue': [],
    'Mmt residue':     ['Cys', 'Lys', 'His'],
    'Mtt residue':     ['Cys', 'Lys', 'His'],
    'StBu residue':    ['Cys'],
    'Acm residue':     ['Cys'],
    'Mob residue':     ['Cys'],
    'Z (Cbz) residue': ['Lys', 'His', 'Cys'],
    'Tyr(Me) demethylation (-CH2)':     ['Tyr'],
    'Benzylation (+Bn)':                ['Lys', 'Cys', 'Ser', 'Thr', 'Tyr'],
    'TFA covalent modification (+CF3CO)': ['Lys', 'His', 'Cys', 'Ser', 'Thr', 'Tyr'],
    'Ac (Acetylation)': [],
    'Formylation (CHO)': [],
    # 氨基酸转化
    'Deamidation (Asn→Asp / Gln→Glu)': ['Asn', 'Gln'],
    'Citrulline (Arg→Cit)':             ['Arg'],
    'Piperidine amide (Asp/Glu)':      ['Asp', 'Glu'],
    'Dimethylamine amide (Asp/Glu)':   ['Asp', 'Glu'],
    'Arg to Orn (deguanidination)':     ['Arg'],
    # 二硫键
    'Disulfide bond (-2H)': ['Cys'],
    # 其他 (非特异)
    'Methylation (+CH2)':     [],
    'Dimethylation (+2CH2)':  [],
    'Carbamylation (+CONH2)': [],
    'Glycation (+C2H2O)':     [],
}

# N-端前缀: 前缀文字 → (描述, 质量修正 Da)
# 默认 N-端为自由氨基 (相当于 H-), 无需额外质量
N_TERM_PREFIXES: Dict[str, Tuple[str, float]] = {
    '':        ('自由氨基 (H-)',            0.0000),
    'H-':      ('自由氨基 (H-)',            0.0000),
    'Ac-':     ('N-乙酰化 (Ac)',            42.0106),
    'Boc-':    ('N-Boc 保护',               100.0399),
    'Fmoc-':   ('N-Fmoc 保护',              222.0678),
    'Z-':      ('N-Cbz (苄氧羰基)',         134.0368),
    'Alloc-':  ('N-Alloc (烯丙基氧羰基)',   84.0211),
}

# C-端后缀: 后缀文字 → (描述, 质量修正 Da)
C_TERM_SUFFIXES: Dict[str, Tuple[str, float]] = {
    '-OH':     ('自由羧酸 (-OH)',           0.0000),
    '-NH2':    ('C-端酰胺 (-NH2)',         -0.9841),
    '-OMe':    ('C-甲酯 (-OMe)',           14.0157),
    '-OEt':    ('C-乙酯 (-OEt)',           28.0313),
    '-NHCH3':  ('C-N-甲胺',                14.0157),
    '-OBzl':   ('C-苄酯 (-OBzl)',          90.0470),
    '-OtBu':   ('C-叔丁酯 (-OtBu)',        56.0626),
}

# 侧链保护基: token → 质量 (Da)
# 用于解析器识别 "Lys(Boc)" / "Cys(Trt)" 等语法.
_SIDE_CHAIN_PROT_GROUPS: Dict[str, float] = {
    'Boc':   100.0399,
    'Fmoc':  222.0678,
    'tBu':    56.0626,
    'Trt':   242.1096,
    'Pbf':   252.0916,
    'Pmc':   194.1055,
    'Tos':   154.0191,
    'Dde':   146.0844,
    'ivDde': 174.1157,
    'Alloc':  84.0211,
    'Mmt':   246.1049,
    'Mtt':   213.1154,
    'StBu':   88.0354,
    'Acm':    71.0371,
    'Mob':   108.0211,
    'Z':     134.0368,
    # 侧链羧基酯保护 (Glu/Asp 的 -COOH → -COOR). 命名带 O 前缀与 C_TERM_SUFFIXES 一致.
    'OMe':   14.0157,
    'OEt':   28.0313,
    'OBzl':  90.0470,
    'OtBu':  56.0626,
}

# 侧链"显式无保护"哨兵 token (质量 0 的语法占位, 不是保护基).
# 不放进 _SIDE_CHAIN_PROT_GROUPS (它不是保护基, 不参与候选/质量表).
# GUI 下拉清空或选 "Free" 时写进序列文本 (如 Lys(Free)), 让"文本是唯一真源"
# 能表达"这个残基不加保护基"——否则重算时自动保护基会把它又加回来 (v6.0 BUG #63).
FREE_SIDE_CHAIN: str = "Free"

# 侧链保护基 → 适用残基 (哪些残基的侧链官能团能被它保护).
# 唯一真源 = data/modifications.csv 的 side_chain_prot 行的 applies_to 列;
# 这里是 CSV 缺失时的 inline 兜底, 两者必须一致.
# GUI 下拉候选 = 含有该残基的 token (所以 StBu/Acm/Mob 只出现在 Cys 那几行).
_SIDE_CHAIN_PROT_APPLIES_TO: Dict[str, Tuple[str, ...]] = {
    'Boc':   ('Lys', 'Orn', 'Dab', 'Dap', 'Hyl', 'His', 'Trp', 'Pyl', 'AEEA'),
    'Fmoc':  (),                                       # N 端保护基, 不作侧链候选
    'tBu':   ('Ser', 'Thr', 'Tyr', 'Hyp'),             # 羟基 / 酚羟基
    'Trt':   ('Cys', 'Pen', 'Sec', 'His', 'Trp', 'Asn', 'Gln'),
    'Pbf':   ('Arg', 'Cit'),                           # 胍基 / 脲基
    'Pmc':   ('Arg', 'Cit', 'Trp'),
    'Tos':   ('His', 'Trp', 'Arg', 'Cit', 'Pyl'),
    'Dde':   ('Lys', 'Orn', 'Dab', 'Dap', 'Hyl'),
    'ivDde': ('Lys', 'Orn', 'Dab', 'Dap', 'Hyl'),
    'Alloc': ('Lys', 'Orn', 'Dab', 'Dap', 'Hyl'),
    'Mmt':   ('Lys', 'Orn', 'Dab', 'Dap', 'Hyl', 'His', 'Trp', 'Ser', 'Thr', 'Tyr'),
    'Mtt':   ('Lys', 'Orn', 'Dab', 'Dap', 'Hyl'),
    'StBu':  ('Cys', 'Pen', 'Sec'),                    # 巯基
    'Acm':   ('Cys', 'Pen', 'Sec'),
    'Mob':   ('Cys', 'Pen', 'Sec'),
    'Z':     ('Lys', 'Orn', 'Dab', 'Dap', 'Hyl', 'His'),
    'OMe':   ('Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'),    # 侧链羧基甲酯
    'OEt':   ('Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'),
    'OBzl':  ('Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'),
    'OtBu':  ('Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'),
}