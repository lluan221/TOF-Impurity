#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TOF-Impurity v6.2 — 多肽质谱杂质解析工具.

v6.2 相对 v6.0 的改动:
- 37 个侧链保护基质量全部按「取代基分子式 − H」重算, 保留 5 位小数
- 修正 9 个错值 (Pmc/Mtt/Mmt/Mob/Boc/Pbf/Tos/Fmoc/StBu) + -NHCH3 + Alloc 端基
- 新增 17 个常用保护基 (OMpe/OEpe/OAll/ODmab/O1Ad/Mtr/Mts/Dnp/Bzl/ClTrt/
  Xan/Dmb/Tmob/Mbh/Npys/2BrZ/ClZ), 侧链 token 20 → 37
- 修饰库 89 → 123 (自动派生的「保护基丢失」37 条)
- 修正 CSV 中含逗号描述未加引号导致的整表加载失败
- 关于对话框加滚动条 (内容超长不再被裁)

v6.1 改动:
- '-HN2' 只提示改 '-NH2'; N 端 NH2-/H2N- 视为自由氨基
- Dde 164.08378 / ivDde 206.13076 (原值少算原子)
- 保护基丢失按副产物叠加建模, 可命中 '-Lys + Fmoc 丢失 + ivDde 丢失'
- v4.9 模式不再无条件生成 2/3/4 肽候选

数据层仍可热编辑: _internal/data/amino_acids.csv / modifications.csv.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.tof.gui import main

if __name__ == "__main__":
    main()
