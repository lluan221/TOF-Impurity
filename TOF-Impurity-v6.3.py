#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TOF-Impurity v6.3 — 多肽质谱杂质解析工具.

v6.3 相对 v6.2 的改动:
- 新增 6 条杂质: 伪脯二肽未完全脱除 (+40) + 5 条 EDT 清除剂加合物
  (+76 Ser/Thr, +92 Cys, +92 Trp, +148 Cys-tBu, +172 Trp-EDT-TFA)
- 新增类别「清除剂加合物」; 修饰库 123 → 129
- 帮助菜单新增「EDT / 伪脯杂质机理...」速查 (含质量、机理与来源)
- 关于对话框补充 v6.3 段

v6.2 改动:
- 37 个侧链保护基质量全部按「取代基分子式 − H」重算, 保留 5 位小数
- 修正 9 个错值 (Pmc/Mtt/Mmt/Mob/Boc/Pbf/Tos/Fmoc/StBu) + -NHCH3 + Alloc 端基
- 新增 17 个常用保护基 (OMpe/OEpe/OAll/ODmab/O1Ad/Mtr/Mts/Dnp/Bzl/ClTrt/
  Xan/Dmb/Tmob/Mbh/Npys/2BrZ/ClZ), 侧链 token 20 → 37
- 修正 CSV 中含逗号描述未加引号导致的整表加载失败
- 关于对话框加滚动条 (内容超长不再被裁)

数据层仍可热编辑: _internal/data/amino_acids.csv / modifications.csv.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.tof.gui import main

if __name__ == "__main__":
    main()
