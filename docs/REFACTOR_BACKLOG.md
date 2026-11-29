# TOF-Impurity 重构 / 改进 backlog

> 目的: 把"不优美但暂时不动"的点记下来, 避免每次审查都重新发现.
> 原则: **先保证行为稳定, 再谈简洁**; 大重构不与发版打包混在一起.
>
> v7.0 发版 (2026-11-18): 320/326 passed, 6 skipped, 0 module load error;
> 产物 `releases/v7.0-onedir/` + `releases/v7.0-onedir.zip` (10.3M, 990 项).
> P2/P3 尚未执行.
>
> 分阶段路线图: [OPTIMIZATION_PLAN.md](OPTIMIZATION_PLAN.md).
> Phase 0 已完成: [ARCHITECTURE.md](ARCHITECTURE.md) + `tests/test_golden.py`
> + `scripts/benchmark.py` (基线 `docs/benchmarks/v7.0.json`).

### P2/P3 → 路线图映射

| backlog | 路线图 |
|---|---|
| P2-1 GUI 搜索控件复用 | ✅ Phase 2（`ui/widgets.SearchControls`） |
| P2-2 拆分 `analyze()` | ✅ Phase 1（1201 → 305 行） |
| P2-3 拆分 `_gen_combo_multi_loss()` | ✅ 模块迁移 + mass 剪枝完成；函数内再拆留后续 |
| P2-4 拆分 `_parse_sequence_view()` | ✅ Phase 3（`SequenceModel` 投影） |
| P2-5 `parse_complex_sequence` / spps 解析统一 | ✅ Phase 3（`parse_sequence` 唯一入口） |
| P2-6 `_show_about()` 数据驱动 | Phase 2 |
| P3-1 删除 inline 回退 | ✅ Phase 4 |
| P3-2 删除废弃 API 参数 | ✅ Phase 4 |
| P3-3 改名 | ✅ Phase 4 |
| P3-4 统一 `SequenceModel` | ✅ Phase 3 |

---

## 已完成 (v7.0)

| # | 位置 | 内容 | 类型 |
|---|---|---|---|
| 1 | `src/tof/gui.py` | 窗口按屏幕自适应 (本机 1536×960 → 1416×870); SPPS 长说明 `wraplength=900`; SPPS Treeview 容器 `grid_propagate(False)` + 横向滚动条 | 界面 |
| 2 | `src/tof/data.py` | composition 反查一次读入 (旧实现每个 AA/修饰都重扫 CSV, 自检 O(N²)) | 性能 |
| 3 | `src/tof/analyze.py` | `_protection_anchor` 复用 `_protection_sites` / `_format_site_labels` | 去重 |
| 4 | `src/tof/analyze.py` | `aa_counts` 改用 `collections.Counter` | 可读性 |
| 5 | `src/tof/modifications.py` | 去掉重复的 loss `applies_to` 循环 | 去重 |
| 6 | `src/tof/gui.py` | 批量导入 defaults 直接 `dict(params)`; 候选数估算改用全部修饰数 | 去重 |
| 7 | `src/tof/unimod.py` | 缺库/坏库只警告一次 (`_UNIMOD_DISABLED`) | 健壮性 |
| 8 | `src/tof/data.py` | 抽 `_iter_csv_rows()`: 统一 BOM / 注释 / header / 列数 | 去重 |
| 9 | `src/tof/input_resolver.py` | 抽 `resolve_sequence_or_mass()`: CLI / GUI / 批量导入共用 | 去重 |
| 10 | `src/tof/analyze.py` | 抽 `_allowed_mods()`: 三个生成器共用 | 去重 |
| 11 | `src/tof/report.py` | 抽 `_format_candidate()`: 报告 / CSV 导出共用 | 去重 |
| 12 | `src/tof/gui.py` | 导出选择对话框: 先 pack 底部按钮再 pack 表格, 按钮不再被挤到右侧窄条 | 界面 |

---

## P2 — 中风险 (建议 v7.1 ~ v7.2)

> 这些改动收益明确, 但需要更多回归测试; 不与发版打包同一次做.

