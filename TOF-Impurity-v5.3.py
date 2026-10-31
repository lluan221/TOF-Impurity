#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TOF-Impurity v5.3 — 多肽质谱杂质解析工具 (SPPS 逐 cycle 精确分子量).

v5.3 相对 v5.2 的改动:
- 新增「SPPS 逐 cycle」页签: 给定肽序列, 按 SPPS 合成顺序 (C→N, cycle 1 = C 端残基)
  逐 cycle 计算"全裂下来"的精确分子量:
  · 裸肽   = 完全脱保护 + 完全裂解 (对应 MS 谱上的截短杂质峰)
  · 中间体 = 偶联完成未脱保护 (N 端 Fmoc + 各残基侧链保护基)
  · 侧链保护基默认按 Fmoc-SPPS 惯例自动套 (Boc/tBu/Trt/Pbf/OtBu), 序列手写的优先
  · C 端复用现有后缀 (-OH / -NH2 / -OMe ...), N 端复用现有前缀 (H- / Ac- / ...)
  · 结果可导出 CSV (逐 cycle 质量 + Δ + m/z)
- 根布局 pack → grid (标题 / Notebook / 状态栏 三行), 修 Notebook 请求高度把状态栏挤没的 bug
- 新模块 src/tof/spps.py

数据层零改动. 仍可在 _internal/data/amino_acids.csv / modifications.csv 热编辑.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.tof.gui import main

if __name__ == "__main__":
    main()
