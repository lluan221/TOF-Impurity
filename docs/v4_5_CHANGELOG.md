# TOF-Impurity Changelog (v4.5~v9.0)

> **最新版本**: v9.0 (2026-11-26, 发版) — FIO 反向比对
> **上一版本**: v8.3 (2026-11-24, 已发版); v8.1 (2026-11-18, 已发版)

---

## v9.0 (2026-11-26, 发版) — FIO 反向比对

- **反向库**: `src/tof/reverse.py::build_library(sequence, fio_cycle)`.
  FIO 样品 = 某 cycle 偶联后树脂 (TFA 裂解后侧链保护基已脱, N 端带 Fmoc);
  母体 = Fmoc + C 端 k 个残基. 库含: 主峰 / Fmoc 截短 / 游离或 Ac 截短 /
  缺失 1~4 (含 `[二肽块]`) / endo ≤2 (不同位置各相邻重复一次) / DKP / 侧链残留.
- **侧链规则**: Ser/Thr/Tyr/Hyp → +56; Boc 位点 → +44 和 +56;
  Arg/Cit(Pbf) → +252 和 +80 (SO3 反向专用, 不改进全局 modifications.csv).
- **包络顶点**: `src/tof/isotope.py` 用碳数 Binomial 众数
  `floor((n_C+1)*0.0107)` 算 apex; 7 肽 M / 20 肽 M+1 / 40 肽 M+2;
  匹配 apex ± `isotope_window` 邻峰.
- **多峰匹配**: `match_peaks`; 先按 peaks.csv 的 charge, 匹配不到放开 1..5
  并标 `charge_flag=opened`; H/Na/K 加合物; 0.02 Da 默认;
  同质量成因合并 (`-Ser` = 上一 cycle 的 Fmoc 截短).
- **输入/输出**: `docs/fio_template/` (project.ini + peaks.csv + 示例);
  GUI 新页签「FIO 反向比对」; `python -m tof.reverse <项目目录>` 批量;
  `export_matches_csv`.
- **性能**: 组合枚举改为预计算标量 mass/carbon, 只有代表性条目构造 composition;
  n=20 0.12s / n=30 0.49s / n=50 16s → 标量路径 4.3s →
  `max_combinations=120k` 让 n>40 自动 K=3.
- **全量测试**: **418/424 passed, 6 skipped (xlsm 缺 pywin32), 0 module load error**.
- **GUI 模板入口 (打包补丁)**: 页面新增「生成项目模板...」「载入示例」;
  exe 顶层随包 `fio_template/`; 解决「载入项目」找不到模板 /
  模板 peaks.csv 只有表头看起来像"没有模板"的问题.
- **golden 基线**: v8.3.1 的 +44 精确质量使 K2/M2 候选 365→356、匹配 266→257;
  本次一并更新 `tests/test_golden.py` (v8.3.1 未跑全量所以一直没发现).
- **实现中修正**:
  1. 二肽块缺失被 size 惩罚到 65 → 块固定 75.
  2. 带表头 + 无表头 2 列混在同一段文本不支持 → 解析器保持严格, 测试拆开.
  3. n=50 建库 16s → 标量快速路径 + 组合上限.
  4. `-Ser` 与 Fmoc 截短质量差 0.0001 → 去重键 0.001 Da.
  5. 新增页签让 `len(tabs)==3` 断言失败 → 改为"包含"断言.
  6. `__init__` 提前 import reverse → `python -m tof.reverse` runpy 警告 →
     不在包 `__init__` 导出.
  7. 导入项目模板只藏在内置 docs → exe 顶层 + 「生成项目模板」「载入示例」两个按钮.
- **产物**: `releases/v9.0-onedir/` (24 MB, 959 项) + `releases/v9.0-onedir.zip` (11 MB);
  源码包 `TOF-Impurity-v9.0-source.zip` (143 文件, 0.60 MB);
  入口 `TOF-Impurity-v9.0.py` / spec `TOF-Impurity-v9.0-onedir.spec`;
  exe 冒烟启动 8s 存活; `_internal/docs/fio_template/` 随 exe 包.
- **备份**: `archive/2026-11-25-v8.3.1-pre-reverse/`.

---

## v8.3.1 (2026-11-25, 已发版) — +44 归因 / 精确质量审计 / 清洗页可编辑

- **+44 杂质归因**: 原 `Carbon dioxide adduct (+CO2)` 的 44.0095 是 **CO2 平均分子量**;
  改为 `Boc deprotection incomplete (+CO2 carbamate)` = **43.98983** (单同位素 CO2),
  类别 保护基残留, priority 70 (高), applies_to 留空 = 所有游离胺
  (N 端 / Lys / Orn / His / Trp); 描述并入 Trp 氨基甲酸酯 (Yang2016 Ch3.1).
- **精确质量审计** (149 行修饰 + 44 行残基, 全部按 composition × ATOMIC 反推):
  · 残基 0 偏差; 修饰中唯一平均质量就是上述 +44.
  · 修 `-NHCH3` composition `H:4` → `H:3` (质量 13.03165 本身正确, 属 composition 笔误).
  · 为 TFA / Acetate / Formate / Fmoc fluorene / Carbamylation / Glycation 补 composition;
    Acetate 59.0139 → 59.01331 (= C2H3O2 单同位素).
  · `_isotope_self_check` 扩展到 n_term_prefix / c_term_suffix / side_chain_prot 三段
    (此前只查 category 段, `-NHCH3` 的笔误漏检). 自检结果 0 警告.
  · 铵加合物 18.0338 → **17.02656** (+NH3): 工具算 Δm 时已扣质子, [M+NH4]+ 的
    表观中性差是 +NH3, 与 xlsm 文档 +17.0265 一致.
  · `Glycation (+C2H2O)` 58.0055 实为 **C2H2O2**; 更名
    `Glycation (CML +C2H2O2)`, 归入「糖化」类别.
- **产物**: `releases/v8.3.1-onedir/` + `releases/v8.3.1-onedir.zip` (951 项, 10.1 MB);
  入口 `TOF-Impurity-v8.3.1.py` / spec `TOF-Impurity-v8.3.1-onedir.spec`;
  exe 冒烟启动 6s 存活; 源码包 `TOF-Impurity-v8.3.1-source.zip`.
- **序列清洗页**: 结果框改为可编辑; 「清洗并作为杂质解析」读取手工修正后的文本
  (结果框为空才回退到清洗原文). 新增 GUI 回归测试.

---

## v8.3 (2026-11-24, 已发版) — 自定义组合 / 降噪 / 侧链与重复插入

### 自定义组合 (A)

- 新模块 `src/tof/composition.py`：`-C20 -2gGlu +6Glu +Ac` → 自动算净 Δ，
  不要求用户手写分子量。
- 支持 AA / 保护基 token / 常见修饰别名；计数 `2Glu`、`2*gGlu`、`C20*2`；
  以数字开头的 token (`2BrZ`) 不会被误拆成 `2 × BrZ`。
- `analyze(..., custom_composition=...)` + GUI 输入框；自定义候选置顶，可能性=100。
- 支持侧链/非标残基 token，用户可精确表达 `-C20-Glu-Glu +6Glu +Ac`。

### 展开备选 (B)

- `result_to_grouped_rows(..., expand_alternatives=True)`：每个候选一行，
  增加「组」列 (`1` / `1-备`)，不再折叠成 `（另 N 种: ...）`。
- GUI 过滤栏「展开备选」默认勾选；可切回合并视图。

### 可能性分层 (C)

- `MatchCandidate.plausibility` (0-100)：高≥70 / 中40-69 / 低<40。
- 规则覆盖：连续截断/单缺失/常见修饰高分；非连续缺失、多组合、卤代
  `2BrZ`/`ClZ`/`ClTrt`/`Tyr chlorination` 等低分。
- `data/modifications.csv` 新增可选第 10 列 `priority`（0-100，空=代码默认）；
  旧 9 列 CSV 仍可加载。
- GUI 新增「可能性」列 + 「可能性」过滤（默认 高+中；「全部」可看低分）。
- 组内最佳解释先看可能性，再看组分数/偏差；报告/CSV/JSON 同步输出可能性。

### 侧链与重复插入 (D)

- 侧链片段缺失：按锚点→远端枚举后缀 (`-C20` / `-gGlu-C20` / ...)，
  可与现有修饰 (Ac) 组合；GUI 独立复选框。
- 重复插入：`aa_insertion_mode="count"`，同一残基可重复
  (`+2Glu`/`+4Glu`/`+6Glu`)，上限 12；可与 ≤M 个修饰组合。
- 联合组合：缺失 + 重复插入 + ≤1 个常见修饰
  (如 `-C20-Glu-Glu +6Glu +Ac`)，GUI「联合组合」复选框默认关。
- 用户案例验证：`H-Lys(C20-Glu-Glu)-Phe-OH` + `-C20-Glu-Glu +6Glu +Ac`
  可由联合组合自动命中（可能性=中，默认过滤可见）。

### Debug (2026-11-23 完整自审)

- **CSV priority 打不到分**：`plausibility.MODIFICATION_PRIORITY` 原来是独立空 dict，
  CSV 填的是 `modifications.MODIFICATION_PRIORITY` → 用户改 priority 不生效
  （被 OVERRIDES 的 2BrZ/Ac 值掩盖）。改为共享同一个 dict，并加测试钉住。
- **批量导入漏参数**：弹窗只用 K 上限 5、且没传 `aa_insertion_mode` /
  `search_side_chain_loss` / `search_cross_combo`；已补齐（count 模式 I≤12），
  并加弹窗端到端测试。
- **具体条目 priority 被 token priority 覆盖**：CSV 同时写了 `Boc residue` 和
  `Boc` 时，派生逻辑会用 token 覆盖具体条目；改为具体条目优先。
- **按位置模式 I 仍显示到 12**：切回按位置后下拉自动回到 1..5，避免"选 6
  实际按 5 算"的静默截断。
- **联合组合候选爆炸**：31 残基基准 0.38s / 1547 候选；限制为最多 1 种重复残基后
  0.065s / 296 候选，用户案例仍命中。
- **测试 `_reload()` 产生 stale module**：全量跑时 CSV priority 测试用了旧模块的
  dict/函数；改为在测试函数内 import 当前模块。
- **独立复审 12 项**（已全部处理）：
  · 自定义组合 normalized 不能回读 (`+2*2BrZ`) → 正则支持数字开头 token；
  · 纯质量 + truncation 静默返回空 → 回退到类型子集；
  · 联合组合 K=2 的非连续缺失被忽略 → 按 K≤2 枚举主链缺失；
  · 批量导入行内 `combo_mode` / `custom_composition` 被弹窗默认吞掉 → 行内优先；
  · `_sync_state_from_last` 不更新 `state.sequence` → 补上；
  · `_candidate_component_count` 漏算 `-C20-Glu-Glu +6Glu + Ac` → 统一 tokenizer；
  · “组”列按字符串排 (`1,10,2`) → 按数字+备选；
  · 展开模式备选先吃 200 行预算 → 先保证每组最佳行；
  · 改序列不刷新候选数估算 → `var_seq` trace + 初始估算；
  · 默认“高+中”隐藏 Unimod/低分匹配且无提示 → 状态栏显示“N 条匹配被过滤隐藏”；
  · CLI 新参数没有 prompt → 补重复插入/侧链/联合组合/自定义组合提示；
  · 重复插入只枚举序列已有残基 → UI 明确提示，任意残基走自定义组合。
- **清空历史后表格复活**：`_clear_filter` 的 trace 从 `_last_result` 重建；
  清空前先 `_last_result=None`。
- **新列撑大窗口**：`winfo_reqwidth` 1551 > 1536；缩列宽 + 缩短提示，
  并给结果表加水平滚动条。

### 测试

- 新增 `tests/test_v8_3_features.py`（32 项）。
- **全量 398/404 passed, 6 skipped (xlsm 缺 pywin32), 0 module load error**。
- 额外：批量导入 count 模式、GUI 自定义组合、GUI 侧链/联合组合、
  GUI 展开/可能性过滤均已覆盖。

### 发布

- 入口 `TOF-Impurity-v8.3.py`；spec `TOF-Impurity-v8.3-onedir.spec`。
- 产物 `releases/v8.3-onedir/` (24M) + `releases/v8.3-onedir.zip` (10.3M, 951 项)。
- exe 启动冒烟：6s 存活。

### 备份

- `archive/2026-11-23-v8.2-pre-ABCD/`（A-D 前源码/数据/文档/测试）。
- 发版产物：`releases/v8.3-onedir/` + `releases/v8.3-onedir.zip`。

---

## v8.2 (2026-11-23, 已并入 v8.3) — 序列清洗 / SPPS 侧链连接方式 / 与 M 比较

### 与 M 比较

- 结果表新增「与 M 比较」列：`M` / `M+42.0106` / `M-18.0106`（M = 理论母体质量）。
- 复制 TSV、单次/合并 CSV、JSON、文本报告同步增加该字段；
  JSON 另加 `observed_m_compare`（实测峰相对 M）。
