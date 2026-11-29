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
        'Ammonium adduct (+NH4-H)': 17.02656,
        'TFA adduct':               113.9929,
        'Acetate adduct':           59.0139,
        'Formate adduct':           44.9977,
        # CO₂ 中性加成: 氨基成 R-NH-COOH (氨基甲酸) 或冻干时残留 HCO₃⁻
        'Carbon dioxide adduct (+CO2)': 44.0095,
    },
    # v6.2: 保护基质量统一按「取代基团 − 被替换的 H」由 composition 复算,
    # 5 位小数 (与氨基酸残基表一致). 详见 docs/PROTECTION_GROUP_SUPPORT.md.
    '保护基残留': {
        'Boc residue':       100.05246,
        'Fmoc residue':      222.06812,
        'tBu residue':        56.06264,
        'Trt residue':       242.10962,
        'Pbf residue':       252.08208,
        'Pmc residue':       266.09774,
        'Tos residue':       154.00887,
        'Dde residue':       164.08378,
        'ivDde residue':     206.13076,
        # Alloc 系列: C₄H₄O₂ 净增 (完整保护基, -CO-O-CH₂-CH=CH₂)
        'Alloc residue':      84.02114,
        # Alloc 部分脱保护: Pd(0) 仅脱 -COO-, 烯丙基残留成 N-烯丙基
        'Allyl residue':      40.03132,
        # Alloc 过还原: 烯丙基被 H₂ 全还原为丙基
        'Propyl residue':     42.04698,
        # Fmoc β-消除: 脱 CO₂ 后只留二苯并富烯骨架
        'Fmoc fluorene residue': 165.0704,
        'Mmt residue':       272.12019,
        'Mtt residue':       256.12528,
        'StBu residue':       88.03471,
        'Acm residue':        71.03713,
        'Mob residue':       120.05755,
        'Z (Cbz) residue':   134.03680,
        # v6.2 新增常用保护基 (质量 = 净增, 5 位小数)
        'OMpe residue':       84.09396,
        'OEpe residue':       98.10962,
        'OAll residue':       40.03132,
        'ODmab residue':     311.18864,
        'O1Ad residue':      134.10962,
        'Mtr residue':       212.05076,
        'Mts residue':       182.04019,
        'Dnp residue':       166.00144,
        'Bzl residue':        90.04698,
        'ClTrt residue':     276.07064,
        'Xan residue':       180.05755,
        'Dmb residue':       150.06812,
        'Tmob residue':      180.07869,
        'Mbh residue':       226.09944,
        'Npys residue':      153.98369,
        '2BrZ residue':      211.94731,
        'ClZ residue':       167.99782,
        # v5.2: Tyr(OMe) 碱性脱甲基 (-CH2)
        'Tyr(Me) demethylation (-CH2)': -14.01566,
        # v5.2: 苄基化 (Bn-Cl + N-H/O-H/S-H → N-Bn/O-Bn/S-Bn, 净 +C7H6)
        'Benzylation (+Bn)':  90.04698,
        # v5.2: TFA 共价修饰 (TFA 酰氯与 N-H/O-H 反应, 净 +CF3CO-H)
        'TFA covalent modification (+CF3CO)': 95.98227,
        'Ac (Acetylation)':   42.01057,
        'Formylation (CHO)':  27.99491,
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
        'Glycation (CML +C2H2O2)': 58.0055,
    },
}

# 扁平化: name -> (mass, category). 模块加载时构建.
ALL_MODIFICATIONS: Dict[str, Tuple[float, str]] = {
    name: (round(float(mass), 5), category)
    for category, items in MODIFICATIONS.items()
    for name, mass in items.items()
}

# v8.3: 可选 priority 列 (0-100) 由 data.py 从 CSV 填充; 派生条目继承 token.
MODIFICATION_PRIORITY: Dict[str, int] = {}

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
    # v6.2 新增常用保护基
    'OMpe residue':    ['Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'],
    'OEpe residue':    ['Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'],
    'OAll residue':    ['Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'],
    'ODmab residue':   ['Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'],
    'O1Ad residue':    ['Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'],
    'Mtr residue':     ['Arg', 'Cit'],
    'Mts residue':     ['Arg', 'Cit', 'His', 'Trp'],
    'Dnp residue':     ['His', 'Lys', 'Tyr', 'Cys', 'Pen'],
    'Bzl residue':     ['Ser', 'Thr', 'Tyr', 'Asp', 'Glu', 'Cys', 'Pen'],
    'ClTrt residue':   ['Cys', 'Pen', 'His'],
    'Xan residue':     ['Cys', 'Pen', 'His', 'Asn', 'Gln'],
    'Dmb residue':     ['Asn', 'Gln', 'His'],
    'Tmob residue':    ['Asn', 'Gln', 'His'],
    'Mbh residue':     ['Asn', 'Gln'],
    'Npys residue':    ['Cys', 'Pen'],
    '2BrZ residue':    ['Tyr'],
    'ClZ residue':     ['Tyr'],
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
    'Glycation (CML +C2H2O2)': [],
}

