"""候选可能性分层 (v8.3).

不是"概率", 是一个可解释的 0-100 分:
- 高 ≥70
- 中 40-69
- 低 <40

来源优先级:
1. data/modifications.csv 的 optional ``priority`` 列 (用户可热编辑)
2. 本模块的 OVERRIDES (少量已知罕见/常见条目)
3. 类别基础分 CATEGORY_BASE
"""
from __future__ import annotations

from typing import Dict

from .modifications import MODIFICATION_PRIORITY

HIGH = 70
MID = 40

# 类别基础分 (修饰类别的 mod_cat, 不带 "修饰-" 前缀)
CATEGORY_BASE: Dict[str, int] = {
    "产品": 100,
    "氧化": 85,
    "脱水/环化": 85,
    "氨基酸转化": 80,
    "二硫键": 75,
    "清除剂加合物": 60,
    "保护基残留": 45,
    "保护基丢失": 50,
    "其他": 60,
    "缩合剂封端": 55,
    "磷酸": 55,
    "糖化": 50,
    "烷化": 50,
    "盐加合物": 42,
    "Unimod": 40,   # 用户显式启用; 默认高+中可见
}

# 已知条目的覆盖分 (0-100). 仅作旧 9 列 CSV / 新增未填 priority 条目的 fallback;
# 当前 data/modifications.csv 已为所有 category / side_chain_prot 行填好 priority,
# 正常运行时 CSV 优先.
OVERRIDES: Dict[str, int] = {
    # 常见 SPPS 副反应/修饰
    "Ac (Acetylation)": 90,
    "Oxidation (+O)": 90,
    "Dehydration (-H2O)": 85,
    "Deamidation (Asn→Asp / Gln→Glu)": 85,
    "Citrulline (Arg→Cit)": 80,
    "Disulfide bond (-2H)": 80,
    "Piperidine amide (Asp/Glu)": 60,
    "Dimethylamine amide (Asp/Glu)": 50,
    # 常见保护基残留
    "Boc residue": 55,
    "Fmoc residue": 50,
    "tBu residue": 55,
    "Trt residue": 55,
    "Pbf residue": 55,
    "Dde residue": 55,
    "ivDde residue": 50,
    "Alloc residue": 50,
    # 已知罕见/卤代保护基 — 用户反馈"没见过"
    "2BrZ residue": 10,
    "ClZ residue": 10,
    "ClTrt residue": 15,
    "Npys residue": 20,
    "Fmoc fluorene residue": 25,
    "Tyr chlorination (+Cl-H)": 15,
    "Tyr bromination (+Br-H)": 15,
    "Dnp residue": 30,
    "Mts residue": 30,
    "Mtr residue": 30,
    "PEG-1 adduct (+CH2CH2O)": 30,
    "Homoserine lactone (CNBr)": 30,
    "TFA covalent modification (+CF3CO)": 30,
    "Benzylation (+Bn)": 35,
    # 清除剂/二硫键
    "Trisulfide (+S)": 55,
    "Lanthionine crosslink": 55,
}

# MODIFICATION_PRIORITY 来自 modifications.py (data.py 从 CSV priority 填充);
# 必须共享同一个 dict, 否则 CSV 热编辑不会影响打分.


def clamp(score: int) -> int:
    return max(0, min(100, int(score)))


def modification_score(name: str, category: str) -> int:
    """修饰条目的可能性分."""
    if name in MODIFICATION_PRIORITY:
        return clamp(MODIFICATION_PRIORITY[name])
    if name in OVERRIDES:
        return clamp(OVERRIDES[name])
    return clamp(CATEGORY_BASE.get(category, 50))


def label(score: int) -> str:
    """0-100 → 高/中/低."""
    if score >= HIGH:
        return "高"
    if score >= MID:
        return "中"
    return "低"
