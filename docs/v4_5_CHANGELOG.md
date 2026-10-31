# TOF-Impurity Changelog (v4.5~v6.0)

> **最新版本**: v6.0 (2026-10-31) — 接管审查后的 bug 修复版 (SPPS 页 + 测试入口 + 数据层)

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
- v6.0 onedir 产物**尚未打包** (用户未要求); 需要时执行
  `python -m PyInstaller --clean TOF-Impurity-v6.0-onedir.spec`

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
