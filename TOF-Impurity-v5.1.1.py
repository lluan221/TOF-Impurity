#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TOF-Impurity v5.1.1 — 多肽质谱杂质解析工具 (Tkinter GUI 增强版).

v5.1.1 相对 v5.1 的改动 (hotfix):
- 默认窗口 1280x900 → 1280x720 (适配 1366x768 等小屏, 不再超出显示器)
- minsize 1000x600 → 1000x540
- spinner 标签 K=/M= → 缺N=/插N=/叠M= (区分"缺失数 K=1..10"与"插入数 K=1..5")

v5.1 相对 v5.0 的改动:
- 杂质库扩充 43 → 63 (+20):
  · 缩合剂封端 (3): DIC guanidine / DCC guanidine / NN-Dimethylcarbamylation
  · 二硫键副产物 (2): Trisulfide / Lanthionine
  · 氧化扩展 (7): Cysteic acid / Tyr-NO2 / Tyr-Cl / Tyr-Br / Trp→kynurenine / His+2O / Pro hydroxylation
  · 磷酸 (1): Phosphorylation (+HPO3)
  · 糖化 (2): Glycation Hexose / Methylglyoxal-H1
  · 烷化 (3): NEM / IAM / DTT reduction
  · 其他 (2): Homoserine lactone (CNBr) / PEG-1 adduct
- ATOMIC 表扩 P/Cl/Br 三元素 (NIST 单同位素)
- GUI 标签去括号: "氨基酸缺失", "副产物叠加", "启用 Unimod 全量修饰库"

v5.0 相对 v4.9 的改动:
- 代码重构:
  · _emit_match helper: 13 处 MatchCandidate 重复构造统一 (analyze.py -76 行)
  · _clamp_int / _ensure_mode helper: v4.8/v4.9 两份 clamp 合一
- 默认窗口 1100x800 → 1280x900 (Δm/偏差 不再被截断) [v5.1.1 回退到 1280x720]
- 打包瘦身: 32M → 22-25M

数据层零改动. 仍可在 _internal/data/amino_acids.csv / modifications.csv 热编辑.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.tof.gui import main

if __name__ == "__main__":
    main()