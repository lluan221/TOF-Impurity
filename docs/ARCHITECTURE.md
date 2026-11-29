# TOF-Impurity 架构说明 (v9.0)

> 目的: 后续重构前先有一张“当前真实结构图”. 改代码前先确认改的是哪一层.
> 路线图见 [OPTIMIZATION_PLAN.md](OPTIMIZATION_PLAN.md); 欠账见 [REFACTOR_BACKLOG.md](REFACTOR_BACKLOG.md).

---

## 1. 模块地图

| 层 | 模块 | 职责 | 备注 |
|---|---|---|---|
| 常量/数据 | `constants.py` | 单同位素原子量、质子/水质量、默认容差 | 无依赖 |
| 常量/数据 | `residues.py` | 20 标准 + 19 非标残基 inline 表 | CSV 加载后覆盖 |
| 常量/数据 | `modifications.py` | 修饰 / N/C 端 / 侧链保护基表；保护基派生 | 唯一真源是 CSV 的 `side_chain_prot` |
| 数据层 | `data.py` | CSV 加载、schema 校验、composition/保护基自检、热编辑 | CSV 唯一运行时真源；缺 CSV → DataLayerError |
| 序列 | `sequence.py` | 序列 ↔ 质量、m/z ↔ 中性质量、`clean_sequence` 序列清洗 | `_normalize_sequence` |
| 序列 | `model/sequence.py` | **唯一序列解析入口**：`SequenceModel` + `parse_sequence` | Phase 3 |
| 序列 | `parse.py` | 复杂序列底层语法解析（N 端 / 侧链 / C 端） | 被 `model.sequence` 调用 |
| 序列 | `input_resolver.py` | “序列或分子量”统一输入解析 | 复用 `parse_sequence` |
| 序列 | `composition.py` | v8.3 自定义组合表达式 → 净质量变化 | `-C20 -2gGlu +6Glu +Ac` |
| 分析 | `plausibility.py` | v8.3 候选可能性分层 (高/中/低) + CSV priority | 0-100 分 |
| 分析 | `analyze.py` | `analyze()` 编排 + 公开 API re-export | Phase 1 后 ~305 行 |
| 分析 | `search/models.py` | `MatchCandidate` / `AnalysisResult` / `SequenceView` / `VALID_COMBO_MODES` | 数据模型 |
| 分析 | `search/config.py` | `SearchConfig`：收拢 20 个搜索参数；legacy / v4.9 flag 解析 | Phase 1 |
| 分析 | `search/common.py` | `_emit_match` / 命名 / 组分数 / clamp | 公共小函数 |
| 分析 | `search/sequence.py` | `SequenceView` 解析（aa_set / counts / ordered / 保护态） | Phase 3 会并入 `SequenceModel` |
| 分析 | `search/protection.py` | 保护基位点 / 锚点 / 位点分配 / 修饰过滤 | 保护基核心 |
| 分析 | `search/generators.py` | 组合候选生成器 + loss 枚举 + mass 剪枝; v8.3 侧链后缀/重复插入/联合组合 | Phase 1 |
| 分析 | `search/pipeline.py` | 去重 → 排序 → `AnalysisResult` | 统一收口 |
| 同位素 | `isotope.py` | 碳数 Binomial 众数 → 包络顶点 / 邻峰 | v9.0 反向用 |
| 反向分析 | `reverse.py` | FIO 库 / 多峰匹配 / 项目 runner / CSV | v9.0; 复用 data/spps/isotope |
| 分析 | `unimod.py` | Unimod SQLite 范围查询 | 可选 |
| SPPS | `spps.py` | 逐 cycle 三形式质量、序列↔结构、保护基下拉候选; v8.2 预装/先接/后接 | 复用 `parse` / `modifications` |
| 输入/输出 | `importers.py` | CSV 批量导入、参数透传 | 复用 `input_resolver` |
| 输入/输出 | `report.py` | 文本报告 / CSV / JSON 导出 / 与 M 比较 / 展开备选 / 可能性列 | `_format_candidate` 共用 |
| 入口 | `cli.py` | 交互式命令行 | 复用 `input_resolver` |
| 入口 | `ui/app.py` | 主窗口 / 菜单 / 状态栏 / mixin 组合 | `gui.py` 只做 re-export |
| 入口 | `ui/analyze.py` | 「杂质解析」页：输入 / 结果 / 筛选 / 导出 / 导入; v8.3 自定义组合/可能性/展开备选 | AnalyzeTabMixin |
| 入口 | `ui/spps.py` | 「SPPS 逐 cycle」页 | SppsTabMixin |
| 入口 | `ui/clean.py` | 「序列清洗」页 (v8.2) | CleanTabMixin |
| 入口 | `ui/reverse.py` | 「FIO 反向比对」页 (v9.0) | ReverseTabMixin |
| 模板 | `docs/fio_template/` | FIO 项目输入模板 | project.ini + peaks.csv |
| 入口 | `ui/dialogs.py` | 关于 / 导出选择 / 批量导入参数 / 失败详情 | DialogsMixin |
| 入口 | `ui/widgets.py` | `SearchControls`（主面板 + 批量导入共用） | Phase 2 |
| 入口 | `ui/constants.py` | 字体 / Treeview 列 / SPPS 模式 / 排序 key | Phase 2 |