- 状态栏显示 `M = ... Da | 实测峰 M±x`；匹配逻辑不变。

### SPPS 侧链连接方式

- `spps_cycles(..., side_chain_mode=...)` 支持三种模式：
  - `preassembled`（预装，API 默认，保持 v8.1 行为）：整段侧链计入锚点 cycle；
  - `stepwise`（先接）：锚点偶联后，侧链逐段接，每段一行；
  - `post`（后接，GUI 默认）：主链全部完成后，再按锚点 C→N 逐段接侧链。
- 先接/后接时锚点侧链官能团先带保护基，第一段侧链接上时减掉；
  三种模式的**终产物质量一致**。
- 表格新增侧链步骤行（`侧1:AEEA` 等）；`SppsCycle` 增加
  `kind / main_idx / side_step / fragment_start / side_attached`。
- 「填入杂质解析」支持部分侧链；侧链步骤行不能直接改保护基（在锚点行改）。
- CSV 增加「步骤 / 锚点 / 侧链连接方式」列。

### 序列清洗（新标签页）

- 新增「序列清洗」页：粘贴 → 清洗 → 复制 / **清洗并作为杂质解析序列**。
- `clean_sequence()`：去掉希腊字母（α/β/γ ...）、英文写法
  （alpha/beta/gamma ...）、位置编号（`(1-13)` / `1-42` / `(4)`）。
- 保留：`Ac-/des-/D-/L-`、括号内真实侧链、小数（分子量）、
  残基内数字（`C20` / `H2N` / `2BrZ`）。
- 多行逐行清洗；「清洗并作为杂质解析序列」取第一条非空结果。

### 测试 / 文档

- 新增 `tests/test_v8_2_features.py`（22 项）。
- 定向回归：`test_spps` / `test_v6_0_features` / `test_v4_4_features` /
  `test_v4_5_integration` / `test_v4_7_features` / `test_v4_8_features` /
  `test_v4_9_features` / `test_public_api` / `test_golden` / `test_gui_smoke` /
  `test_v8_1_features` / `test_sequence_model` / `test_dict_parity` /
  `test_load_csv` + 新模块，共 **231 项通过**；全量待用户验收。
- 版本号/打包暂未改（仍为 v8.1 产物），发版时再升。

---

## v8.1 (2026-11-18) — 结果呈现与性能

### 结果表

- matched 候选按 Δm 分组：每组保留最佳解释 + `另 N 种` 备选；
- 新增「置信」列：`精确` = |偏差| ≤ min(0.005, 容差)，其余为 `近似`；
- 表格最多显示前 200 组，状态栏提示「表格显示前 200 组」；导出仍包含全部候选。

### 性能 / UX

- 高负载（候选数估算 ≥3000）自动走后台线程，GUI 不冻结；
  同步/后台共用 `_display_result`，结果顺序与状态栏一致。
- 窗口大小/位置持久化到 `~/.tof_impurity_ui.json`（关闭时保存，启动时恢复并 clamp 到屏幕）。
- 新增 `tests/test_v8_1_features.py`（3 项）：置信层 / 同质量分组 / 显示上限。

### 验收

- 全量 **343/349 passed, 6 skipped, 0 module load error**。
- 后台分析手动冒烟：长序列 K=3/M=2，估算 7645，后台完成并回填 30 行未匹配。

### 发布

- 入口 `TOF-Impurity-v8.1.py`；spec `TOF-Impurity-v8.1-onedir.spec`。
- 产物 `releases/v8.1-onedir/` (24M) + `releases/v8.1-onedir.zip` (10.3M, 993 项)。
- exe 冒烟: 启动 6s 存活。

### 重打包 (2026-11-18)

- 修复中文 CSV 乱码：`data/amino_acids.csv` 及打包内 `_internal/data/amino_acids.csv`
  统一加 UTF-8 BOM（Excel/WPS 可直接打开）。
- 批量导入模板加入包内：`batch_import_template.csv`（exe 同级）+
  `_internal/docs/batch_import_template.csv`；同样带 BOM。
- 覆盖重打 `releases/v8.1-onedir/` 与 `releases/v8.1-onedir.zip`（993 项）。

---

## v8.0 (2026-11-18) — 数据层单一真源 (API 破坏)

### 行为变化

- **CSV 是唯一运行时真源**：
  - 删除 `TOF_DATA_FORCE_INLINE` / `_restore_inline_tables`；
  - 缺少 `data/amino_acids.csv` / `data/modifications.csv` → `DataLayerError`；
  - header 不符、`schema_version != 2`、缺少必需 section → `DataLayerError`。
- `residues.py` / `modifications.py` 的 inline 表降为 **import 期 bootstrap**，
  程序启动后必须由 CSV 覆盖，不再静默回落。
- 删除废弃 API：
  - `analyze(search_peptide_mod=...)` / `search_peptide_two_mods=...`；
  - `_gen_combo_multi_loss(seq_aa_counts=...)`。
- 改名：
  - `_PEPTIDE_VOCAB` → `_AA_VOCAB`；
  - `_peptide_components` → `_split_sequence`。

### Schema 校验

- `amino_acids.csv`：header 固定 5 列
  `code_3, code_1, name, mass_mono, composition`。
- `modifications.csv`：header 固定 9 列 + `schema_version=2`。
- 必需 section：`category` / `n_term_prefix` / `c_term_suffix` / `side_chain_prot`。
- 重载时整体重建分类，清掉 CSV 之外的残留。

### 测试

- `tests/test_dict_parity.py` 重写为 CSV-only：8 项，含缺失 CSV / 坏 header /
  坏 schema_version 的 `DataLayerError` 断言。
- `tests/test_load_csv.py` / `test_protection_groups.py` / `test_v6_0_features.py`
  移除 inline 回退用例。
- 全量 **340/346 passed, 6 skipped, 0 module load error**。

### 发布

- 入口 `TOF-Impurity-v8.0.py`；spec `TOF-Impurity-v8.0-onedir.spec`。
- 产物 `releases/v8.0-onedir/` (24M) + `releases/v8.0-onedir.zip` (10.27M, 990 项)。
- exe 冒烟: 启动 6s 存活；`_internal/data/modifications.csv` 含 133 条修饰。

---

## v7.2 (2026-11-18) — 统一序列模型

### 结构

- 新增 `src/tof/model/sequence.py`：
  - `SequenceModel`：主链 / 侧链 / 保护基 / N/C 端 / 质量 / `prot_scope` / `prot_label`
  - `parse_sequence()`：唯一序列解析入口
- `parse.py` 保留为复杂语法底层解析器；`model.sequence` 负责端基剥离、简单序列归一化。
- `search/sequence._parse_sequence_view()` → `SequenceModel → SequenceView` 薄投影。
- `spps.parse_spps()` 删除 `_parse_body` / `_token_residues` / `_split_n_term_prefix` /
  `_match_c_term`，直接消费 `parse_sequence()`。
- `input_resolver` 用 `parse_sequence()`；`ResolvedInput` 增加 `model` 字段。

### 能力

- `H-AWLG-OH`（1-letter + 端基）与 `H-Ala-Trp-Leu-Gly-OH` 等价。
- `GFLK-NH2`（1-letter + C 端后缀）可直接解析。
- 单残基 `K` / `Lys`、4-letter `AEEA` / `C20` 统一走同一入口。
- `parse_sequence()` 对 `-HN2` 笔误、未知残基、空输入给明确 `ValueError`。

### 验收

- 新增 `tests/test_sequence_model.py`（8 项）。
- `test_golden 12/12`、`test_spps 39/39`、`test_sequence_filtering 21/21`。
- 全量 **340/346 passed, 6 skipped, 0 module load error**。

### 发布

- 入口 `TOF-Impurity-v7.2.py`；spec `TOF-Impurity-v7.2-onedir.spec`。
- 产物 `releases/v7.2-onedir/` (24M) + `releases/v7.2-onedir.zip` (10.27M, 990 项)。
- exe 冒烟: 启动 6s 存活；`_internal/data/modifications.csv` 含 133 条修饰。

---

## v7.1 (2026-11-18) — 核心搜索拆分 + GUI 模块化

### Phase 1 核心搜索拆分

- `analyze.py` **1201 → 305 行**; 新增 `src/tof/search/`:
  `models` / `config` / `common` / `sequence` / `protection` / `generators` / `pipeline`.
- `SearchConfig` 收拢 20 个搜索参数; `analyze()` 保留原签名 + 公开 API re-export.
- 性能: `mod_combos` 按 mass 排序 + 二分剪枝; 每 loss 预算保护基位点;
  K=2/M=2 subset **~1.4s → ~35–50ms** (直接测量; benchmark 口径 ~120ms).
- 行为不变: golden 12/12.

### Phase 2 GUI 模块化

- `gui.py` **2108 → 21 行**; 新增 `src/tof/ui/`:
  `app` / `analyze` / `spps` / `dialogs` / `widgets` / `constants`.
- `ui.widgets.SearchControls` 统一主面板与批量导入的 3 flag + K/I/M + 模式控件.
- `gui.py` 继续 re-export 旧 `messagebox` / `filedialog` / `ttk` / `_TREE_COLS` 等引用.
- GUI 测试: `test_gui_smoke 9/9`, `test_spps 39/39`, `test_v4_5_integration 31/31`,
  `test_v6_0_features 12/12`.

### 发布 (2026-11-18)

- 入口 `TOF-Impurity-v7.1.py`; spec `TOF-Impurity-v7.1-onedir.spec`.
- 产物 `releases/v7.1-onedir/` (24M) + `releases/v7.1-onedir.zip` (10.3M, 990 项).
- exe 冒烟: 启动 6s 存活; `_internal/data/modifications.csv` 含 133 条修饰.
- 全量验收: **332/338 passed, 6 skipped, 0 module load error**.

---

## v7.0 (2026-11-18) — 流程降噪重构

用户要求「再梳理整个流程, 去掉不合理的地方」. 重点解决: 三/四肽同质量重复、
保护基 ↔ 残基两套映射不一致、每次解析大量杂信号.

### 正确性问题清单

| # | 模块 | 描述 | 修复 |
| --- | --- | --- | --- |
| 81 | analyze.py / peptides.py | 2/3/4 肽字典按残基组成建表: 4 肽 111,930 条, 但只有 15,333 个唯一质量 (96,597 条同质量重复). 且 legacy 模式无条件执行 — `combo_mode="off"` 仍返回 246,909 个候选, 耗时 1.6s | 删除 `peptides.py` / `PEPTIDE_DBS` / 两个肽段生成器; 多残基缺失/插入统一由 K/I 覆盖. `off` 候选 246,909 → 174, 耗时 1.6s → 0.002s |
| 82 | data.py / modifications.py | 保护基 ↔ 残基存在两套 applies_to: `保护基残留` 行 (杂质解析) vs `side_chain_prot` 行 (SPPS 下拉), 实测 21 处错配 (Boc/tBu/Fmoc/Dde/Z/...); Z/OMe/OEt/OBzl/OtBu 没有正向 residue 条目 | 以 `side_chain_prot` 为唯一真源, 加载后统一覆盖 `X residue` / `X 丢失` 的 applies_to; 自动补齐 4 个缺失正向条目 (OMe/OEt/OBzl/OtBu; Z 用历史别名 `Z (Cbz) residue`) (129 → 133); 新增 `_protection_consistency_check()` 启动自检 |
| 83 | analyze.py | 「保护基丢失」只按序列 AA 集合过滤, 不看序列实际写了什么保护基. `H-Ala-Lys-Cys-OH` (无保护基) 在 Δ=-206.13 仍命中 `ivDde 丢失`; `Cys(Trt)` 还会冒出 `Acm/StBu/Alloc 丢失` | 新增序列上下文过滤: 有序列时, `X 丢失` 只对文本里实际出现的 X (侧链或 N 端) 生成; `X residue` 只在存在空闲且可被 X 保护的位点生成; 无序列 (只给分子量) 保持盲搜 |
| 84 | analyze.py | 同一候选被多个生成器重复产出: `-Ala + Acm residue` 同时来自 `组合修饰` 和 `组合修饰-多缺失+多修饰`; `-Ala` 同时来自单 AA 缺失和多缺失 | `_finalize_result` 按 `(name, mass_delta)` 去重, 保留先出现的更具体条目 |
| 85 | importers.py / gui.py | 批量导入对话框的 7 个勾选参数被 `ImportRow` 静默忽略; 复杂序列经 `resolve_sequence` 被压成 `-`.join(main_chain), 保护基上下文丢失; 「多肽段 / 双肽+双修饰」已无实现 | 批量导入改为 v4.9 3-flag (缺失 K+模式 / 插入 I / 副产物 M) 并真正传给 `analyze`; 保留完整序列文本; 删除旧多肽段勾选 |
| 86 | analyze.py | `_gen_combo_multi_loss` 的 `seq_aa_counts` 参数从未使用; subset 按残基**种类**枚举, 不尊重重复个数 (序列只有 1 个 Gly 仍可能丢 2 个) | 有序列时改为按**位置**枚举 (`_enum_positional_subset_losses`), 天然尊重计数; 同组成按 `(name, mass)` 去重; 无序列才退回类型子集 |
| 87 | analyze.py | 排序用的 `_candidate_component_count` 只数 `" + "`, 把 `-Lys -Fmoc -ivDde` 这样的 3 组分丢失误算成 1 个组分, 可能排到单组分正确答案前面; subset 还会同时产出 `-Leu, His` / `-His, Leu` 两种顺序 | 组分数同时统计 `" + "` / `" -"` / `", "`; subset 丢失名按残基名排序规范化 |
| 88 | analyze.py | `applies_to` 过滤只能保证"某处有空位", 不能保证多个保护基不抢同一个位点: 只有 N 端的 GAG 仍会生成 `+Boc +Fmoc`; `-Lys + Boc` 在 Ac- 封端且 Lys 是唯一位点时也不应生成 | 新增 `_protection_sites` / `_sites_feasible`: 多保护基做小型回溯分配不同位点; 单 AA 组合先扣除缺失残基再判断; 描述标出锚点 |

