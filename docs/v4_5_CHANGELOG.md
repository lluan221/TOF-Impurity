# TOF-Impurity Changelog (v4.5~v5.1.1)

> **最新版本**: v5.1.1 (2026-10-04) — UI 窗口/标签优化 + 测试基础设施修复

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