> `gui.py` 现在只有 ~20 行：`from .ui.app import App, main` + 兼容 re-export。

---

## 2. 数据流

```
用户输入 (序列 / 分子量 / m/z / charge)
        │
        ▼
input_resolver.resolve_sequence_or_mass()
        │  complex → parse_complex_sequence() → 完整原文 + total_mass
        │  simple  → sequence_mass()          → 归一化 3-letter + mass
        │  mass    → float
        ▼
analyze() ─ search 包编排 ─────────────────────────────────────┐
        │                                                      │
        ├─ 校验数值边界 (theo/mz/tol/ppm/charge)                │
        ├─ observed_neutral = z*mz - z*proton                   │
        ├─ delta_m = observed_neutral - theoretical_mass        │
        ├─ eff_tol = max(tol_da, ppm * M / 1e6)                 │
        ├─ seq_view = _parse_sequence_view(sequence)            │
        │     ├─ aa_set / aa_counts / ordered                  │
        │     ├─ side_protection / side_chains                  │
        │     └─ prot_scope / prot_label                        │
        │                                                      │
        ├─ 1. 产品峰 (|Δm| ≤ tol)                                │
        ├─ 2. 单 AA 添加 / 缺失 (含重复缺失)                      │
        ├─ 3. 小分子修饰 (ALL_MODIFICATIONS + 序列/保护态过滤)     │
        ├─ 3.5 Unimod (可选)                                    │
        ├─ 4. Combo:                                           │
        │     · single_aa_mod (AA ± 1 mod)                     │
        │     · multi_mod (2~M mods)                           │
        │     · two_aa (双 AA 异号)                             │
        │     · multi_loss (1..K 缺失 ± 1..M mods)              │
        │     · insertion (1..I 插入)                           │
        │                                                      │
        ▼                                                      │
_finalize_result()                                             │
        ├─ 去重 (name, mass_delta)                              │
        ├─ 排序 (matched → 组分数 → |deviation|)                 │
        └─ AnalysisResult                                      │
        │                                                      │
        ▼                                                      │
report / GUI / CLI / export ◄──────────────────────────────────┘
```

### 2.1 搜索开关的两条路径

- **v4.9 路径（GUI / CLI / 批量导入默认）**：
  `search_aa_loss` / `search_aa_insertion` / `search_byproduct` 任一非 None 即启用。
  - 缺失：`aa_loss_count` (K≤) + `aa_loss_mode` (`subset` / `truncation`)
  - 插入：`aa_insertion_count` (I≤)
  - 副产物：`byproduct_max_count` (M≤)
