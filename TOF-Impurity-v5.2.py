#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TOF-Impurity v5.2 — 多肽质谱杂质解析工具 (Yang 2016 杂质索引 + 新 6 修饰).

v5.2 相对 v5.1.1 的改动:
- 杂质库扩充 63 → 69 (+6, NIST 单同位素校验全部通过):
  · 二甲胺 (DMF 降解 / DMA 残留 → Asp/Glu N,N-二甲基酰胺) - C:2;H:5;N:1;O:-1 +27.0473
  · Arg → Orn (脱胍, -C:1;N:-2;H:-3) -43.0296
  · Cys β-elimination (脱硫脱氢, H:-2;S:-1) -33.9877
  · Tyr(Me) demethylation (脱甲基, C:-1;H:-2) -14.0157
  · Benzylation (苄基化, C:7;H:6) +90.0470
  · TFA covalent modification (+CF3CO, C:2;F:3;O:1;H:-1) +95.9823
- ATOMIC 表扩 F 元素 (18.99840) — 同位素自检需要
- GUI 帮助菜单加 "杂质索引 (Yang 2016)..." — 调系统默认应用打开
  docs/references/Yang2016_AppI_impurity_index.md (含完整 +265/-98 amu 索引表)
- PyInstaller spec datas 加 docs/references/Yang2016_AppI_impurity_index.md

v5.1.1 相对 v5.1 的改动 (hotfix):
- 默认窗口 1280x900 → 1280x720 (适配 1366x768 等小屏)
- minsize 1000x600 → 1000x540
- spinner 标签 K=/M= → K/I/M (3 字母全不同, 避免共享 N 字符误读)

v5.1 相对 v5.0 的改动:
- 杂质库扩充 43 → 63 (+20): 缩合剂封端 / 二硫键副产物 / 氧化扩展 / 磷酸 / 糖化 / 烷化
- ATOMIC 表扩 P/Cl/Br 三元素
- GUI 标签去括号

v5.0 相对 v4.9 的改动:
- 代码重构 (_emit_match helper, _clamp_int helper)
- 默认窗口 1100x800 → 1280x900 [v5.1.1 回退到 1280x720]
- 打包瘦身 32M → 22-25M

数据层零改动. 仍可在 _internal/data/amino_acids.csv / modifications.csv 热编辑.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.tof.gui import main

if __name__ == "__main__":
    main()