### P2-1 GUI 搜索控件复用 ✅
- 已完成 (Phase 2): 新增 `ui/widgets.py::SearchControls`.
- 主面板与批量导入共用同一套 3 flag + K/I/M + 模式控件.
- `params()` 返回统一参数字典; `update_state()` 统一启用/禁用逻辑.
- 验收: `test_gui_smoke 9/9`, `test_v4_5_integration 31/31`.

### P2-2 拆分 `analyze()` ✅
- 已完成 (Phase 1): `analyze.py` 1201 → 305 行.
- 模块: `search/models.py` / `config.py` / `common.py` / `sequence.py` /
  `protection.py` / `generators.py` / `pipeline.py`.
- `SearchConfig` 收拢搜索参数; `analyze()` 保留原签名 + re-export.
- 剩余: `analyze()` 函数体仍偏长, 后续按需再拆 inline 候选发射.

### P2-3 拆分 `_gen_combo_multi_loss()` ✅
- 已完成 (Phase 1): 搬到 `search/generators.py`.
- 性能: `mod_combos` 按 mass 排序 + 二分剪枝; 每 loss 预算保护基位点.
- K=2/M=2 subset: ~1.4s → ~35–50ms.
- 剩余: 函数内仍可再拆 `_build_loss_combos` / `_emit_loss_candidates`, 但当前收益低.

### P2-4 拆分 `_parse_sequence_view()` ✅
- Phase 3 完成: `_parse_sequence_view()` 现在是 `SequenceModel → SequenceView` 的薄投影.
- 三种输入 (复杂 / 1-letter / 3-letter) 由 `model.sequence.parse_sequence` 统一处理.

### P2-5 `parse_complex_sequence()` 拆分 / 与 spps 解析统一 ✅
- Phase 3 完成: 新增 `model.sequence.parse_sequence()` 唯一入口.
- `spps.parse_spps()` 删除 `_parse_body` / `_token_residues` / `_split_n_term_prefix` / `_match_c_term`.
- `parse.py` 保留为复杂语法底层解析器; `parse_sequence` 负责端基剥离、简单序列归一化.

### P2-6 `_show_about()` 数据驱动
- 位置: `src/tof/gui.py` (~161 行)
- 现状: 每个版本的说明硬编码在 f-string 里, 每版都在涨.
- 建议: 用 `[(version, [lines...]), ...]` 列表或读 `docs/v4_5_CHANGELOG.md` 摘要.
- 风险: 低; 但非核心功能, 优先级低于 P2-1~P2-5.

---

## P3 — 高风险 / API 破坏 (建议 v8.0)

### P3-1 删除一般修饰的 inline 回退 ✅
- Phase 4 完成: 删除 `TOF_DATA_FORCE_INLINE` / `_restore_inline_tables`.
- CSV 缺失 / header 不符 / schema_version 不符 → `DataLayerError`.
- inline 表只作 import 期 bootstrap, 运行时必须由 CSV 覆盖.

### P3-2 删除废弃 API 参数 ✅
- Phase 4 完成: 删除 `search_peptide_mod` / `search_peptide_two_mods` / `seq_aa_counts`.
- 旧测试已同步更新.

### P3-3 改过时的名字 ✅
- Phase 4 完成: `_PEPTIDE_VOCAB` → `_AA_VOCAB`; `_peptide_components` → `_split_sequence`.
- 公开 API / 测试引用已同步.

### P3-4 统一序列模型 ✅
- Phase 3 完成: `model/sequence.py::SequenceModel` 为唯一模型.
- 解析入口: `parse_sequence()`; `parse_complex_sequence()` 保留为复杂语法底层.
- `input_resolver` / `search.sequence` / `spps` / 导入器全部消费同一模型.

---

## 审查规则 (避免重复踩坑)

1. **先跑测试再重构**: 每个 P1/P2 项改完至少跑 `test_v7_0_features`, `test_sequence_filtering`, `test_protection_groups`, `test_gui_smoke`.
2. **不与打包混做**: 发版前只做 P1; P2/P3 单独提交.
3. **保持单一真源**: 保护基 ↔ 残基 → `side_chain_prot`; 序列文本 → 唯一真源; 不要把同一事实再存一份可编辑副本.
4. **删除 > 新增**: 能删代码就不要加抽象; 新增 helper 必须至少被 2 处使用.
5. **大函数拆分看触发条件**: 只有当某函数再次被修改且测试覆盖足够时才拆; 不要为了行数好看而拆.
