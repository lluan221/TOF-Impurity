"""物理常量 + 原子质量表.

供 isotope_self_check 反推 AA / 修饰理论质量用.

精度约定:
  - ATOMIC: 5 位小数 (NIST 单同位素值, 与 ChemDraw "Exact Mass" 模式一致)
  - PROTON_MASS / WATER_MASS: 5 位小数 (从 ATOMIC 算出的衍生常量)
  - 输出 mass 统一 round 到 4 位 (parse.py: total_mass = round(total, 4))
  - 内部累加用全精度, 只在最终 print 处 round, 避免逐项 round 累积误差
"""
from typing import Dict

# 质子质量 (Da) — 计算 m/z ↔ 中性质量 用
# NIST 单同位素: 1.00727646688 → 5 位 1.00728
PROTON_MASS: float = 1.00728

# 水分子质量 (Da) — 序列残基求和时加 (主链游离 N-H + C-OH 端基)
# 由 ATOMIC 现算: 2 × H(1.00783) + O(15.99491) = 18.01057 → 5 位 18.01056
WATER_MASS: float = 18.01056

# 默认容差 (Da)
DEFAULT_TOLERANCE: float = 0.05

# 原子量表 (NIST 单同位素, Da, 5 位小数)
# 来源: NIST Atomic Spectra Database, 与 ChemDraw "Exact Mass" 模式一致.
# H_removed 是 adduct composition 中的特殊键, 含义为"额外 H 原子数",
# 处理时按 H 原子质量计入.
# v5.1 新增 P/Cl/Br: 磷酸/卤化副反应修饰需求 (Tyr nitration/Chlorination/Bromination,
# Phosphorylation 等).
ATOMIC: Dict[str, float] = {
    "C": 12.00000,
    "H": 1.00783,
    "N": 14.00307,
    "O": 15.99491,
    "S": 31.97207,
    "Se": 79.91652,
    "P": 30.97376,   # v5.1: Phosphorylation (+HPO3)
    "Na": 22.98977,
    "K": 38.96371,
    "Cl": 34.96885,  # v5.1: Tyr chlorination / 含氯杂质
    "Br": 78.91834,  # v5.1: Tyr bromination / 含溴杂质
    "F":  18.99840,  # v5.2: TFA 共价修饰 (TFA covalent modification +CF3CO)
    "H_removed": 1.00783,  # 别名: 等价于额外 H
}

# 同位素自检偏差阈值 (Da). 超出此值即 stderr 警告.
# v4.1.1 起放宽到 0.002 以兼容 5 位输入的边界四舍五入.
ISOTOPE_TOL: float = 0.002
