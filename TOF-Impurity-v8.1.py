#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""TOF-Impurity v8.1 — 多肽质谱杂质解析工具.

v8.1 相对 v8.0 的改动:
- 候选按 Δm 分组 + 置信层 (精确/近似) + 表格显示上限 200 组
- 高负载 (估算 ≥3000) 自动后台线程分析, GUI 不冻结
- 窗口大小/位置持久化 (~/.tof_impurity_ui.json)
- CSV 唯一运行时真源: 删除 inline 回退; 缺 CSV/header/schema_version 不符 → DataLayerError
- 删除废弃 API: search_peptide_mod / search_peptide_two_mods / seq_aa_counts
- _PEPTIDE_VOCAB → _AA_VOCAB; _peptide_components → _split_sequence
- 新增 CSV schema 校验 (5/9 列 + schema_version=2 + 必需 section)
- 统一序列模型 model/sequence.py (parse_sequence 唯一入口)
- H-AWLG-OH / GFLK-NH2 / 单残基 / 4-letter 残基统一解析
- spps / input_resolver / analyze 共用 SequenceModel
- 核心搜索拆分为 src/tof/search/ (analyze.py 1201→305 行)
- K=2/M=2 subset ~1.4s → ~35–50ms
- GUI 拆分为 src/tof/ui/ (gui.py 2108→21 行) + SearchControls
- golden tests / benchmark 安全网
- 删除 2/3/4 肽字典搜索 (与 K/I 数字设置重复; legacy off 候选 24.7 万 → 174)
- 保护基 ↔ 残基映射统一到 data/modifications.csv 的 side_chain_prot (133 条修饰)
- 保护基候选按序列实际保护态过滤 (无保护基序列不出「X 丢失」)
- 候选按 (name, mass_delta) 去重; subset 缺失按位置枚举
- 批量导入参数真正传给 analyze; 复杂序列保留完整保护基文本
- GUI: 缺失模式下拉 + 默认只看匹配

数据层仍可热编辑: _internal/data/amino_acids.csv / modifications.csv.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.tof.gui import main

if __name__ == "__main__":
    main()