- **legacy 路径（旧 API / 旧批量 CSV 的 `combo_mode`）**：
  `off` / `single` / `mixed` / `aggressive` / `multi_loss` → 映射到 5 个旧 flag。
- `search_peptide_mod` / `search_peptide_two_mods` 已废弃（v7.0 删除 2/3/4 肽字典），保留仅为 API 兼容。

### 2.2 FIO 反向数据流 (v9.0)

```text
序列 + fio_cycle + 保护基/二肽块标注
        │
        ├─ parse_sequence / spps_cycles 对账 (母体 = Fmoc + C 端 k 残基)
        ▼
build_library()
        ├─ 主峰 / Fmoc 截短 / 游离或 Ac 截短
        ├─ 缺失 1..4 (含 [二肽块])
        ├─ endo 1..2 (不同位置各相邻重复一次)
        ├─ DKP (相邻二肽)
        └─ 侧链残留 (+44/+56/+252/+80 ...)
        ▼
match_peaks()
        ├─ apex 顶点 + isotope_window 邻峰
        ├─ 先按 charge 提示; 无结果放开 1..5, 标 charge_flag=opened
        ├─ H/Na/K 加合物
        └─ 0.02 Da, 按 isotope_rank / 缺陷数 / 误差排序
        ▼
GUI Treeview / reverse_results.csv
```

---

## 3. 关键设计原则

### 3.1 序列文本是唯一真源
- 表格 / 下拉框的改动必须写回序列文本再重算，不要另存内存 override。
- 保护基、侧链残基、端基都以文本为准。
- `Free` 哨兵表示“该残基显式不加保护基”。

### 3.2 保护基 ↔ 残基唯一真源
- 真源 = `data/modifications.csv` 的 `side_chain_prot.applies_to`。
- 加载后自动派生：
  - 正向 `X residue`（类别 `保护基残留`）
  - 负质量 `X 丢失`（类别 `保护基丢失`）
- SPPS 下拉候选与 analyze 候选都读同一张表。
- 解析时按**序列实际保护态**过滤：
  - 无保护基序列不出任何 `X 丢失`；
  - `Lys(ivDde)` 只出 ivDde；
  - 多保护基必须能分到不同残基位点。

### 3.3 候选生成 → 统一收口
- 生成器只负责“产生候选”，不在内部排序/去重。
- `_finalize_result()` 统一做：
  1. `(name, mass_delta)` 去重；
  2. 排序：`matched` → 组分数 → `|deviation|`；
  3. 写 `summary` / `AnalysisResult`。
- 新增搜索模式时，只加一个生成器 + 在调度处接一个 flag。

### 3.4 数据层热编辑
- 改 `data/amino_acids.csv` / `data/modifications.csv` → 重启程序 → 自动重建。
- onedir 用户改 `_internal/data/` 下的 CSV，无需重新打包。
- 启动时做两类自检：
  - `isotope_warns`：composition 反推质量 vs 表值；
  - `prot_warns`：保护基 residue/loss 的 applies_to vs `side_chain_prot`。

---

## 4. 候选类别

| 类别 | 生成器 | 说明 |
|---|---|---|
| `产品` | inline | 主峰 |
| `单氨基酸-添加` / `缺失` / `重复缺失` | inline | `+Ala` / `-Ala` / `-2Gly` |
| `修饰-<类别>` | inline | 氧化 / 盐加合物 / 保护基残留 / 保护基丢失 / ... |
| `组合修饰` | `_gen_combo_single_aa_mod` | `+/-AA + 1 mod` |
| `组合修饰-多修饰` | `_gen_combo_multi_mod` | 2~M 个 mod |
| `组合修饰-双AA` | `_gen_combo_two_aa` | `-Ala +Gly` |
| `组合修饰-多缺失` | `_gen_combo_multi_loss` | 1..K 缺失（无 mod） |
| `组合修饰-多缺失+多修饰` | `_gen_combo_multi_loss` | 1..K 缺失 + 1..M mod |
| `组合修饰-多插入` | `_gen_combo_insertion` | 1..I 插入 |

