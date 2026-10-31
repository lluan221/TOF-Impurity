#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TOF-Impurity v5.4 — 多肽质谱杂质解析工具 (SPPS 逐 cycle 精确分子量).

v5.4 相对 v5.3 的改动 (SPPS 页增强):
- 三种质量列: 裸肽 / 带Fmoc / 带Fmoc+侧链保护基
- 表格「保护基」列可双击下拉改 (常用 + 自定义输入), 优先于序列里手写的
- 下拉改动实时同步回序列框
- 双击表格 / 「填入杂质解析」按钮: 把该 cycle 的截短序列送进杂质解析页

沿用 v5.3:
- 新增「SPPS 逐 cycle」页签: 给定肽序列, 按 SPPS 合成顺序 (C→N, cycle 1 = C 端残基)
  逐 cycle 计算"全裂下来"的精确分子量
- 侧链保护基默认按 Fmoc-SPPS 惯例自动套 (Boc/tBu/Trt/Pbf/OtBu), 序列手写的优先
- C 端复用现有后缀 (-OH / -NH2 / -OMe ...), N 端复用现有前缀 (H- / Ac- / ...)
- 结果可导出 CSV (逐 cycle 质量 + Δ + m/z)
- 根布局 pack → grid (标题 / Notebook / 状态栏 三行)

数据层零改动. 仍可在 _internal/data/amino_acids.csv / modifications.csv 热编辑.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.tof.gui import main

if __name__ == "__main__":
    main()