### 行为变更

- 保护基候选的描述会标出对应残基位置 (如 `Boc residue（Lys2）`、
  `ivDde 丢失（Lys2）`), 避免看到 +100.05 却不知道挂在哪个氨基酸上.
- 保护基残留只在**空闲位点**存在时生成; 多保护基组合必须能分到**不同**残基位点
  (例如只有 N 端的 GAG 不能同时 `+Boc +Fmoc`; GAGK 可以 Boc→Lys4、Fmoc→N 端).
  组合候选的描述也会标出锚点 (如 `-Lys + Boc residue（Boc: N 端）`).
- 默认缺失模式仍为 `subset` (面向 SPPS), GUI 新增「模式」下拉可切 `truncation`;
  批量导入对话框同样支持.
- 结果表默认勾选「只看匹配」; 本次 0 匹配时自动回退显示最近 30 个未匹配候选.
- 候选数估算提前警告: >1,000 黄字, >10,000 红字.
- `search_peptide_mod` / `search_peptide_two_mods` 保留为 API 兼容参数, 但不再生效.
- `PEPTIDE_DBS`, `get_dict_stats`, `build_peptide_dict`, `_gen_combo_peptide_mod`,
  `_gen_combo_peptide_two_mods`, `_peptide_allowed` 已删除.

### 界面 / 代码审查 (v7.0 追加)

- 主窗口改为按屏幕自适应 (本机 1536×960 → 1416×870); 旧版固定 1280×720
  装不下输入面板 + 候选表 + 状态栏.
- SPPS 页长说明 label 加 `wraplength` (原请求宽度 1906px, 会把窗口撑到屏幕外);
  Treeview 容器 `grid_propagate(False)` + 横向滚动条, "全部"模式 1920px 列宽
  不再反向撑大窗口.
- 导出选择对话框: 先 pack 底部按钮再 pack 表格, 按钮不再被挤到右侧窄条.
- `data.py` composition 反查改为一次读入 (旧实现每个 AA/修饰都重扫 CSV, 自检 O(N²)).
- `analyze.py` `_protection_anchor` 复用 `_protection_sites`; `aa_counts` 改用 `Counter`.
- `modifications.py` 去掉重复的 loss applies_to 循环.
- `gui.py` 批量导入 defaults 直接 `dict(params)`; 候选数估算改用全部修饰数.
- `unimod.py` 缺库/坏库只警告一次, 不再每次查询刷 stderr.
- 未做的高风险重构: `analyze()` 281 行、`gui.py` 几个 100+ 行 builder;
  功能稳定后再拆, 本次不改.

### 测试

- 新增 `tests/test_v7_0_features.py` (11 项): 肽字典移除 / 保护基单一真源 /
  无保护基不出丢失 / 显式保护基才出丢失 / Fmoc 需自由 N 端 / 候选去重 /
  subset 计数约束 / 批量导入参数生效 / 组分数分隔符 /
  保护基锚点残基 / 多保护基位点互斥.
- 更新 `test_sequence_filtering` (改测 `src/tof`, 去掉肽段用例, Fmoc 改为自由 N 端),
  `test_dict_parity` / `test_load_csv` 计数 129 → 133, `test_v6_1` 无保护基序列更严格,
  `test_protection_groups` / `test_v4_9` / `test_v4_5_integration` / `test_gui_smoke`
  适配新默认; `test_gui_smoke` 新增「内容请求尺寸不超过屏幕」回归测试 (9/9).
- 发版验收 (2026-11-18): **320/326 passed, 6 skipped (xlsm 缺 pywin32), 0 module load error**.
- 低风险去重 (打包前): `data._iter_csv_rows()`, `input_resolver.resolve_sequence_or_mass()`,
  `analyze._allowed_mods()`, `report._format_candidate()`.
- backlog: [docs/REFACTOR_BACKLOG.md](REFACTOR_BACKLOG.md).

### 发布 (2026-11-18)

- 入口: `TOF-Impurity-v7.0.py`; spec: `TOF-Impurity-v7.0-onedir.spec`
- 产物: `releases/v7.0-onedir/` (24M) + `releases/v7.0-onedir.zip` (10.3M, 990 项)
- exe 冒烟: 启动 6s 存活; `_internal/data/modifications.csv` 含 133 条修饰
- 本机无 UPX / strip 工具 → PyInstaller 打警告, 不影响产物

### Phase 0 优化安全网 (2026-11-18)

- 新增 `docs/ARCHITECTURE.md` (模块地图 / 数据流 / 扩展点 / 热点).
- 新增 `docs/OPTIMIZATION_PLAN.md` (Phase 0~5 路线图 + 版本节奏).
- 新增 `tests/test_golden.py` (12 项 v7.0 行为基线).
- 新增 `scripts/benchmark.py` + `docs/benchmarks/v7.0.json`.
- 全量验收: **332/338 passed, 6 skipped, 0 module load error**.
- 基准发现: K=2/M=2 subset 约 **1.4s**, 热点是 `_gen_combo_multi_loss`
  反复调用 `_protection_sites` / `_format_site_labels` (约 11 万次);
  Phase 1 首要优化项 = 位点缓存 + mass 剪枝.

### Phase 1 核心搜索拆分 (2026-11-18)

- `analyze.py` **1201 → 305 行**; 新增 `src/tof/search/`:
  `models` / `config` / `common` / `sequence` / `protection` / `generators` / `pipeline`.
- `SearchConfig` 收拢 20 个搜索参数; `analyze()` 保留原签名 + 公开 API re-export.
- 性能:
  - `mod_combos` 按 mass 排序 + 二分剪枝, 每个 loss 只扫容差内组合;
  - 每个 loss 预算一次保护基位点集合, 消除内层 11 万次 `_protection_sites`;
  - K=2/M=2 subset: **~1.4s → ~35–50ms** (直接测量; benchmark 口径 ~120ms).
- 行为不变: `tests/test_golden.py` 12/12; 目标模块全过.
- 新基准: `docs/benchmarks/v7.0-after-phase1.json`.

### Phase 2 GUI 模块化 (2026-11-18)

- `gui.py` **2108 → 21 行**, 只做 `from .ui.app import App, main` + 兼容 re-export.
- 新增 `src/tof/ui/`:
  `app.py` / `analyze.py` / `spps.py` / `dialogs.py` / `widgets.py` / `constants.py`.
- `ui/widgets.SearchControls` 统一主面板与批量导入的 3 flag + K/I/M + 模式控件.
- `gui.py` 继续 re-export `messagebox` / `filedialog` / `ttk` / `_TREE_COLS` 等旧引用,
  旧测试和外部 import 不需要改.
- 验收: `test_gui_smoke 9/9`、`test_spps 39/39`、`test_v4_5_integration 31/31`、
  `test_v6_0_features 12/12`; 全量 **332/338 passed, 6 skipped, 0 load error**.

---

## v6.3 (2026-11-18) — 伪脯未脱除 + EDT 清除剂加合物

用户要求补充两类常见 SPPS 杂质. 仅改数据层 (`data/modifications.csv`), 不改解析逻辑;
新增 6 条修饰 (123 → 129), 新增类别 `清除剂加合物` (12 → 13 类).

| 类别 | 修饰名 | 质量 (Da) | composition | applies_to | 来源 / 机理 |
| --- | --- | --- | --- | --- | --- |
| 保护基残留 | `Pseudoproline (Me,MePro) residue` | 40.03132 | C:3;H:4 | Ser;Thr | 伪脯二肽 (ΨMe,MePro) TFA 开环不完全, 2,2-二甲基噁唑烷残留 (+C₃H₄) |
| 清除剂加合物 | `EDT adduct on Ser/Thr (+EDT-H2O)` | 75.98055 | C:2;H:4;S:2;O:-1 | Ser;Thr | EDT 取代侧链羟基, 生成 -S-CH₂CH₂-SH (Unimod 200 / PSI-MOD 00553) |
| 清除剂加合物 | `Cys-EDT mixed disulfide (+EDT-2H)` | 91.97546 | C:2;H:4;S:2 | Cys;Pen | EDT 与 Cys-SH 形成混合二硫键 -S-S-CH₂CH₂-SH (Yang +92) |
| 清除剂加合物 | `Trp-EDT adduct (+EDT-2H)` | 91.97546 | C:2;H:4;S:2 | Trp | EDT 对 Trp 吲哚 C2/C3 亲电取代, 生成 -S-CH₂CH₂-SH (与 Cys-EDT 同质量; TCEP/MS-MS 区分) |
| 清除剂加合物 | `Cys-EDT-tBu adduct` | 148.03810 | C:6;H:12;S:2 | Cys;Pen | 混合二硫键的自由 SH 捕获 tBu⁺, 生成 -S-S-CH₂CH₂-S-tBu (Yang +148) |
| 清除剂加合物 | `Trp-EDT-TFA cyclic adduct` | 171.96283 | C:4;H:3;F:3;S:2 | Trp | EDT + TFA 形成环状二硫代缩醛阳离子, 进攻 Trp 吲哚 C2 (Sieber 1987; DeltaMass 172) |

- 所有质量由 composition + `ATOMIC` 反推, `isotope_self_check` 警告 0.
- 帮助: 新增 `docs/references/EDT_pseudoproline_impurities.md`, 帮助菜单
  「EDT / 伪脯杂质机理...」可直接打开 (含质量、机理与来源).
- 测试: `tests/test_load_csv.py` 新增 1 个断言函数; 计数断言 123/12 → 129/13.
- 全量测试未跑 (按用户规则, 等统一验收).
- 打包: `dist/TOF-Impurity-v6.3-onedir/` → `releases/v6.3-onedir/` (24M)
  + `releases/v6.3-onedir.zip` (11M, 990 项).
- 注: 上面的 onedir 包构建于追加 `Trp-EDT adduct (+EDT-2H)` 之前; 源码已含该条,
  需重打包才会进入 exe.

---

## v6.2 (2026-11-12) — 保护基质量审计

用户要求「全部使用公式值, 保留 5 位」并补齐常用保护基. 全部按
`取代基分子式 − 1 个 H` + `ATOMIC` 单同位素重算, 并用厂商保护氨基酸分子式交叉验证.

### 正确性问题清单

| # | 模块 | 描述 | 修复 |
| --- | --- | --- | --- |
| 75 | modifications.py / data/modifications.csv | 4 个保护基质量错得较多: Pmc 194.1055 (少算 C5H8O2 级片段), Mtt 213.1154, Mmt 246.1049, Mob 108.0211 | Pmc **266.09774**, Mtt **256.12528**, Mmt **272.12019**, Mob **120.05755** |
| 76 | 同上 | 5 个保护基有 0.01 Da 级抄写/精度错: Boc 100.0399, Pbf 252.0916, Tos 154.0191, Fmoc 222.0678, StBu 88.0354 | Boc **100.05246**, Pbf **252.08208**, Tos **154.00887**, Fmoc **222.06812**, StBu **88.03471** |
| 77 | 同上 | C 端 `-NHCH3` 记成 14.0157 (错把 N-甲胺当甲酯); 新增的 Npys 首版多算 1 个 H | `-NHCH3` **13.03165**; Npys **153.98369** (Fmoc-Cys(Npys)-OH = C23H19N3O6S2 交叉验证) |
| 78 | modifications.py / data.py | 修饰质量只保留 4 位; CSV 里描述含逗号未加引号 → 整份 CSV 加载失败回落 inline | 修饰/端基/保护基统一 **5 位**; 含逗号描述加双引号; 同位素自检按 5 位比较 |
| 79 | analyze.py | 组合候选描述过长 (`组合: 缺失 1 个 AA (Lys) 同时伴随 …`), 且保护基丢失写作 `+Fmoc 丢失` 与 `-Lys` 符号不一致 | 组合类描述改为紧凑名称 (`-Lys -Fmoc -ivDde`); 「X 丢失」在组合中统一显示为 `-X`; 首残基整段丢失时保留 `（丢失 Fmoc-Lys(ivDde)-）` 提示 |
| 80 | analyze.py / gui.py | K=2, M=2 时 `-Lys -Fmoc -ivDde` 消失: 缺失个数 K 按**精确值**枚举 (只搜 2 残基缺失), 而 M 是**上限**; 用户把 K 调大本意是放宽. 氨基酸插入 I 也是同样的精确语义 | 缺失 K 与插入 I 都改为**最多 N 个** (枚举 1..N), 与 M 语义一致; GUI 标签改 `K≤ / I≤ / M≤`; 候选数估算改 `Σ C(n,k)` |

