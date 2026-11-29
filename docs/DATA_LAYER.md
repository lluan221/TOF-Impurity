# TOF-Impurity 数据层说明

> v5.1 适配: 数据层已从 v3.0 的 JSON 格式迁移到 CSV (v4.0+).
> 本文档解释当前的 CSV 数据层架构与维护流程.
>
> 历史: v3.0 用 `data/amino_acids.json` + `data/modifications.json`. v4.0 迁移到
> CSV, 因为 CSV 更易用 Excel/Numbers 编辑、diff 友好、同位素自检可在导入时跑.
> 仓库里 `data/*.json` 文件已废弃 (保留仅为兼容老 v3.0 重打包产物, 不再加载).

## 架构总览

```
数据源                                  加载机制                   运行时使用
─────────────────────────────────────────────────────────────────────────
data/amino_acids.csv         ┐
                             ├──> _init_data_layer() ──> AMINO_ACID_RESIDUE
data/modifications.csv       ┘    (模块 import 时)        MODIFICATIONS
                                                 N_TERM_PREFIXES / C_TERM_SUFFIXES
                             │                     _SIDE_CHAIN_PROT_GROUPS
                             │                          ALL_MODIFICATIONS
                             │
                             ↓ 缺失/失败则回落到 inline
                             │
inline 字典 (src/tof/residues.py  ──────────────>  (同上一份全局变量, 就地 mutate)
              + src/tof/modifications.py)

data/unimod.db            ──> _ensure_unimod() ───> analyze(use_unimod=True)
   (scripts/build_unimod_db.py 生成)   (懒加载 SQLite)     _query_unimod() 范围查询
                                                            LIMIT 50, 索引 idx_mod_mass
```

## 关键设计原则

1. **CSV 优先, inline 兜底**: CSV 找不到或解析失败时, warn 一行并继续用内联字典, 零功能损失.
2. **就地 mutate 而非重绑定**: `AMINO_ACID_RESIDUE` 等全局名字始终存在; CSV 加载是 `.clear() + .update()`, 保证 `from module import X` 的旧代码不会 AttributeError.
3. **Unimod 懒加载**: 默认不打开 SQLite. `analyze(..., use_unimod=False)` 时完全不连 db.
4. **容差匹配避免淹没**: SQL `LIMIT 50` 把单次查询返回行数限制在合理范围, 不会让 2000+ 候选淹没本地精选.
5. **多源候选排序**: 现有排序键 `(not matched, |deviation|)` 不变; Unimod 候选天然偏差更小, 会自动冒到前面.

## 数据文件清单

| 文件 | 角色 | 何时被读 | Schema |
|---|---|---|---|
| `data/amino_acids.csv` | 20 标准 + 19 非标氨基酸残基 | 模块导入时 (`_init_data_layer`) | 5 列: code_3, code_1, name, mass_mono, composition |
| `data/modifications.csv` | 92 条 category 行 (按 13 类) + N/C 端 + 侧链保护基 (运行时派生 37 条「保护基丢失」+ 4 条缺失的正向 residue = 133) | 模块导入时 | 9 列 + 可选 priority: section, category, name, token, description, mass, unimod_id, applies_to, composition, priority |
| `data/unimod.db` | Unimod SQLite (~544 KB, 1560 mods + 2826 specs) | `analyze(use_unimod=True)` | SQLite 3 表 (modifications / specificities / metadata) |
| `data/unimod.xml` | Unimod XML 缓存 (~2.5 MB) | `scripts/build_unimod_db.py` | Unimod 官方 XML |
| `data/unimod.xml.sha256` | XML 缓存校验码 | `scripts/build_unimod_db.py` | 64 字节 hex |

> 注: 仓库内还存在 `data/amino_acids.json` / `data/modifications.json` (v3.0 遗留),
> 当前**不加载**, 仅供老版本 v3.0 重打包产物兼容 (v4.0+ 不再使用).

## CSV Schema 详解

### amino_acids.csv

```csv
# schema_version=2
code_3,code_1,name,mass_mono,composition
Ala,A,Alanine,71.03713,C:3;H:5;N:1;O:1
...
```

| 列 | 含义 | 必填 | 例 |
|---|---|---|---|
| `code_3` | 3-letter 残基码 (大写) | ✅ | `Hyp` |
| `code_1` | 1-letter 码 | 可空 | `J` (留空 = 无 1-letter 简写) |
| `name` | 全名 | ✅ | `Hydroxyproline` |
| `mass_mono` | 单同位素分子量 (Da, 5 位小数) | ✅ | `113.04770` |
| `composition` | 残基分子式, `元素:计数;...` | ✅ | `C:5;H:7;N:1;O:2` |

完整添加教程: [docs/ADD_NEW_AA.md](ADD_NEW_AA.md)

### modifications.csv