---

## 5. 扩展点

| 想加什么 | 改哪里 | 是否需要重打包 |
|---|---|---|
| 新氨基酸 | `data/amino_acids.csv` | 否 |
| 新修饰 | `data/modifications.csv` 的 `category` 行 | 否 |
| 新保护基 | `data/modifications.csv` 的 `side_chain_prot` 行（正向/丢失自动派生） | 否 |
| 新 N/C 端基 | `data/modifications.csv` 的 `n_term_prefix` / `c_term_suffix` 行 | 否 |
| 新反向侧链产物 | `reverse._REVERSE_PRODUCTS` (目前 SO3 只在这里) | 否 |
| 新加合物 | `reverse.ADDUCT_MASSES` | 否 |
| 同位素全卷积 | `isotope.py` (目前碳数众数近似) | 否 |
| 新搜索模式 | `search/generators.py` 加生成器 + `SearchConfig` flag + `analyze()` 调度 | 是 |
| 新 UI 页面 | `gui.py`（Phase 2 后 `ui/`） | 是 |
| 新导出格式 | `report.py` | 是 |

---

## 6. 当前热点 / 已知问题

| 位置 | 行数 | 问题 | 计划 |
|---|---:|---|---|
| `ui/analyze.py` | 800 | 输入 / 结果 / 筛选 / 导出 / 导入集中在一个 mixin | 后续可按需再拆 |
| `ui/dialogs.py` | 471 | 关于 / 导出 / 批量导入 / 失败详情 | 稳定后按需拆 |
| `search/generators.py` | 379 | `_gen_combo_multi_loss()` 仍是最大单函数 | 后续按需再拆 |
| `analyze.py` | 305 | 只保留 `analyze()` 编排 + re-export | 稳定 |
| `model/sequence.py` | ~230 | 唯一序列入口；`parse.py` 仍是复杂语法底层 | Phase 3 已完成 |
| `modifications.py` + `data.py` | — | ✅ v8.0 已改为 CSV 唯一运行时真源；inline 仅作 import 期 bootstrap | 完成 |
| `_show_about()` | ~161 | 版本历史硬编码 | P2-6 数据驱动（未做） |

> Phase 1 已把 K=2/M=2 subset 从 ~1.4s 降到 ~35–50ms（直接测量），
> 手段是 `mod_combos` 按 mass 排序 + 二分剪枝 + 每 loss 预算保护基位点。

---

## 7. 测试与基准

```bash
python run_all_tests.py            # 全量
python tests/test_golden.py        # v7.0 行为基线
python scripts/benchmark.py --baseline docs/benchmarks/v7.0.json
```

- `test_golden.py` 冻结代表性场景的 matched 输出；有意改行为时才更新。
- `scripts/benchmark.py` 记录启动 / 默认分析 / K=2/M=2 / truncation / SPPS / 批量导入。
- v7.0 基线：`docs/benchmarks/v7.0.json`。
- Phase 1 后基线：`docs/benchmarks/v7.0-after-phase1.json`（K=2/M=2 ~120ms 基准口径，
  直接测量 ~35–50ms）。

---

## 8. 相关文档

- [OPTIMIZATION_PLAN.md](OPTIMIZATION_PLAN.md) — 分阶段优化路线图
- [REFACTOR_BACKLOG.md](REFACTOR_BACKLOG.md) — 已做 / P2 / P3 欠账
- [CODE_REVIEW_CHECKLIST.md](CODE_REVIEW_CHECKLIST.md) — 自审清单
- [DATA_LAYER.md](DATA_LAYER.md) — CSV schema 与维护
- [PROTECTION_GROUP_SUPPORT.md](PROTECTION_GROUP_SUPPORT.md) — 保护基语法/映射
