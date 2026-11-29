# TOF-Impurity 彻底优化路线图

> 目标: **简洁 / 高效 / 可扩展**, 同时以 v7.0 行为为基线, 不做无测试的重构.
> 当前状态: Phase 0 已完成 (架构图 / golden tests / benchmark 基线).
> 详细欠账见 [REFACTOR_BACKLOG.md](REFACTOR_BACKLOG.md); 结构图见 [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 目标与验收

| 维度 | 目标 |
|---|---|
| 简洁 | 一个事实一个真源; 一个职责一个模块 |
| 高效 | 启动 < 1s; 默认分析 < 50ms; K=2/M=2 < 300ms |
| 可扩展 | 新 AA / 修饰 / 搜索模式 / 页面只改 1–2 个文件 |
| 稳定 | golden tests 不变; 全量测试 0 module load error |

---

## Phase 0 — 安全网 (已完成)

- `docs/ARCHITECTURE.md`：当前模块地图 + 数据流 + 关键原则。
- `tests/test_golden.py`：12 个场景冻结 v7.0 matched 输出。
- `scripts/benchmark.py` + `docs/benchmarks/v7.0.json`：启动 / 分析 / SPPS / 批量导入基线。
- 结论：K=2/M=2 subset 约 **1.4s**，主要耗在 `_gen_combo_multi_loss` 反复调用
  `_protection_sites` / `_format_site_labels`（11 万次），Phase 1 首要优化项。

---

## Phase 1 — 核心搜索拆分 (已完成 ✅)

实际落地：

- `src/tof/search/` 已建立：
  - `models.py`：`MatchCandidate` / `AnalysisResult` / `SequenceView`
  - `config.py`：`SearchConfig`，收拢 20 个 keyword + legacy/v4.9 flag 解析
  - `common.py`：`_emit_match` / 命名 / 组分数 / clamp
  - `sequence.py`：`SequenceView` 解析（Phase 3 会并入 `SequenceModel`）
  - `protection.py`：保护基位点 / 锚点 / 位点分配 / 修饰过滤
  - `generators.py`：全部组合生成器 + loss 枚举 + mass 剪枝
  - `pipeline.py`：去重 → 排序 → `AnalysisResult`
- `analyze.py` 从 **1201 行降到 305 行**，只保留 `analyze()` 编排 + 公开 API re-export。
- 性能：
  - `mod_combos` 按 mass 排序 + 二分剪枝，每个 loss 只扫容差内组合。
  - 每个 loss 预算一次 `_protection_sites`，消除内层 11 万次调用。
  - 保留原 `(mod_idx, prot_idx)` 输出顺序，golden tests 不变。
- 实测：K=2/M=2 subset **~1.4s → ~35–50ms**（直接测量）；
  `scripts/benchmark.py` 口径 ~120ms（含解析/调度开销）。
- `SearchContext` 以轻量形式落地（每 loss 的 `token_sites` + `anchor_cache`）；
  正式 dataclass 化留到 Phase 3 与统一序列模型一起做。

**验收**：golden tests 12/12 不变；目标模块全过；K=2/M=2 < 300ms 达成。

---

## Phase 2 — GUI 模块化 (已完成 ✅)

实际落地：

- `gui.py` **2108 → 21 行**，只做 `from .ui.app import App, main` + 兼容 re-export。
- 新增 `src/tof/ui/`：
  - `app.py`：根窗口 / 菜单 / 状态栏 / mixin 组合
  - `analyze.py`：杂质解析页（输入 / 结果 / 筛选 / 导出 / 导入）
  - `spps.py`：SPPS 逐 cycle 页
  - `dialogs.py`：关于 / 导出选择 / 批量导入参数 / 失败详情
  - `widgets.py`：`SearchControls`（主面板 + 批量导入共用）
  - `constants.py`：字体 / 列定义 / SPPS 模式 / 排序 key
- `SearchControls` 统一了主面板与批量导入的 3 flag + K/I/M + 模式控件。
- `gui.py` 继续 re-export `messagebox` / `filedialog` / `ttk` / `_TREE_COLS` 等旧引用，
  旧测试和外部代码不需要改 import。

**验收**：`test_gui_smoke 9/9`、`test_spps 39/39`、`test_v4_5_integration 31/31`、
`test_v6_0_features 12/12` 全过；全量 332/338 passed, 6 skipped, 0 load error。

---

## Phase 3 — 统一序列模型 (已完成 ✅)

实际落地：

- 新增 `src/tof/model/sequence.py`：
  - `SequenceModel`：主链 / 侧链 / 保护基 / N/C 端 / 质量 / `prot_scope` / `prot_label`
  - `parse_sequence()`：唯一解析入口
- `parse.py` 保留为复杂序列底层语法解析器（被 `model.sequence` 调用）。
- `search/sequence._parse_sequence_view()` 变成 `SequenceModel → SequenceView` 的薄投影。
- `spps.parse_spps()` 删除 `_parse_body` / `_token_residues` / `_split_n_term_prefix` /
  `_match_c_term`，直接消费 `parse_sequence()`。
- `input_resolver` 用 `parse_sequence()`，`ResolvedInput` 增加 `model` 字段。
- 新能力：`H-AWLG-OH`（1-letter + 端基）现在等价于 `H-Ala-Trp-Leu-Gly-OH`；
  `GFLK-NH2`、单残基、4-letter `AEEA`/`C20` 均可用。
- 新增 `tests/test_sequence_model.py`（8 项）：1/3-letter 等价、端基、保护基上下文、
  三页面同质量、错误输入。

**验收**：`test_golden 12/12`、`test_spps 39/39`、`test_sequence_model 8/8`；
全量 **332/338 passed, 6 skipped, 0 load error**。

---

## Phase 4 — 数据层单一真源 (已完成 ✅)

实际落地：

- **CSV 是唯一运行时真源**：删除 `TOF_DATA_FORCE_INLINE` / `_restore_inline_tables`；
  缺少 `data/*.csv`、header 不符、`schema_version != 2` → 抛 `DataLayerError`。
- `residues.py` / `modifications.py` 的 inline 表降为 **import 期 bootstrap**，
  程序启动后必须由 CSV 覆盖。
- CSV schema 校验：
  - `amino_acids.csv` header 固定 5 列；
  - `modifications.csv` header 固定 9 列 + `schema_version=2`；
  - 必需 section (`category` / `n_term_prefix` / `c_term_suffix` / `side_chain_prot`)；
  - 重载时整体重建分类，清掉 CSV 之外的残留。
- 删除废弃 API：`search_peptide_mod` / `search_peptide_two_mods` / `seq_aa_counts`。
- 改名：`_AA_VOCAB` / `_split_sequence`。
- 新增 `tests/test_dict_parity` 的 schema/缺失 CSV 测试；更新 inline 回退相关测试。

**验收**：全量 **340/346 passed, 6 skipped, 0 load error**；onedir 数据仍可热编辑。

---

## Phase 5 — 结果呈现与性能 (已完成 ✅)

实际落地：

- matched 候选按 Δm 分组：每组保留最佳解释 + `另 N 种` 备选。
- 新增「置信」列：`精确` = |偏差| ≤ min(0.005, 容差)，其余 `近似`。
- 表格最多显示前 200 组，状态栏提示；导出仍包含全部候选。
- 高负载（估算 ≥3000）自动走后台线程，GUI 不冻结；
  同步/后台共用 `_display_result`。
- 窗口大小/位置持久化到 `~/.tof_impurity_ui.json`。
- 新增 `tests/test_v8_1_features.py`（3 项）。

**验收**：全量 **343/349 passed, 6 skipped, 0 load error**；
后台分析手动冒烟通过（估算 7645，后台完成并回填结果）。

---

## 版本节奏

| 版本 | 内容 |
|---|---|
| v7.0 | 当前发布（Phase 0 基线） |
| v7.1 | Phase 1 + Phase 2 |
| v7.2 | Phase 3 |
| v8.0 | Phase 4（API 破坏） |
| v8.1 | Phase 5 |

---

## 不做

- 不换 Qt / Web / Electron；继续 Tkinter + 标准库。
- 不引入 ORM / 异步框架 / 插件系统。
- 不为“行数好看”拆文件；只按职责拆。
- 不在重构同一提交里改业务行为。

---

## Phase 0 产物

- `docs/ARCHITECTURE.md`
- `tests/test_golden.py`
- `scripts/benchmark.py`
- `docs/benchmarks/v7.0.json`