```csv
# schema_version=2
# sections (per first column): category | n_term_prefix | c_term_suffix | side_chain_prot
# columns: section,category,name,token,description,mass,unimod_id,applies_to,composition,priority
section,category,name,token,description,mass,unimod_id,applies_to,composition,priority
category,氧化,Oxidation (+O),,甲硫氨酸/色氨酸氧化,15.9949,35,Met;Trp;His;Cys;Tyr;Phe,O:1,90
n_term_prefix,,,H-,自由氨基 (H-),0.0000,,,,
c_term_suffix,,,-OH,自由羧酸 (-OH),0.0000,,,,
side_chain_prot,,,Boc,Boc 保护,100.05246,,,,55
```

| 列 | 含义 | 必填 | 例 |
|---|---|---|---|
| `section` | 行类型 (决定后续列怎么解析) | ✅ | `category` / `n_term_prefix` / `c_term_suffix` / `side_chain_prot` |
| `category` | 修饰类别 (仅 `category` 段需要) | 条件 | `氧化`, `保护基残留` |
| `name` | 修饰名 (用于 `analyze` 输出) | 条件 | `Oxidation (+O)` |
| `token` | 解析 token (N/C 端前缀/侧链保护基用) | 条件 | `H-`, `-OH`, `Boc` |
| `description` | 中文描述 | ✅ | `甲硫氨酸/色氨酸氧化` |
| `mass` | 修饰质量 (Da, 5 位小数; 4 位仍兼容) | ✅ | `15.99491` |
| `unimod_id` | 对应 Unimod 编号 (可空) | ❌ | `35` (Oxidation) |
| `applies_to` | 适用残基 (分号分隔, 空 = 非特异) | ❌ | `Met;Trp;His;Cys;Tyr;Phe` |
| `composition` | 修饰分子式, 用于同位素自检 | ❌ | `O:1` |
| `priority` | v8.3 可能性分 0-100 (高≥70 / 中≥40 / 低<40). 当前所有 category / side_chain 行已填; 空 = 代码 fallback | ❌ | `90` |

`section` 字段决定每行被解析到哪个全局字典:

| section | 影响 |
|---|---|
| `category` | 写入 `M.MODIFICATIONS[category][name] = mass` + `M.ALL_MODIFICATIONS[name] = (mass, category)` + `M.MODIFICATION_APPLIES_TO[name]` |
| `n_term_prefix` | 写入 `M.N_TERM_PREFIXES[token] = (description, mass)` |
| `c_term_suffix` | 写入 `M.C_TERM_SUFFIXES[token] = (description, mass)` |
| `side_chain_prot` | 写入 `M._SIDE_CHAIN_PROT_GROUPS[token] = mass` |

> 每个 `side_chain_prot` token 会自动派生两类条目:
> 正向「X residue」(类别 `保护基残留`, 质量 = `mass`) 和负质量「X 丢失」
> (类别 `保护基丢失`, 质量 = `-mass`), 分别由 `_install_protection_residue_entries()`
> / `_install_protection_loss_entries()` 生成. **不要在 CSV 里手写这些派生条目**;
> 即使手写了, 其 `applies_to` 也会在加载时被 `side_chain_prot` 覆盖.
> `side_chain_prot.applies_to` 是保护基 ↔ 残基映射的唯一真源.

## 维护流程

### A. 修改本地精选 (CSV)

1. 编辑 `data/amino_acids.csv` 或 `data/modifications.csv` (保持 schema_version=1/2)
2. 重跑测试: `python run_all_tests.py`
3. 重新打包 exe (如果走 PyInstaller 路线)