### 新增保护基 (17 项, 侧链 token 20 → 37)

| Token | 质量 | Token | 质量 | Token | 质量 |
| --- | --- | --- | --- | --- | --- |
| OMpe | 84.09396 | Mtr | 212.05076 | Dmb | 150.06812 |
| OEpe | 98.10962 | Mts | 182.04019 | Tmob | 180.07869 |
| OAll | 40.03132 | Dnp | 166.00144 | Mbh | 226.09944 |
| ODmab | 311.18864 | Bzl | 90.04698 | Npys | 153.98369 |
| O1Ad | 134.10962 | ClTrt | 276.07064 | 2BrZ | 211.94731 |
| | | Xan | 180.05755 | ClZ | 167.99782 |

`Mpe` = 叔丁基的两个甲基换成乙基 (3-甲基-3-戊基), 写作 `Asp(OMpe)`; `Epe` 同理 (3-乙基-3-戊基).
`ClTrt` / `2BrZ` 去掉了连字符 (括号内 `-` 是多项分隔符).

### 复算核对

- `H-Lys(Boc)-OH` = **246.1581** (旧 246.1455)
- `Fmoc-Glu(ODmab)-OH` = **680.3099** = 厂商分子式 C40H44N2O8 ✔
- `Fmoc-Cys(Npys)-OH` = **497.0716** = 厂商分子式 C23H19N3O6S2 ✔
- 同位素自检 `[isotope]` 警告 **0** (顺带修正 Formylation (CHO) 28.0101 → **27.99491**, 原值误用平均原子量)

### 本次范围外

- `vba_src/peak_analyze/modConstants.bas` + `docs/XLSM_USER_GUIDE.md` 里的 xlsm 内置表仍为 4 位旧值
  (独立工具, 需重建 xlsm, 本次不动)
- `data/modifications.json` (v3.0 遗留, 代码不加载) / `impurity_dict.csv` (生成物) 未改

### 发布 (2026-11-12)

- `__version__ = "6.2"`; 新入口 `TOF-Impurity-v6.2.py` + spec `TOF-Impurity-v6.2-onedir.spec`
- 验收: **311/317 passed, 6 skipped, 0 module load error**
- 产物: `releases/v6.2-onedir/` (24 MB) + `releases/v6.2-onedir.zip` (11 MB);
  源码包 `TOF-Impurity-v6.2-source.zip` (0.48 MB); exe 启动冒烟通过
- 2026-11-12 追加: 组合描述精简 / `-X` 符号化 / K≤·I≤·M≤ 上限语义修好后**重新打包**
  (上述 onedir 与源码包均为追加修复后的重建版)
- 备份: `archive/2026-11-12-v6.2-release/`

---

## v6.1 (2026-11-12) — 端基与保护基丢失 (未发版, 未改版本号)

### Bug / 问题清单

| # | 模块 | 描述 | 修复 |
|---|---|---|---|
| 71 | parse.py / spps.py | 用户把 C 端酰胺写成 `-HN2` → `无法识别的残基: 'HN2'`; N 端 `NH2-` / `H2N-` (自由氨基等价写法) 也不认 | `-HN2` 只给提示 (`ensure_no_c_term_typo`, 不按酰胺解析); `N_TERM_PREFIXES` 增加 `NH2-` / `H2N-` |
| 72 | modifications.py / data/modifications.csv | Dde 记成 146.0844、ivDde 记成 174.1157, 比实际取代基少算了原子 | Dde = **C10H12O2 = 164.0837**, ivDde = **C13H18O2 = 206.1307**; CSV 与 inline 两处同步 |
| 73 | analyze.py | 杂质解析页看不到「丢失 Fmoc-Lys(ivDde)-」: 副产物只搜 M=1, 组合引擎拿不到序列上的保护基 | 所有保护基自动派生负质量「X 丢失」条目; 序列上下文 (N 端/侧链保护基 + 所属残基) 参与多缺失组合, 且不占 M 名额 → `-Lys -Fmoc -ivDde` (v6.2 起显示为符号形式) |
| 74 | analyze.py | 只勾「缺失 1 个氨基酸」也冒出 2/3/4 肽候选: §2 肽段生成从 v4.2 起无条件执行, 不受 K / 勾选框控制 | v4.9 模式下只在显式 `search_peptide_mod` 时生成; legacy combo_mode 保持原行为 |

### 数值核对 (2026-11-12)

- 完整肽 `Fmoc-Lys(ivDde)-…-Tyr-NH2` = **3023.5197 Da** (修正 ivDde 后)
- 截短肽 `NH2-Gly-…-Tyr-NH2` = **2467.2262 Da**
- 实测 2468.226 / z=1 → 中性 2467.2187; Δ = **−556.3011**
- 候选 `-(Fmoc 222.0678 + ivDde 206.1307 + Lys 128.09501)` = **−556.2935**, 偏差 −0.0076 ✔

### 没改的

- `data/modifications.json` (v3.0 遗留, 代码不加载) 与根目录 `impurity_dict.csv` (生成物)
  仍保留旧值; 需要时重新生成, 不影响运行.
- 未改版本号 / 未重新打包.

---

## v6.0 (2026-10-31) — 接管审查: 修复 v5.4 遗留 bug

用户要求"修改所有 bug, 版本升到 6.0". 本版**没有新化学功能**, 全部是缺陷修复与文档同步.
所有 bug 都先用针对性脚本复现, 修复后用 `tests/test_v6_0_features.py` 回归.

### Bug 清单