# N-端前缀: 前缀文字 → (描述, 质量修正 Da)
# 默认 N-端为自由氨基 (相当于 H-), 无需额外质量
N_TERM_PREFIXES: Dict[str, Tuple[str, float]] = {
    '':        ('自由氨基 (H-)',            0.00000),
    'H-':      ('自由氨基 (H-)',            0.00000),
    # v6.1: 自由氨基的常见等价写法 (用户/文献里 NH2- 与 H2N- 都表示游离 α-氨基)
    'NH2-':    ('自由氨基 (H-)',            0.00000),
    'H2N-':    ('自由氨基 (H-)',            0.00000),
    'Ac-':     ('N-乙酰化 (Ac)',            42.01057),
    'Boc-':    ('N-Boc 保护',               100.05246),
    'Fmoc-':   ('N-Fmoc 保护',              222.06812),
    'Z-':      ('N-Cbz (苄氧羰基)',         134.03680),
    'Alloc-':  ('N-Alloc (烯丙基氧羰基)',   84.02114),
}

# C-端后缀: 后缀文字 → (描述, 质量修正 Da)
C_TERM_SUFFIXES: Dict[str, Tuple[str, float]] = {
    '-OH':     ('自由羧酸 (-OH)',           0.00000),
    '-NH2':    ('C-端酰胺 (-NH2)',         -0.98401),
    '-OMe':    ('C-甲酯 (-OMe)',           14.01566),
    '-OEt':    ('C-乙酯 (-OEt)',           28.03132),
    '-NHCH3':  ('C-N-甲胺',                13.03165),
    '-OBzl':   ('C-苄酯 (-OBzl)',          90.04698),
    '-OtBu':   ('C-叔丁酯 (-OtBu)',        56.06264),
}

# 侧链保护基: token → 质量 (Da)
# 用于解析器识别 "Lys(Boc)" / "Cys(Trt)" 等语法.
_SIDE_CHAIN_PROT_GROUPS: Dict[str, float] = {
    'Boc':   100.05246,
    'Fmoc':  222.06812,
    'tBu':    56.06264,
    'Trt':   242.10962,
    'Pbf':   252.08208,
    'Pmc':   266.09774,
    'Tos':   154.00887,
    'Dde':   164.08378,
    'ivDde': 206.13076,
    'Alloc':  84.02114,
    'Mmt':   272.12019,
    'Mtt':   256.12528,
    'StBu':   88.03471,
    'Acm':    71.03713,
    'Mob':   120.05755,
    'Z':     134.03680,
    # 侧链羧基酯保护 (Glu/Asp 的 -COOH → -COOR). 命名带 O 前缀与 C_TERM_SUFFIXES 一致.
    'OMe':   14.01566,
    'OEt':   28.03132,
    'OBzl':  90.04698,
    'OtBu':  56.06264,
    # v6.2 新增: Asp/Glu 位阻酯 + 正交酯
    'OMpe':  84.09396,   # 3-methyl-3-pentyl (Mpe)
    'OEpe':  98.10962,   # 3-ethyl-3-pentyl (Epe)
    'OAll':  40.03132,   # allyl ester
    'ODmab': 311.18864,  # 4-{N-[1-(4,4-dimethyl-2,6-dioxocyclohexylidene)-3-methylbutyl]amino}benzyl
    'O1Ad':  134.10962,  # 1-adamantyl ester
    # v6.2 新增: 常用侧链保护基
    'Mtr':   212.05076,  # 4-methoxy-2,3,6-trimethylbenzenesulfonyl
    'Mts':   182.04019,  # mesitylene-2-sulfonyl
    'Dnp':   166.00144,  # 2,4-dinitrophenyl
    'Bzl':    90.04698,  # benzyl (ether/thioether/ester)
    'ClTrt': 276.07064,  # 2-chlorotrityl (写作 ClTrt; 2-Cl-Trt 的连字符会与 token 分隔符冲突)
    'Xan':   180.05755,  # 9-xanthenyl
    'Dmb':   150.06812,  # 2,4-dimethoxybenzyl
    'Tmob':  180.07869,  # 2,4,6-trimethoxybenzyl
    'Mbh':   226.09944,  # 4,4'-dimethoxybenzhydryl
    'Npys':  153.98369,  # 3-nitro-2-pyridinesulfenyl
    '2BrZ':  211.94731,  # 2-bromobenzyloxycarbonyl (写作 2BrZ)
    'ClZ':   167.99782,  # 2-chlorobenzyloxycarbonyl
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
    # v6.2 新增: 羧基酯
    'OMpe':  ('Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'),
    'OEpe':  ('Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'),
    'OAll':  ('Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'),
    'ODmab': ('Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'),
    'O1Ad':  ('Asp', 'Glu', 'Aad', 'gGlu', 'AEEA'),
    # v6.2 新增: 其他常用侧链保护基
    'Mtr':   ('Arg', 'Cit'),
    'Mts':   ('Arg', 'Cit', 'His', 'Trp'),
    'Dnp':   ('His', 'Lys', 'Tyr', 'Cys', 'Pen'),
    'Bzl':   ('Ser', 'Thr', 'Tyr', 'Asp', 'Glu', 'Cys', 'Pen'),
    'ClTrt': ('Cys', 'Pen', 'His'),
    'Xan':   ('Cys', 'Pen', 'His', 'Asn', 'Gln'),
    'Dmb':   ('Asn', 'Gln', 'His'),
    'Tmob':  ('Asn', 'Gln', 'His'),
    'Mbh':   ('Asn', 'Gln'),
    'Npys':  ('Cys', 'Pen'),
    '2BrZ':  ('Tyr',),
    'ClZ':   ('Tyr',),
}