**CSV 编辑安全提示**:
- `mass_mono` 5 位小数必须与 `src/tof/constants.py` 的 ATOMIC 表精度一致
- 修改 mass 前建议同时改 inline 字典作为对照 (然后看哪个生效)
- 同位素自检在 `_init_data_layer` 末尾跑 (`_isotope_self_check`), 偏差 > 0.002 Da 会 warn 到 stderr
- 添加新行: 行数不足 / 字段缺失会有友好 ValueError (BUG #29 / #44 修复)

### B. 更新 Unimod 库

Unimod 官方约季度更新一次。需要更新时:

```bash
python scripts/build_unimod_db.py --force    # 强制重新下载 XML 并重建 db
python scripts/build_unimod_db.py --check    # 只检查是否有更新, 不重写 db
```

构建脚本会:
- 主 URL `https://www.unimod.org/xml/unimod.xml`
- 备用 URL `https://raw.githubusercontent.com/HUPO-PSI/unimod/master/xml/unimod.xml`
- sha256 校验缓存命中
- 原子替换 db (失败时保留 `.db.bak`)

### C. 自定义数据而不重打包

PyInstaller 打包后的 exe 启动时按以下顺序查找 `data/` 目录:

1. `Path(sys.executable).parent / "data"` — **用户覆盖** (exe 同级)
2. `Path(sys._MEIPASS) / "data"` — PyInstaller 临时目录
3. `Path(__file__).parent / "data"` — 源码模式

所以你可以直接编辑 exe 同级的 `data/amino_acids.csv` 来覆盖默认字典, 无需重打包:

```
dist/
├── TOF-Impurity.exe
└── data/                          # ← 用户自建, 优先级最高
    ├── amino_acids.csv             # 自定义残基 (覆盖)
    └── modifications.csv           # 自定义修饰 (覆盖)
```

### D. 完全离线运行

不接 Unimod: 直接用 `analyze()` 不传 `use_unimod=True` (默认).
不下载 XML: 把已有的 `data/unimod.xml` + `.sha256` 拷到目标机器, 构建脚本会自动复用缓存.

### E. 强制使用 inline 字典 (测试 / 调试)

```bash
TOF_DATA_FORCE_INLINE=1 python -c "import tof; print(tof._DATA_LAYER_SOURCE)"
# 输出: inline (forced)
```

注意: inline `src/tof/modifications.py` **故意保留为旧版** (v4.9 = 43 条), 作为
CSV 缺失时的 fallback. 不要手动把 inline 同步到 CSV 最新版, 否则失去 fallback 价值.

## 公共 API 不变性

以下函数/类的签名在 v3.0 → v5.1 数据层扩展中**完全不变** (保证已有调用方零修改):

- `sequence_mass(sequence: str) -> Tuple[str, float]`
- `compute_neutral_mass(mz: float, charge: int) -> float`
- `parse_complex_sequence(input_str: str) -> ComplexSequence`
- `predict_mz(neutral_mass, max_charge, adduct) -> List[Tuple[int, float]]`
- `MatchCandidate`, `AnalysisResult`, `ComplexSequence` (dataclass)
- `analyze(theoretical_mass, observed_mz, charge, tolerance_da, tolerance_ppm, search_combinations)` — 新增可选参数 `use_unimod: bool = False` (v3.0+), 后续版本继续追加可选参数 (v4.8 7 flag, v4.9 3-tuple combo)

新增私有 API (带下划线前缀, 不建议外部调用):

- `_DATA_LAYER_SOURCE` — `"inline"` / `"inline (forced)"` / `"csv (amino_acids.csv, modifications.csv, ...)"`
- `_resolve_data_path(name)` — 三级回退定位数据文件
- `_init_data_layer()` — 启动时 CSV 替换 inline
- `_ensure_unimod()` / `_query_unimod()` — Unimod 懒加载 + 范围查询

## 故障排查

| 现象 | 原因 | 修复 |
|---|---|---|
| 启动看到 `[data] CSV load failed ...; using inline` | CSV 文件损坏或 schema 不对 | 检查 csv 语法; 确保 `schema_version` 字段存在 |
| `[unimod] data/unimod.db not found` | db 未生成 | 跑 `python scripts/build_unimod_db.py` |
| `[unimod] db corrupt ...; Unimod search disabled` | db 文件损坏 | 删除 `data/unimod.db` 后重建 |
| 用 CSV 后 `analyze()` 输出和 inline 模式不一样 | CSV 字典有手抖修改 | parity 测试会捕捉; 对照 v3.0 inline 值修复 CSV |
| `parse_complex_sequence` 解析失败 | N/C 端不在 CSV 中 | 加到 `modifications.csv` 的 `n_term_prefixes` / `c_term_suffixes` 段 |
| 同位素自检警告 `表 X vs 重算 Y, 差 0.XXX Da` | `mass_mono` 与 `composition` 不一致 | 重算 5 位 mass 后改正 |

## VBA / Excel 端说明

**本次更新未触动 VBA/Excel 双轨**.

`TOF-Impurity-v3.0.xlsm` (1.3 MB) 与 `build_tof_impurity.py` 的常量是手抄各一份, 独立维护.
xlsm 用户只跑 Python 生成的 CSV/JSON 结果, 不直接读 `data/*.csv`.

## 测试

```bash
python run_all_tests.py         # 跑全部 (glob 自动发现, 含 19 个模块)
python tests/test_dict_parity.py # 数据层等价性 + 回退 (v5.1: CSV vs inline)
python tests/test_unimod_loader.py # Unimod 集成 (1560 mods 验证)
```

测试都是无依赖的 (用 stdlib unittest 风格), 不需要 pytest.

## 性能基准 (参考)

| 操作 | 耗时 |
|---|---|
| CSV 加载 + 字典 mutate | < 50 ms |
| `analyze(combo_mode="off")` | ~2 ms (174 候选; v7.0 删除多肽段前是 1.6 s / 24.7 万候选) |
| `analyze(K=2, M=2, 22 残基)` | ~0.14 s (subset) / ~0.01 s (truncation) |
| `analyze(use_unimod=True)` 范围查询 | +5–10 ms (索引加速) |

环境: Python 3.14, AMD Ryzen / Intel i5, 单核