| # | 模块 | 描述 | 修复 |
|---|---|---|---|
| 63 | spps.py / gui.py | 保护基下拉"清空"无效: 写回文本后 `_resolve_protections` 又按残基自动套回默认保护基 (如 Lys → Boc), GUI 无法单独取消某残基的保护基 | 新增 0 质量哨兵 `Free` (不是保护基, 不进 `_SIDE_CHAIN_PROT_GROUPS`). 清空 / 选 Free → 文本写 `Lys(Free)`, 解析器把它记进 `side_protection`, 自动保护基不再覆盖 |
| 64 | gui.py | 「填入杂质解析」只拼 `main_chain`, 丢掉侧链接枝残基 (`Lys(AEEA-gGlu)` → `Lys`), 填过去理论质量比 SPPS 裸肽列少 274 Da | 用 `format_sequence(..., start=idx, prefix=..., prot_map 全 "")` 统一格式化: 保留侧链残基, 剥掉保护基 (含 Free) |
| 65 | gui.py | 表格缓存旧的 `res.parse`; 用户改了序列文本但没点「计算」时, 下拉写保护基会按旧下标写到**另一个残基**上 (旧 idx 3 = Lys, 新文本 idx 3 = Phe) | 打开下拉 / 填入前检测 `var_spps_seq != _spps_src_seq` → 先按文本重算, 再按 cycle 号找新行; setter 增加 `expected_aa` 身份校验, 残基变了拒绝写入 |
| 66 | gui.py | 侧链已被接枝基团占用 (`Lys(AEEA-gGlu)`) 时, 自动保护基已跳过 (BUG #62), 但下拉仍给 Boc/Dde/... 候选 → 手选会算成双保护 (+100.04) | 打开下拉前检查 `parse.side_chains[idx]`, 占用则只提示"不能再加保护基", 不弹下拉 |
| 67 | run_all_tests.py / test_xlsm_structure.py | import 失败的模块只打 `[SKIP]` 就 continue, 不计失败也不影响退出码. 本机缺 pywin32 → `test_xlsm_structure` 6 个测试被静默跳过, 汇总仍显示 292/292 | import 失败 = `[ERROR]` + 非零退出; `unittest.SkipTest` / `@skipUnless` = SKIP 单独计数并打印; `test_xlsm_structure` 改显式 `@skipUnless` (缺 pywin32 / Excel / xlsm 时跳过) |
| 68 | gui.py | 批量导入参数对话框固定 `360x260`, 内容请求高度 ~355 → 底部「取消 / 开始导入」按钮被裁到屏幕外 | 不设固定高度: 建完控件后 `update_idletasks()` → `winfo_reqwidth/reqheight` 定尺寸, 再居中; 回归测试实测按钮底边 ≤ 窗口底边 |
| 69 | data.py | (a) `_parse_applies_to` 不 `strip()`: CSV 里 ` Lys ; Orn ` 的残基静默匹配不上; (b) `TOF_DATA_FORCE_INLINE=1` 运行期调用只改 source 标签, 不还原已加载的 CSV 表; CSV 加载中途失败会留下"半 CSV 半 inline" | (a) 逐项 strip; (b) import 时拍 inline 快照, forced / CSV 缺失 / 加载异常时原地完整还原 |
| 70 | gui.py | 关于对话框 `geometry(560x540)`, 居中却按 460 算 → 偏上 40px | 居中高度改 540 |

### Free 哨兵语义 (BUG #63)

- `Free` 是**语法哨兵**, 质量 0, **不在** `_SIDE_CHAIN_PROT_GROUPS` 里 (保护基表仍 20 项)
- `H-Lys(Free)-OH` 与 `H-Lys-OH` 质量相同; 区别只在 SPPS: 前者显式不加侧链保护基
- GUI 下拉候选末尾追加 `Free`; 清空输入也映射为 `Free`
- `format_sequence(parse, {i: ""})` 仍是"剥掉保护基" (用于填入杂质解析); 要"显式无保护"写 `FREE_SIDE_CHAIN`

### 其它修正

- `SppsCycle.sequence` (累计序列列) 现在包含侧链残基, 与裸肽质量列对应
- `format_sequence` 新增 `prefix` / `start` 关键字参数 (跨页面前缀覆盖 / 截短序列)
- 文档同步: README 版本/测试数、项目文档 版本与标签 (实际是 K=/I=/M=)、PROTECTION_GROUP_SUPPORT 的 v6.0 说明

### 文件改动

| 文件 | 改动 |
|---|---|
| [src/tof/modifications.py](../src/tof/modifications.py) | 新增 `FREE_SIDE_CHAIN = "Free"` 哨兵常量 |
| [src/tof/parse.py](../src/tof/parse.py) | `free` 侧链 token 记入 `side_protection` (质量 0) |
| [src/tof/spps.py](../src/tof/spps.py) | `format_sequence` 加 `prefix` / `start`; 累计序列含侧链; `is_protection` / `known_protections` 认识 Free; 保护基求和用 `.get(t, 0.0)` |
| [src/tof/gui.py](../src/tof/gui.py) | 下拉清空→Free; 打开下拉/填入前重算; `expected_aa` 校验; 占用侧链无候选; 导入对话框自适应高度; About 居中; 版本/说明文字 |
| [src/tof/data.py](../src/tof/data.py) | `applies_to` strip; inline 快照 + 完整还原 |
| [src/tof/__init__.py](../src/tof/__init__.py) | 导出 `FREE_SIDE_CHAIN`; 版本 6.0 |
| [run_all_tests.py](../run_all_tests.py) | import 失败=ERROR; SKIP 单独计数; 汇总打印 skipped/errors |
| [tests/test_xlsm_structure.py](../tests/test_xlsm_structure.py) | 顶层 `pythoncom` import 改 try/except + `@skipUnless` |
| [tests/test_v6_0_features.py](../tests/test_v6_0_features.py) | **新增** 12 个回归测试 (Free / 侧链填入 / stale 表 / 占用侧链 / 对话框尺寸 / 数据层) |
| [tests/test_gui_smoke.py](../tests/test_gui_smoke.py) | 标题断言 v5.4 → v6.0 |

### 测试

- 新增 `tests/test_v6_0_features.py`: **12/12 通过**
- 相关模块回归: `test_spps.py` 39/39, `test_protection_groups.py` 31/31, `test_load_csv.py` 5/5,
  `test_dict_parity.py` 8/8, `test_isotope_check.py` 5/5, `test_gui_smoke.py` 8/8, `test_public_api.py` 10/10
- `test_xlsm_structure.py`: 本机无 pywin32 → 显式 `OK (skipped=6)` (不再是静默跳过)
- 全量 `run_all_tests.py` 验收 (2026-10-31): **304/310 passed, 6 skipped,
  0 module load error(s)** (19 bare-function + 4 unittest 模块, 退出码 0)

### 版本 / 备份

- 版本号升 v6.0: `__init__.__version__` / GUI 标题 / About / 入口 `TOF-Impurity-v6.0.py` / spec `TOF-Impurity-v6.0-onedir.spec`
- 备份: `archive/2026-10-31-v5.4-pre-v6.0/` (源码 + 数据 + 文档 + 测试 + spec + 入口 + releases/v5.4-onedir)
- v6.0 onedir 产物已打包 (2026-11-02): `releases/v6.0-onedir/` (24 MB) +
  `releases/v6.0-onedir.zip` (11 MB); exe 启动冒烟通过 (进程保持运行).
  构建时 `strip` 不在 PATH, PyInstaller 警告后继续, 产物正常.
  重建命令: `python -m PyInstaller --clean TOF-Impurity-v6.0-onedir.spec`

### 教训 (沉淀到 checklist #33~#38)

- 文本是唯一真源时, "清空"必须能在文本里表达 (0 质量哨兵), 否则自动规则会覆盖用户意图
- 跨视图搬序列要逐项分类: 侧链残基保留, 保护基剥掉, 端基重新推导
- 视图缓存 ≠ 当前真源: 写回前先按当前文本重解析, 并校验目标位置身份
- "不能加"的规则必须覆盖所有入口 (自动路径 + 下拉候选 + 手写)
- 测试入口的 SKIP / import error 必须可见且影响退出码
- 固定尺寸对话框要按内容请求高度打开, 改布局后实测按钮不被裁

---

## v5.1.1 (2026-10-04) — UI 窗口/标签优化 + 测试基础设施修复

> 本节在 早期副本下记录后反向合并到原仓库. 修复 v5.1 之前积累的测试断链.


### UI 改动 (Liqiang, 合并时同步自 v5.1.1 原始提交)

- **窗口缩小**: 默认窗口 `1280x900 → 1280x720`, `minsize 1000x600 → 1000x540` (适配 1366x768 等小屏, 不再超出显示器)
- **标签改写**: spinner 标签 `K=/M=` 改为 `缺N=/插N=/叠M=` (区分"缺失数 K=1..10"与"插入数 K=1..5"两种 K 用途)
- `src/tof/gui.py` 标题/About 段同步改 v5.1.1
- `tests/test_gui_smoke.py` assert 字符串同步改 v5.1.1
### 自审修复 (BUG #56, #57)

| # | 模块 | 描述 | 修复 |
|---|---|---|---|
| 56 | docs/ADD_NEW_AA.md | Hyp 残基文档示例 mass 计算错误: 文档写 `113.04766`, 真实 ATOMIC 5 位算出来是 `113.0477` (差 4e-5 Da). 用户按文档抄会导致 isotope 自检警告 | 文档示例改成 `113.0477` (5 位小数, 尾数 0); CSV / inline 数值保持正确 (`113.0477` / `113.04770`) |
| 57 | run_all_tests.py + 3 个测试模块 | `run_all_tests.py` 手写 9+2 个模块清单, **漏 9 个**: test_dict_parity / test_protection_groups / test_sequence_filtering / test_peak_analyze / test_plotting / test_tof_wrappers / test_unimod_loader / test_xlsm_e2e / test_xlsm_structure. 项目文档 声称的 "147/147 通过" 是假数字 | (1) `run_all_tests.py` 改用 `glob` 自动发现所有 `test_*.py`; (2) `test_dict_parity.py` 从加载不存在的 `TOF-Impurity-v3.0.py` 改成 `import tof` (CSV 时代); (3) `test_protection_groups.py` 同样改 import 方式 + 修正 Alloc- mass 期望 (v4.6 56.0262 → 84.0211); (4) `test_unimod_loader.py` 同样改 import 方式 + 测试场景适配 v4.8 dedup 行为 |

### 文件改动 (早期副本)

| 文件 | 改动 |
|---|---|
| `run_all_tests.py` | glob 自动发现, 删手写模块清单; 加 bare/unittest 自动分流 |
| `tests/test_dict_parity.py` | `importlib` 加载 v3.0.py → `import tof`; CSV vs inline parity 测试改用 "inline ⊆ csv" 子集断言 (v5.1 起 inline 故意保留 v4.9 = 43 条, CSV 是最新版 63 条) |
| `tests/test_protection_groups.py` | 同上; Alloc- 期望 56.0262 → 84.0211 (v4.6 修正) |
| `tests/test_unimod_loader.py` | 同上; 加 `combo_mode='off'` 绕过 v4.8 dedup (Unimod 与 inline mass 重复时被跳) |
| `docs/DATA_LAYER.md` | JSON → CSV 全面重写 (架构图, schema, 维护流程, 性能基准, 故障排查) |
| `docs/ADD_NEW_AA.md` | Hyp mass 示例 113.04766 → 113.0477 |
| `docs/v4_5_CHANGELOG.md` | 加本节 v5.1.1 |

### 测试

```
早期副本下 (排除受 sandbox 限制的 v4.5 tempfile 测试):
  19 个 test 模块全部被发现并执行
  145+ 个测试通过
```

### 沉淀

- **BUG #57 教训**: "用 glob 自动发现" 比 "手写模块清单" 安全得多. 后续任何 `run_*` / `aggregate_*` 脚本都用 glob.
- **BUG #56 教训**: 文档示例不能脱离代码实际值, 应该用脚本验证. 后续添加新 AA 教程时, 至少跑一次 `validate_new_aa.py` 确认示例 mass 与 ATOMIC 表一致.

---

## v5.1 (2026-10-02) — 杂质库扩充 + ATOMIC 扩元素 + GUI 去括号

### 数据层: 修饰表 +20 条

| 类别 | 新增 | 说明 |
|---|---|---|
| **缩合剂封端** (新类别, 3) | DIC guanidine / DCC guanidine / NN-Dimethylcarbamylation | 缩合剂 (DIC/DCC/HBTU/HATU) 直接攻击游离氨基 → 胍/甲酰胺化产物 |
| **二硫键副产物** (+2) | Trisulfide (+S) / Lanthionine | 三硫键 / Cys-Ser 硫醚桥 |
| **氧化扩展** (+7) | Cysteic acid / Tyr-NO₂ / Tyr-Cl / Tyr-Br / Trp→kynurenine / His+2O / Pro hydroxylation | 现有 Oxidation 只覆盖 Met/Trp/Cys, 补 Tyr/His/Pro |
| **磷酸** (新类别, 1) | Phosphorylation (+HPO₃) | Ser/Thr/Tyr 蛋白 PTM |
| **糖化** (新类别, 2) | Glycation Hexose / Methylglyoxal-H1 | 血液/糖尿病样本常见 |
| **烷化** (新类别, 3) | NEM adduct / IAM adduct / DTT reduction | 生化实验操作标志 (烷化 + 还原) |
| **其他** (+2) | Homoserine lactone (CNBr) / PEG-1 adduct | CNBr 裂解 + PEG 沉淀残留 |

总计: **43 → 63** 修饰, **7 → 11** 类别 (新增 缩合剂封端/磷酸/糖化/烷化).

### 化学常数: ATOMIC 扩 3 元素

```python
ATOMIC["P"]  = 30.97376  # Phosphorylation (+HPO₃)
ATOMIC["Cl"] = 34.96885  # Tyr chlorination
ATOMIC["Br"] = 78.91834  # Tyr bromination
```

NIST 单同位素, 5 位小数. 所有新条目经 `_mass_from_composition` 重算, diff < 0.001 Da (vs 0.002 警告阈值), 同位素自检 0 警告.

### GUI 微调

- 标签去括号: `氨基酸缺失 (subset)` → `氨基酸缺失`, `副产物叠加 (inline 全部修饰)` → `副产物叠加`, `启用 Unimod 全量修饰库 (1560 条, 与 inline 去重)` → `启用 Unimod 全量修饰库`
- About 对话框加 v5.1 段 (杂质库扩充 + ATOMIC 扩元素)

### 关于"是否所有新条目都是副产物叠加"

是的. `analyze()` 配合 `search_byproduct=True` (或 v4.8 7 flag 单模) 自动迭代 `ALL_MODIFICATIONS` 主表 (analyze.py:684, 786, 822), 唯一过滤是 `_modification_allowed(mod_name, mod_cat, seq_aa_set)` 按 applies_to 决定. 20 条新条目**全部**自动参与副产物叠加搜索.

化学上分 3 类:
- **真副产物** (~15): DIC/DCC guanidine, NN-Dimethyl, Trisulfide, Lanthionine, Cysteic, Tyr-NO₂/Cl/Br, Trp→kynurenine, His+2O, Pro-OH, HSL, PEG-1, Glycation, MG-H1
- **研究性 PTM** (~2): Phosphorylation (有时是杂质, 有时是研究 PTM)
- **实验操作标志** (~3): NEM, IAM, DTT reduction — 默认在含 Cys 序列都会出现, 用户凭 tolerance 自筛

### 改动文件

| 文件 | 改动 |
|---|---|
| [data/modifications.csv](../data/modifications.csv) | +20 修饰 (含 4 个新类别) |
| [src/tof/constants.py](../src/tof/constants.py) | ATOMIC +P/Cl/Br |
| [src/tof/gui.py](../src/tof/gui.py) | 3 标签去括号 + About +v5.1 |
| [src/tof/__init__.py](../src/tof/__init__.py) | `__version__ = "5.1"` |
| [TOF-Impurity-v5.1.py](../TOF-Impurity-v5.1.py) | 新入口脚本 |
| [TOF-Impurity-v5.1-onedir.spec](../TOF-Impurity-v5.1-onedir.spec) | 新打包 spec (沿用 v5.0 瘦身方案) |
| [tests/test_gui_smoke.py](../tests/test_gui_smoke.py) | 标题断言 v5.0 → v5.1 |

测试: 147/147 通过 + 新增 0 (纯数据扩展, 无新代码路径).

---

## v5.0 (2026-10-02) — 代码重构 + 打包瘦身 32M → 24M

### 代码重构

**`_emit_match` helper** ([src/tof/analyze.py:46-66](../src/tof/analyze.py#L46))
- 13 处 `MatchCandidate(...)` 重复构造统一到 helper
- `analyze.py` 927 → 851 行 (-76 行)
- 删冗余 `round(..., 4)` 调用 (`MatchCandidate.__post_init__` 已自动 round)

**`_clamp_int` + `_ensure_mode` helper** ([src/tof/analyze.py:215-228](../src/tof/analyze.py#L215))
- v4.8 multi_loss clamp 与 v4.9 新参数 clamp 两份重复合并
- API: `_clamp_int(value, default=, lo=, hi=)` + `_ensure_mode(value, default, valid, param_name)`

### GUI

- 默认窗口 1100x800 → **1280x900** ([src/tof/gui.py:97](../src/tof/gui.py#L97))
- 解决 Δm/偏差 列在窄窗被截断的视觉问题
- minsize 900x540 → 1000x600

### 打包瘦身 (32M → 24M)

| 操作 | 砍掉 | 节省 |
|---|---|---|
| `datas` 白名单 (3 个 csv/db) 替代整目录搬 | unimod.xml + *.json + *.sha256 | 2.4M |
| `excludes=['ssl','_ssl']` + 手动剔 libcrypto/libssl/_ssl | libcrypto-3.dll + libssl-3.dll + _ssl.pyd | ~5.2M |
| `strip=True` + `upx_exclude` 显式列大 DLL | 符号表 + UPX 压缩开销 | ~0.5M |
| **总节省** | — | **~8M** (32M → 24M) |

**项目无网络/HTTPS**, libcrypto/libssl 删除安全 (Tkinter/Tcl 二进制本身不链接 OpenSSL).

### 文件改动

| 文件 | 改动 |
|---|---|
| [src/tof/__init__.py](../src/tof/__init__.py) | `__version__` 4.9 → 5.0 |
| [src/tof/gui.py](../src/tof/gui.py) | 标题/About 改 v5.0; 几何 1280x900; 加 v5.0 changelog 段 |
| [TOF-Impurity-v5.0.py](../TOF-Impurity-v5.0.py) | 新建, v4.9.py 复制 + 更新 docstring |
| [TOF-Impurity-v5.0-onedir.spec](../TOF-Impurity-v5.0-onedir.spec) | 新建, datas 白名单 + binaries 剔 crypto + strip + upx_exclude |
| [项目文档](../项目文档) | spec/release 引用 v4.9 → v5.0; 窗口尺寸更新 |

### 备份

- `archive/2026-10-02-v5-pre-slim/` (源码 + v4.9 baseline 产物)

---

# TOF-Impurity v4.5 — Changelog

> **发布日期**: 2026-09-14  
> **本版主题**: 批量处理 + 筛选 + 选择性导出

---

## 新功能

### 1. 搜索/筛选 (Treeview 顶部过滤栏)

新增 **过滤栏** 在结果表格上方:

```
┌─ 结果 ──────────────────────────────────────────────────┐
│ 过滤:[_________] 类别:[全部▼] ☐ 只看匹配 [清空] │
├───────────────────────────────────────────────────────┤
│ # │ 名称 │ 描述 │ Δm │ 偏差 │ 类别 │
│ ... │
└───────────────────────────────────────────────────────┘
```

- **文本过滤**: 输入关键字, 实时按 `名称 + 描述` 子串匹配 (大小写不敏感)
- **类别下拉**: 自动从当前结果收集, 加 "全部" 选项
- **只看匹配**: 勾选时隐藏 `matched=False` 的行
- **清空**: 一键复位全部筛选
- 状态栏显示 `过滤生效: 显示 N / 总 M 条`

### 2. 选择性导出 (弹窗勾选)

多结果时, 点击 `导出合并 CSV/JSON` 弹出选择窗:

```
┌─ 导出选择 (默认全选) ─────────────────────┐
│ ┌──────────────────────────────────────┐ │
│ │ ☑ │ # │ 时间  │ 序列 │ m/z │ 匹配 │ │
│ │ ☑ │ 1 │ 12:30 │ GAG │205.1│ 5/38 │ │
│ │ ☑ │ 2 │ 12:31 │ GAG │206.1│ 8/38 │ │
│ │ ☐ │ 3 │ 12:35 │ Hyp-Gly │287.1│ 2/40 │ │
│ └──────────────────────────────────────┘ │
│ [全选] [反选] [取消] [确定]   │
└────────────────────────────────────────────┘
```

- 默认全选, 点击 ☐/☑ 字符切换
- 单结果时**跳过弹窗**直接导出 (无多余操作)

### 3. CSV 批量导入 (Ctrl+I)

菜单 `文件 → 导入 CSV (批量解析)...`

**CSV schema** (大小写不敏感):

| 列 | 必填 | 默认 |
|---|---|---|
| `sequence` (或 `mass`) | ✅ 至少一个 | — |
| `mz` | ✅ | — |
| `charge` | ✅ | — |
| `tolerance_da` | ❌ | 0.05 |
| `tolerance_ppm` | ❌ | None |
| `combo_mode` | ❌ | single |
| `use_unimod` | ❌ | false |
| `label` | ❌ | "" |

例:

```csv
sequence,mz,charge,tolerance_da,combo_mode,label
GAG,205.0971,1,0.05,single,
GAG,206.1000,1,0.05,single,oxidation
,300.0000,2,,single,no-seq-test
Hyp-Gly-Pro,287.1340,1,0.05,single,
```

- **容错**: 失败行跳过 + 汇总 (`成功 N 行 / 失败 M 行`), 不阻塞整批
- **导入后**: 显示最后一个结果在 Treeview, 历史追加

### 4. 单结果快捷导出

| 快捷键 | 功能 |
|---|---|
| `Ctrl+Shift+E` | 导出当前 (最后一次) 结果 CSV |
| `Ctrl+Shift+J` | 导出当前 (最后一次) 结果 JSON |

不弹窗, 直接保存.

---

## 快捷键全表

| 快捷键 | 功能 |
|---|---|
| `Ctrl+C` | 复制选中行 (TSV) |
| `Ctrl+Shift+C` | 复制全部行 (TSV) |
| `Ctrl+A` | 全选 |
| `Ctrl+I` | **导入 CSV (批量解析)** |
| `Ctrl+E` | 导出合并 CSV (弹窗勾选) |
| `Ctrl+Shift+E` | **导出当前结果 CSV** |
| `Ctrl+Shift+J` | **导出当前结果 JSON** |
| `Ctrl+L` | 清空历史 |
| 右键 | 弹出复制菜单 |

---

## 文件清单

```
新增/改动:
├── src/tof/gui.py           # 改: 过滤栏 + 导出弹窗 + 导入对话框
├── src/tof/report.py        # 改: export_*_multi 加 selected_indices
├── src/tof/importers.py     # 新: CSV 解析 + 批量编排
├── src/tof/__init__.py      # 改: 导出 ImportRow / batch_analyze / parse_csv
├── tests/test_v4_5_features.py   # 新: 13 个测试 (含注释行/多 cell 容错)
├── TOF-Impurity-v4.5.py     # 新: 入口 shim
├── TOF-Impurity-v4.5.spec   # 新: onefile spec
├── TOF-Impurity-v4.5-onedir.spec  # 新: onedir spec
├── releases/v4.5-onedir/    # 新: 发布文件夹 (~32 MB)
└── docs/v4_5_CHANGELOG.md   # 本文件
```

---

## 兼容性

| 项 | 状态 |
|---|---|
| 数据层 ([amino_acids.csv](../data/amino_acids.csv)) | ✅ 零改动, 仍可热编辑 |
| onedir 用户数据修改 | ✅ 直接编辑 `_internal/data/amino_acids.csv` |
| API 兼容 | ✅ `export_to_csv_multi` 加可选参数, 旧调用代码不受影响 |
| CLI 入口 ([src/tof/cli.py](../src/tof/cli.py)) | ✅ 零改动 |
| 旧版本 releases/v4.4* | ✅ 保留, 不删除 |

---

## 测试

```
73/73 passed (含 v4.5 新增 16 个 + 2 个 BUG #25 回归测试)
- SelectiveExport (3): default=None=全部, selected_indices, JSON 选中
- CsvImport (11): 基本, 大小写不敏感, 别名, 注释行跳过, 多 cell 容错, BOM 剥离, 批跑, 失败汇总, 非整数 charge 拒绝, 整数浮点 charge 接受, 每行覆盖, 进度回调
- ResultToRowsShape (1): 字段完整性
- GuiCtrlCBind (2): Entry 不应绑 Ctrl+C, Treeview 应绑 Ctrl+C

---

## 自审修复 (Round 1–11 + 沉淀后多轮)

发布前共做 7 轮自审 + 1 轮 checklist 反查 + 1 次沉淀后再自查 + 1 轮集成测试 + 1 轮全模块审查, 发现并修复 19 个 bug:

| # | 模块 | 描述 | 修复 |
|---|---|---|---|
| 1 | gui | `theme_names_or_empty` 冗余, `or` 链等价短路 | 删除函数 |
| 2 | importers | `0.0 or default` 在 tolerance_da=0 时返回 default | 改成显式 `None` 判断 |
| 3 | gui | 清空筛选后状态栏仍显示 "过滤生效" | 加显式 "显示全部 N 条" 分支 |
| 4 | importers | CSV 含 `#` 注释行 + 首行 1 列时崩溃 | 预扫描找真 header 行 |
| 5 | gui | 导出勾选对话框 `<Button-1>` 在整列触发 toggle | 改为只在 `✓` 列触发 |
| 6 | gui | 清空历史后旧筛选条件未重置 | 清空时一并 `_clear_filter()` |
| 7 | gui | CSV 全部行失败时状态栏未提示 | 显式 status |
| 8 | report/gui | 单结果导出用 `*_multi` 文件头错误 | 改用单结果函数 |
| 9 | importers | `int(float("2.5"))` 静默截断成 2 | 改两步解析 |
| 10 | importers | Excel 导出 CSV 第一个 header 带 BOM | 去 BOM |
| 11 | gui | `bind_all("<Control-c>")` 拦截 Entry 复制 | Treeview 局部 bind |
| 12 (15) | report | `if result.tolerance_ppm` 吃 0.0 | 改 `is not None` |
| 13 (27) | gui | 关于对话框日期硬编码 `2026-09-14` | `datetime.now()` |
| 14 (29) | data | `amino_acids.csv` 行 < 5 列时 IndexError | 加友好错误 |
| 15 (37) | `__init__` | `__all__` 含 `"cli"` 但没 import | `from . import cli as cli` |
| 16 (38) | cli | CLI 头部版本号硬编码 v4.2 | `f"v{__version__}"` 局部 import |
| 17 (44) | data | `modifications.csv` 行 < 9 列 IndexError | 加友好错误 |
| 18 (46) | data | `_DATA_LAYER_SOURCE` 失败分支未设 | 显式 fallback 赋值 |
| 19 (47) | analyze | `except Exception` 吃 KeyboardInterrupt 等系统异常 | 窄化为 `(ValueError, KeyError, IndexError)` |
| 20 (48) | cli | `try: sys.stdout.reconfigure()` 把任意异常吃掉 | 改 `except AttributeError` |
| 21 (49) | importers | `batch_analyze` 行失败吞掉系统异常 | 显式 re-raise `(KeyboardInterrupt, SystemExit, MemoryError)` |
| 22 (50) | gui | 「解析」按钮无 re-entrancy 守护, 双击塞幽灵到历史 | 加 `_busy` 标志 + `tests/test_v4_5_integration.py` 新增回归用例 |
| 23 (51) | analyze | 不校验负 mz / 负 theo / 负 tol / 负 ppm (CLI 静默接受) | 在 analyze 入口显式 ValueError + tests/test_v4_5_features.py 加 7 个边界用例 |
| 24 (52) | gui | 导入 CSV 参数对话框不校验负 ppm, 整批跑完才报错 | 在 `_show_import_params` 加 ppm < 0 检查, 弹窗内拦截 |
| 25 (55) | gui | 列头排序后筛选会把排序覆盖掉, `_sort_state` 不与 `_filtered_rows` 同步 | 引入 `_sort_key` helper, `_apply_filter` 读 `_sort_state` 应用排序; `_on_clear_history` 也清 `_sort_state` |
| (集成) | — | 单测看不到 GUI 流程 bug | 加 `tests/test_v4_5_integration.py` (31 个集成测试) |

**经验**: 把这 19 个 bug 的分类整理到 [docs/CODE_REVIEW_CHECKLIST.md](CODE_REVIEW_CHECKLIST.md), 以后做新功能前先过一遍.

新增覆盖: 7 个 features 测试 + 28 个 integration 测试 + BOM/注释/多 cell/charge 整数检查/Ctrl+C 回归测试.
```

---

## 待办 (v4.6+ 候选)

详见 [docs/IMPROVEMENT_RESEARCH.md](IMPROVEMENT_RESEARCH.md):

- 偏差范围 slider (调研 Top 5 #1)
- PDF / Excel 导出 (调研 Top 5 #3)
- mzML 导入 (调研 Top 5 #5)
- 历史持久化 (跨会话)
- 安装包 (NSIS / Inno Setup)

---

## 已知限制

- **大量 CSV 导入 (1000+ 行)** 当前同步阻塞 GUI; 后续 v4.6+ 加进度条 + 后台线程
- **CSV 进度回调** importers.py 已支持 `progress_cb`, 但 GUI 暂未接 (Tk 单线程限制)
- **过滤高亮**: 当前不做命中段高亮 (仅行过滤), 后续可加

---

# v4.6 (2026-09-22) — AA/修饰扩充 + 单同位素峰提示

- 氨基酸残基: 新增 Hyp/Cit/Hyl/Nle/Nva/Sar/βAla/Dab/Dap/Phg 共 10 条
- 修饰表: 新增 Allyl residue / Propyl residue / Fmoc fluorene residue / Carbon dioxide adduct
- 修正: Alloc residue 56.0262 → 84.0211, 同步 N-/侧链 Alloc
- GUI 主窗口加单同位素峰提示条 (浅黄底深棕字, 加粗, 左对齐)

---

# v4.7 (2026-09-29) — 多 AA 缺失 + 多修饰组合 (combo_mode 第五档)

## 新增 combo_mode = "multi_loss"

单窗口 GUI 控件 (不弹窗), 支持:

| 项 | 取值 | 默认 | 软上限 |
|---|---|---|---|
| 缺失模式 | truncation (N/C 端连续) / subset (任意子集) | truncation | — |
| 缺失 AA 数 | 1..6 | 2 | 6 |
| 附加修饰数 | 0..3 | 0 | 3 |

候选数实时估算 (`math.comb` for subset, `2·min(k, seq_len)` for truncation), 超过 10000 标红.

### 范围参考

6 个 AA 缺失时, Δm 范围:
- 最大丢失 (6×Gly): **-441 Da**
- 最大丢失 (6×长链 AA): **-1224 Da**

### 关键算法

`_enum_truncation_losses`: 按 `_sequence_ordered_components(sequence)` 返回的有序 AA 元组, 取前/后 K 个做截断.
`_enum_subset_losses`: `itertools.combinations(aa_items, K)` 枚举.
双层循环 losses × mod_combos, 复用 `_modification_allowed` 过滤与序列相关的修饰.

### 测试

新增 `tests/test_v4_7_features.py` (10 个测试), 全部通过. 总测试数 122/122.

### 已知边界

- Boc/Fmoc/tBu/Trt 等保护基的 `applies_to` 限定 (Lys/His/Cys/...), 当序列不含对应 AA 时这些修饰会被 `_modification_allowed` 过滤掉, 这是预期行为 (生物学合理性).
- 多修饰组合 + subset 模式 + 大序列时, 候选数可能上万. Treeview 渲染会卡顿但不会崩; 估算 Label 标红提醒.

---

# v4.8 (2026-09-30) — 组合模式重构 + UI 整理

## 三处改进

### 1. 窗口 1100x680 → 1100x800
v4.7 加了 multi_loss 4 个新控件, 内容显示不全. v4.8 主窗口高度 +120 px, 输入面板不再被截断.

### 2. 列表删「名称」列
Treeview 之前 6 列: 匹配 / 名称 / 描述 / Δm / 偏差 / 类别. v4.8 删名称列 (描述+类别已含该信息), 描述列宽 32 → 60, 5 列更清爽. TSV 表头同步删一列, CSV/JSON 导出仍保留完整字段 (机器可读).

### 3. 组合模式重构: 5 档 Combobox → 7 个独立 Checkbutton (选项 C)
旧 5 档 `off/single/mixed/aggressive/multi_loss` 命名模糊. v4.8 拆为 7 个独立 flag, 用户按需勾选:

| Checkbutton | 旧档位 |
|---|---|
| ☑ 1AA + 1 修饰 (默认勾) | `single` 包含部分 |
| ☐ 多肽段 (2/3/4 肽) | `mixed/aggressive` 包含 |
| ☐ K=2 修饰组合 | `mixed/aggressive` 包含 |
| ☐ 双 AA 组合 | `mixed/aggressive` 包含 |
| ☐ K=3 修饰组合 | `aggressive` 包含 |
| ☐ 双肽 + 双修饰 | `aggressive` 包含 |
| ☐ 多 AA 缺失 (1-6 个) | `multi_loss` 对应, 勾选后展开 K/模式/估算子框架 |

**多 AA 缺失子框架** (默认隐藏, 勾选多缺失后显示):
- 缺失模式: truncation (N/C 端连续) / subset (任意子集)
- 缺失 AA 数 (1..6) + 修饰数 (0..3) 双 Entry
- 候选数估算 Label (实时刷新, >1 万标红)

## analyze() API

新 API (推荐):
```python
analyze(..., search_single_aa_mod=True,
        search_peptide_mod=False, search_multi_mod_k2=False,
        search_two_aa=False, search_multi_mod_k3=False,
        search_peptide_two_mods=False, search_multi_loss=False,
        loss_count=2, loss_mode="truncation", mod_count=0)
```

旧 `combo_mode` 字符串参数**仍向后兼容**, 内部映射到 flags (单 check = "single", mixed/aggressive 等).

## 测试

新增 [tests/test_v4_8_features.py](tests/test_v4_8_features.py) (8 个测试). 总测试数 130/130.

## 发版

`releases/v4.8-onedir/` (32 MB) + `releases/v4.8-onedir.zip` (12.6 MB).

---

# v4.9 (2026-10-01) — 组合搜索 UI 重组 + multi_loss 布局修复 + Piperidine amide

## 三处改进

### 1. 7-checkbox → 3-checkbox + 3-Combobox (化学意义重组)

旧 7 个 Checkbutton 用户体验还可以更好. v4.9 按**化学意义**重组为 3 个 Checkbutton + 3 个 K/M Combobox:

```
组合搜索 (勾选启用):
  ☑ 氨基酸缺失 (subset):         K = [1..10 ▼]
  ☐ 氨基酸插入:                  K = [1..5  ▼]
  ☑ 副产物叠加 (Ac/Boc/Fmoc/piperidine):  M = [1..5 ▼]
  候选数估算: ~xxx                ⚠ >1万 / ⛔ >10万
```

| Checkbox | Spinner | 默认 | 覆盖的旧 v4.8 行为 |
|---|---|---|---|
| ☑ 氨基酸缺失 | K=1..10 | ☑ K=1 | multi_loss (含 subset K=1..10) + two_aa subset 等价 |
| ☐ 氨基酸插入 | K=1..5 | ☐ K=1 | peptide_mod +AA + single_aa_mod +AA (新 `_gen_combo_insertion` 函数) |
| ☑ 副产物叠加 | M=1..5 | ☑ M=1 | single_aa_mod ± + multi_mod K=2..5 |
| 联动: K≥1 且 M≥1 | (自动) | ☑ | multi_loss(mod_count=M) — 缺失 + 副产物组合 |

**关键化学推导**: 肽段 + 副产物组合 = multi_loss(K, mod_count=M). 因为肽段扣减 = 多 AA 子集扣减 (mass 等价):
- `-GG + Boc` = `-Gly -Gly + Boc` (旧 peptide_two_mods / 新 multi_loss K=2)
- `-GAG + Boc` = subset K=3 + Boc (旧 peptide_two_mods / 新 multi_loss K=3)
所以单独再开一个"肽段 + 副产物组合" checkbox 是冗余的.

**K 上限调整理由**: 用户案例 — 3DKP+2 缺失 = 8 AA 总损失. v4.7/4.8 上限 K=6 不够用. K=8 subset on N=15 序列 = C(15,8)=6435 候选 (可接受).

### 2. multi_loss 布局 bug 修复

v4.8 缺陷: 勾「多 AA 缺失」checkbox 后, 子参数框架 `sub_multi_loss` 与 `cb_frame` (7 个 checkbox) 都 grid 在 `row=11`, **视觉重叠** — checkbox 被子框架盖住, 用户以为程序出错.

v4.9 修复: 取消 `sub_multi_loss` (不再需要), cb_frame 改为常驻 `row=11`, 三个 Checkbutton 直接内置 K/M Combobox (在 cb_frame 的 row=0/1/2), 不再有 grid 重叠.

### 3. 新修饰: Piperidine amide (Asp/Glu)

Fmoc 脱保护反应中, 哌啶 (piperidine, C₅H₁₁N) 与 Asp/Glu 侧链 -COOH 形成酰胺:

```
R-COOH + HN(C₅H₁₀) → R-CO-N(C₅H₁₀) + H₂O
```

净 element 变化 = +C₅H₁₀N (哌啶残基) - OH (失水) = **C:5;H:9;N:1;O:-1**, 净 mass_delta = **+67.0786 Da**.

适用范围限定 Asp/Glu (其他 AA 无 -COOH 侧链, 不参与反应). 走现有 `_modification_allowed` 过滤机制, 无需新代码.

## 文件改动

| 文件 | 改动 |
|---|---|
| [src/tof/analyze.py](../src/tof/analyze.py) | 加 `_gen_combo_insertion` 函数 + 7 个 v4.9 新参数 (`search_aa_loss` / `aa_loss_count` / `aa_loss_mode` / `search_aa_insertion` / `aa_insertion_count` / `search_byproduct` / `byproduct_max_count`) + `_finalize_result` helper |
| [src/tof/gui.py](../src/tof/gui.py) | 重写 `_build_input_panel`: 7-checkbox → 3-checkbox + 3-Combobox; cb_frame 提升到 self 属性; v4.8 旧 var 全部以 alias 形式保留 (`var_search_multi_loss` / `var_search_single_aa_mod` 等) |
| [src/tof/cli.py](../src/tof/cli.py) | SessionState: 7-tuple `search_flags` → 3-tuple `combo_flags` + 3 个新 int 字段 (`aa_loss_count` / `aa_loss_mode` / `aa_insertion_count` / `byproduct_max_count`); 旧 `search_flags` / `loss_count` / `loss_mode` / `mod_count` 改 @property 兼容 |
| [src/tof/modifications.py](../src/tof/modifications.py) | `MODIFICATIONS['氨基酸转化']` + `MODIFICATION_APPLIES_TO` 各加 1 条 Piperidine amide |
| [data/modifications.csv](../data/modifications.csv) | +1 行 Piperidine amide |
| [src/tof/__init__.py](../src/tof/__init__.py) | `__version__` = "4.8" → "4.9" |
| [tests/test_v4_9_features.py](../tests/test_v4_9_features.py) | 新建, 15 个测试 |
| [tests/test_v4_8_features.py](../tests/test_v4_8_features.py) | `test_gui_app_has_7_checkbox_vars` → `test_gui_app_has_3_checkbox_vars_v4_9`; `test_gui_multi_loss_subframe_hidden_by_default` → 改测 cb_frame + K Combobox 状态 |
| [tests/test_gui_smoke.py](../tests/test_gui_smoke.py) | `var_search_single_aa_mod` → `var_search_byproduct` (新) |
| [tests/test_load_csv.py](../tests/test_load_csv.py) | ALL_MODIFICATIONS 计数 42 → 43 (+ Piperidine amide) |
| [run_all_tests.py](../run_all_tests.py) | 加 `test_v4_9_features` |
| [TOF-Impurity-v4.9.py](../TOF-Impurity-v4.9.py) + .spec | 新建 (复制 v4.8) |

## API 向后兼容

- analyze() 7 个 v4.8 flag 参数**全部保留**, `combo_mode` 字符串仍向后兼容
- GUI v4.8 旧 BooleanVar / StringVar 全部以 alias 形式保留 (`var_search_multi_loss`, `var_search_single_aa_mod`, `var_loss_mode`, `var_loss_count`, `var_mod_count`)
- CLI SessionState.search_flags / loss_count / loss_mode / mod_count 改 @property, 旧调用方代码不变

## analyze() 新 API (推荐)

```python
analyze(..., sequence="...",
        search_aa_loss=True,            # ☑ 氨基酸缺失
        aa_loss_count=1,                # K=1..10
        aa_loss_mode="subset",
        search_aa_insertion=False,      # ☐ 氨基酸插入
        aa_insertion_count=1,           # K=1..5
        search_byproduct=True,          # ☑ 副产物叠加
        byproduct_max_count=1,          # M=1..5
        use_unimod=False)
```

任一 `search_*` 非 None → 走 v4.9 调度, 否则走 v4.8 7 flag.

## 测试

总测试数 147/147 (含 v4.9 新增 17 个):

- Piperidine amide (4): in ALL_MODIFICATIONS, applies_to=Asp/Glu, hits Asp seq, skipped for Gly-only seq
- _gen_combo_insertion (2): subset K=1/2/3, invalid inputs
- analyze() v4.9 params (3): aa_loss_only, byproduct_stacking, loss+byproduct combination
- CLI SessionState (2): v4.9 fields, legacy search_flags property
- GUI 布局 (3): defaults, no collision, 3 comboboxes present
- 回归 (1): 旧 7-flag API 仍向后兼容
- Unimod 与 inline 去重 (2): 副产物叠加+Unimod 同勾 → Unimod 同 mass 跳过; 仅 Unimod → 完整保留

## 发版

`releases/v4.9-onedir/` (~32 MB) + `releases/v4.9-onedir.zip` (~13 MB).

---

## v4.9.1 增量: Unimod 独立框 + 与 inline 去重 (2026-10-01)

### 三个改动

#### 1. Unimod 独立 LabelFrame

把"启用 Unimod 全量修饰库" Checkbutton 从 row=12 裸 Checkbutton 移到独立 ttk.LabelFrame "扩展数据库 (可选)", 视觉上与「组合搜索」分离 (用户之前混淆过 Fe 属于副产物叠加还是 Unimod).

布局:

```
┌─ 组合搜索 ────────────────────────────────┐
│ ☑ 氨基酸缺失 (subset)        K = [1..10 ▼] │
│ ☐ 氨基酸插入                 K = [1..5 ▼]  │
│ ☑ 副产物叠加 (inline 全部)   M = [1..5 ▼]  │
│ 候选数估算: ~xxx                            │
└───────────────────────────────────────────┘

┌─ 扩展数据库 (可选) ──────────────────────┐
│ ☐ 启用 Unimod 全量修饰库 (1560 条, 自动去重) │
└──────────────────────────────────────────┘
```

#### 2. Unimod 与 inline 自动去重

副产物叠加 (或 v4.8 single_aa_mod) + Unimod 同时启用时, Unimod 自动跳过 mass 与 inline ALL_MODIFICATIONS 接近的条目 (round 到 1e-3 Da), 避免 Acetylation/Oxidation/Deamidation 等重复候选.

Unimod 单独启用 (副产物叠加关闭) → 完整保留, 不去重.

#### 3. 标签去歧义

「副产物叠加 (Ac/Boc/Fmoc/piperidine)」→「副产物叠加 (inline 全部修饰)」. 之前的括注仅是例子 (不是穷举), 容易让人误以为只覆盖这 4 个修饰. 实际副产物叠加 = ALL_MODIFICATIONS 全 43 条 inline 修饰 (氧化/脱水/盐加合物/保护基残留/氨基酸转化/二硫键/其他).

### 文件改动

| 文件 | 改动 |
|---|---|
| [src/tof/unimod.py](../src/tof/unimod.py) | `_query_unimod` 加 `skip_masses: Optional[Set[float]]` 参数 |
| [src/tof/analyze.py](../src/tof/analyze.py) | analyze() v4.9 + v4.8 两个分支前都加 inline_masses 去重 |
| [src/tof/gui.py](../src/tof/gui.py) | Unimod Checkbutton 移到独立 ttk.LabelFrame; 副产物叠加标签去歧义 |
| [tests/test_v4_9_features.py](../tests/test_v4_9_features.py) | +2 个 Unimod 去重测试 |


---

## v5.3 (2026-10-24, 已交付) — SPPS 逐 cycle 精确分子量

新需求: 给定肽序列, 按 SPPS 合成顺序算出每个 cycle "全裂下来"的精确分子量.

### 两种形式 (用户确认)

| 形式 | 含义 | 用途 |
|---|---|---|
| 裸肽 (bare) | 完全脱保护 + 完全裂解后的肽 | 对应 MS 谱上的截短杂质峰 |
| 中间体 (intermediate) | 偶联完成、尚未脱保护 (N 端 Fmoc + 各残基侧链保护基) | 真实合成中间体 |

cycle 1 = C 端残基 (SPPS 从 C 端往 N 端接), cycle N = N 端残基.

### 约定 (用户确认)

- 侧链保护基默认按 Fmoc-SPPS 惯例自动套 (Boc/tBu/Trt/Pbf/OtBu), 序列里显式写的 (如 `Lys(Dde)`) 优先
- C 端形式复用现有 `C_TERM_SUFFIXES` (`-OH` / `-NH2` / `-OMe` ...)
- N 端前缀复用 `N_TERM_PREFIXES`; `Fmoc-` 视为保护基 (最终产物里脱掉), `Ac-` 等视为真实修饰 (只出现在最后一个 cycle)

### 文件改动

| 文件 | 改动 |
|---|---|
| [src/tof/spps.py](../src/tof/spps.py) | **新增**: `spps_cycles` / `SppsResult` / `SppsCycle` / `export_spps_csv` / `DEFAULT_SIDE_PROTECTION` |
| [src/tof/gui.py](../src/tof/gui.py) | 根布局 pack → grid (3 行); 新增「SPPS 逐 cycle」页签 (输入 + 模式切换 + 表格 + CSV 导出) |
| [src/tof/__init__.py](../src/tof/__init__.py) | 导出 spps 公共 API |
| [tests/test_spps.py](../tests/test_spps.py) | **新增** 21 个测试 (数值 / 边界 / CSV / GUI) |

### 例子 (H-Gly-Phe-Leu-Lys-OH)

| cycle | 接上残基 | 裸肽 (Da) | 中间体 (Da) |
|---|---|---|---|
| 1 | Lys | 146.1056 | 468.2133 |
| 2 | Leu | 259.1897 | 581.2974 |
| 3 | Phe | 406.2581 | 728.3658 |
| 4 | Gly | 463.2796 | 785.3873 |

中间体 = 裸肽 + 侧链保护基 (Lys-Boc 100.0399) + N 端 Fmoc (222.0678).

### 测试

- 275/275 通过 (原 253 + 新增 22), 0 回归
- 备份: `archive/2026-10-24-v5.2-spps/`
- 产物: `releases/v5.3-onedir/` (24M) + `releases/v5.3-onedir.zip` (10.0M)
- 版本号升到 v5.3 (`__init__.__version__` / GUI 标题 / About / 入口脚本 `TOF-Impurity-v5.3.py` / spec `TOF-Impurity-v5.3-onedir.spec`)
- 打包注: 本机没装 UPX, PyInstaller 打包时会报一个 UPX 子进程的 FileNotFoundError, **不影响结果** (与 v5.2 打包表现一致)

---

## v5.4 (2026-10-24) — SPPS 页增强 (三种质量列 / 保护基下拉 / 一键填入)

v5.3 的 SPPS 页只给两种形式 (裸肽 / 中间体), 保护基只能写在序列文本里, 且算出来的
截短序列没法直接送进「杂质解析」页. v5.4 按用户确认的需求补齐这三块.

### 三种质量形式 (表格列)

| 形式 | 含义 | 用途 |
|---|---|---|
| 裸肽 (bare) | 完全脱保护 + 完全裂解 | 对应 MS 谱上的截短杂质峰 |
| 带Fmoc (fmoc) | 只带 N 端 Fmoc, 侧链保护基已脱 | 对照列: 看 Fmoc 本身贡献多少 |
| 带Fmoc+侧链 (mid) | 偶联完成、未脱保护 (Fmoc + 各侧链保护基) | 真实合成中间体 |

`带Fmoc+侧链 = 带Fmoc + 侧链保护基`, 三列互相自洽.

N 端为 `Ac-` 等**真实修饰**时: 末位 cycle 的「带Fmoc」列没有 Fmoc (只有 Ac);
其余 cycle 仍是 Fmoc. `Fmoc-` 前缀是**保护基**, 裸肽列里不含它.

### 保护基下拉 (表格内编辑)

- 「保护基」列可**双击**弹出下拉框: 候选 = 该残基常用保护基 (Lys: Boc/Mtt/Dde/ivDde/Alloc/Mmt/Pmc/Tos/Z/StBu/Acm/Mob/Trt/Fmoc ...), 也可直接**自定义输入**
- 自定义 token 必须在保护基表里, 否则弹错并拒绝写入
- **表格下拉优先于序列文本**: 下拉改动会**写回序列文本** (文本是唯一真源), 例如
  `H-Gly-Phe-Leu-Lys-OH` → `H-Gly-Phe-Leu-Lys(Dde)-OH`, 序列框实时同步
- 序列文本被手工改过之后再动下拉 → 之前的选择作废 (残基位置可能已变), 提示先点「计算」

### 保护基 ↔ 侧链官能团对应 (下拉候选按官能团给)

下拉候选不再"所有残基给同一份通用清单", 而是**按侧链官能团**分.
**唯一真源 = `data/modifications.csv` 的 `side_chain_prot` 行的 `applies_to` 列**
(写明该保护基能保护哪些残基) —— 改 CSV → 重启即生效, **不用重打包**:

```
side_chain_prot,,,Boc,Boc 保护,100.0399,,Lys;Orn;Dab;Dap;Hyl;His;Trp;Pyl;AEEA,
```

| 官能团 | 残基 | 候选保护基 |
|---|---|---|
| 脂肪胺 (ε/δ/γ/β-NH2) | Lys, Orn, Dab, Dap, Hyl | Boc, Dde, ivDde, Alloc, Mmt, Mtt, Z |
| 咪唑 N | His | Boc, Trt, Tos, Mmt, Z |
| 吲哚 N | Trp | Boc, Trt, Pmc, Tos, Mmt |
| 吡咯啉亚胺 N | Pyl | Boc, Tos |
| 胍基 / 脲基 | Arg, Cit | Pbf, Pmc, Tos |
| 巯基 / 硒醇 | Cys, Pen, Sec | Trt, StBu, Acm, Mob |
| 羟基 / 酚羟基 | Ser, Thr, Tyr, Hyp | tBu, Mmt |
| 侧链羧基 (酯) | Asp, Glu, Aad, gGlu | OMe, OEt, OBzl, OtBu |
| 侧链酰胺 | Asn, Gln | Trt |
| 氨基 + 羧基 (双功能) | AEEA | Boc, OMe, OEt, OBzl, OtBu |

**没有反应性官能团的残基 (Phe, Leu, Ile, Val, Met, Ala, Gly, Pro, Aib, Nle, Nva, Phg, Sar, Bla, C20 …)
不提供保护基下拉** —— 双击「保护基」格只给状态栏提示, 不弹框.

新增保护基的方法: 在 CSV 加一行 `side_chain_prot` (token + 质量 + applies_to 残基列表),
重启程序 —— token 立刻可解析, 并出现在它能保护的那些残基的下拉里.

同时: **侧链已被接枝基团占用时不再自动加保护基** (例 `Lys(AEEA-gGlu)` 的 ε-NH2 已被占用,
不能再套 Boc); 自动保护基默认值也补齐了非标残基 (Orn/Dab/Dap/Hyl→Boc, Pyl→Boc,
Pen/Sec→Trt, Hyp→tBu, Aad/gGlu→OtBu, Cit→Pbf).

### 一键填入杂质解析页

- 双击表格任意非「保护基」列, 或点「填入杂质解析 →」按钮
- 把该 cycle 的**截短序列**填进杂质解析页的「序列 / 分子量」框 (理论侧), 并切到第 1 页签
- 片段 N 端 = 自由氨基 (`H-`); 末位 cycle 保留原 N 端修饰; `Fmoc-` 前缀会被换成 `H-`
  (保护基在裸肽里已经脱掉, 照抄会让理论质量多 222.0678)
- 「实测 m/z」留空, 由用户填实测峰位 —— 理论与实测各归各位

### 文件改动

| 文件 | 改动 |
|---|---|
| [src/tof/spps.py](../src/tof/spps.py) | `SppsCycle.mass_fmoc`; `SppsParse` / `parse_spps` / `format_sequence` (文本 ↔ 结构); `common_protections` / `has_side_protection` / `is_protection` / `known_protections` (候选来自 CSV applies_to) |
| [src/tof/modifications.py](../src/tof/modifications.py) | `_SIDE_CHAIN_PROT_APPLIES_TO` (保护基 → 适用残基, CSV 缺失时的 inline 兜底) |
| [src/tof/data.py](../src/tof/data.py) | CSV 加载器解析 `side_chain_prot` 行的 applies_to 列 → `_SIDE_CHAIN_PROT_APPLIES_TO` |
| [data/modifications.csv](../data/modifications.csv) | 20 条 `side_chain_prot` 行补齐 applies_to (各保护基能保护哪些残基) |
| [src/tof/gui.py](../src/tof/gui.py) | SPPS 页: 「保护基」列 + 单元格下拉编辑 + 三种质量列 + 「填入杂质解析」按钮 + 双击绑定; 4 种显示模式 (裸肽/带Fmoc/带Fmoc+侧链/全部) |
| [src/tof/__init__.py](../src/tof/__init__.py) | 导出 spps 新 API; 版本号 v5.4 |
| [tests/test_spps.py](../tests/test_spps.py) | 带Fmoc 列 / 文本↔结构往返 / 下拉写回 / 自定义保护基校验 / 一键填入 等新测试 |

### 例子 (H-Gly-Phe-Leu-Lys-OH)

| cycle | 接上残基 | 保护基 | 裸肽 | 带Fmoc | 带Fmoc+侧链 |
|---|---|---|---|---|---|
| 1 | Lys | Boc | 146.1056 | 368.1734 | 468.2133 |
| 2 | Leu | - | 259.1897 | 481.2575 | 581.2974 |
| 3 | Phe | - | 406.2581 | 628.3259 | 728.3658 |
| 4 | Gly | - | 463.2796 | 685.3474 | 785.3873 |

把 Lys 保护基改成 Dde (下拉) 后: 序列框变成 `H-Gly-Phe-Leu-Lys(Dde)-OH`,
「带Fmoc+侧链」列 1 → 514.2578, 末位 → 831.4318.

### 自审 bug

| # | 模块 | 描述 | 修复 |
|---|---|---|---|
| 59 | gui.py | 一键填入时原样带上 `Fmoc-` 前缀, 杂质解析页把 `Fmoc-` 当**真实修饰** (+222.0678), 与 SPPS 裸肽列对不上 | 填入时 `Fmoc-` 换成 `H-` (保护基在裸肽里已脱掉) |
| 61 | spps.py | 下拉候选是一份"通用清单", Phe/Leu/Val 等**无反应性官能团**的残基也弹保护基下拉 (Phe 加 Boc 毫无意义); 且胺类候选里混进了 StBu/Acm/Mob (巯基保护基) | 候选表搬到 `data/modifications.csv` 的 `side_chain_prot` 行 `applies_to` 列 (唯一真源, 改 CSV 即生效), 按残基官能团精确对应; 无官能团残基 → 不弹下拉, 只提示 |
| 62 | spps.py | 侧链已被接枝基团占用 (`Lys(AEEA-gGlu)`) 仍自动套 Boc, 质量多算 100.04 | `_resolve_protections` 加 `side_chains` 参数, 占用即跳过自动保护基 |

- **BUG #59 教训**: 跨页面搬序列时, **保护态要重新推导**, 不能照抄文本 —— 每个前缀都要问"它是保护基还是最终修饰".
  见 [CODE_REVIEW_CHECKLIST.md](CODE_REVIEW_CHECKLIST.md) #29.
- **BUG #61 教训**: 下拉候选不能"给一份通用清单" —— 候选必须**由残基的化学官能团推导**.
  见 [CODE_REVIEW_CHECKLIST.md](CODE_REVIEW_CHECKLIST.md) #31.
- **BUG #62 教训**: 自动加保护基前先问"这个官能团**是不是还空着**" —— 已被接枝基团占用就不能再保护.
  见 [CODE_REVIEW_CHECKLIST.md](CODE_REVIEW_CHECKLIST.md) #32.

### 其它

- 备份: `archive/2026-10-24-v5.3-pre-v5.4/`
- 产物: `releases/v5.4-onedir/` + `releases/v5.4-onedir.zip`
- 版本号升到 v5.4 (入口脚本 `TOF-Impurity-v5.4.py` / spec `TOF-Impurity-v5.4-onedir.spec` / GUI 标题 / About)
- 测试: **292/292 通过** (2026-10-25 全量重跑; 21 个测试模块 = 18 bare-function + 3 unittest; v5.4 新增 18 个, test_spps.py 共 39 个)