# v6.1: 保护基"丢失"= 负质量副产物. 按用户模型, 脱保护就是减掉保护基的质量:
# 丢 Fmoc-Lys(ivDde)- = -Lys - Fmoc - ivDde. 条目由 side_chain_prot 表自动派生,
# 改 CSV 的 side_chain_prot 行即生效, 不需要在 CSV 里重复登记.
PROTECTION_LOSS_CATEGORY: str = "保护基丢失"
_PROTECTION_LOSS_SUFFIX: str = " 丢失"


def protection_loss_name(token: str) -> str:
    """保护基 token → 「丢失」条目名 (如 'ivDde' → 'ivDde 丢失')."""
    return f"{token}{_PROTECTION_LOSS_SUFFIX}"


def _install_protection_loss_entries() -> None:
    """把 _SIDE_CHAIN_PROT_GROUPS 派生为负质量修饰 (幂等)."""
    cat = MODIFICATIONS.setdefault(PROTECTION_LOSS_CATEGORY, {})
    for token, mass in _SIDE_CHAIN_PROT_GROUPS.items():
        if not token or not mass:
            continue
        name = protection_loss_name(token)
        if name in ALL_MODIFICATIONS:      # CSV 自定义条目优先, 不覆盖
            continue
        cat[name] = round(-float(mass), 5)
        ALL_MODIFICATIONS[name] = (cat[name], PROTECTION_LOSS_CATEGORY)
        # 以侧链表为准 (CSV 手写值可能过时)
        MODIFICATION_APPLIES_TO[name] = list(
            _SIDE_CHAIN_PROT_APPLIES_TO.get(token, ()))
        # 派生条目继承 token 的 priority; CSV 里明确写了该条目 priority 时不覆盖
        if token in MODIFICATION_PRIORITY and name not in MODIFICATION_PRIORITY:
            MODIFICATION_PRIORITY[name] = MODIFICATION_PRIORITY[token]


_PROTECTION_RESIDUE_SUFFIX = " residue"

# 少数正向条目的展示名与 token 不同 (历史命名, 保持向后兼容).
_PROTECTION_RESIDUE_ALIASES: Dict[str, str] = {
    "Z": "Z (Cbz) residue",
}


def protection_residue_name(token: str) -> str:
    """保护基 token → 正向「X residue」条目名 (含历史别名)."""
    return _PROTECTION_RESIDUE_ALIASES.get(
        token, f"{token}{_PROTECTION_RESIDUE_SUFFIX}")


def _install_protection_residue_entries() -> None:
    """统一保护基 ↔ 残基映射 (幂等).

    唯一真源 = ``_SIDE_CHAIN_PROT_APPLIES_TO`` (CSV side_chain_prot 行).
    1. 为每个 side_chain_prot token 补齐正向「X residue」候选;
    2. 把所有「X residue」/「X 丢失」的 applies_to 覆盖成侧链表的值.

    这样 SPPS 下拉候选和杂质解析候选不会再因为两份手写 applies_to 而分叉.
    """
    cat = MODIFICATIONS.setdefault("保护基残留", {})
    for token, mass in _SIDE_CHAIN_PROT_GROUPS.items():
        if not token or not mass:
            continue
        name = protection_residue_name(token)
        applies = list(_SIDE_CHAIN_PROT_APPLIES_TO.get(token, ()))
        if name not in ALL_MODIFICATIONS:
            cat[name] = round(float(mass), 5)
            ALL_MODIFICATIONS[name] = (cat[name], "保护基残留")
        MODIFICATION_APPLIES_TO[name] = applies
        if token in MODIFICATION_PRIORITY and name not in MODIFICATION_PRIORITY:
            MODIFICATION_PRIORITY[name] = MODIFICATION_PRIORITY[token]


_install_protection_loss_entries()
_install_protection_residue_entries()
