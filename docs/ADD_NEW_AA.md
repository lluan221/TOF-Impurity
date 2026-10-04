# 添加新氨基酸残基 (Add New Amino Acid Residue)

> 适用: v4.4 / v4.4.1-onedir.  
> 用途: 给数据库新增一个氨基酸残基 (例如羟脯氨酸 Hyp, 瓜氨酸 Cit, β-丙氨酸 βA 等).

---

## TL;DR

**字典会自动重建, 不需要手动跑任何脚本.**

```
编辑 data/amino_acids.csv  →  保存  →  启动 exe  →  新残基立即可用
```

启动时同位素自检会自动验证 mass_mono 与 composition 一致; 不一致会打印 stderr 警告.

---

## 1. 数据怎么流 (1 分钟读懂)

```
data/amino_acids.csv            ← 唯一源数据 (你改这)
        │  import 时加载
        ▼
AMINO_ACID_RESIDUE / NONSTD_RESIDUE   (29 个残基)
        │  import 时构建
        ▼
AA_1TO3                              (22 个 1-letter 码映射)
        │  import 时构建
        ▼
PEPTIDE_DBS                          (2/3/4 肽组合字典, 用于快解析)
```

每一步都是 import 时按 CSV **当场重算**. 改 CSV → 重启 exe → 全部生效.

| 字典 | 文件 | 触发重建 |
|---|---|---|
| `AMINO_ACID_RESIDUE` | `src/tof/data.py` | import `src.tof` |
| `NONSTD_RESIDUE` | `src/tof/data.py` | 同上 |
| `AA_1TO3` | `src/tof/data.py` | 同上 (不变, 已存在的 1-letter 码不动) |
| `PEPTIDE_DBS` | `src/tof/data.py` | 同上 (新增残基会参与所有组合) |

> 如果设置了环境变量 `TOF_DATA_FORCE_INLINE=1`, 跳过 CSV 直接用 `src/tof/residues.py` 里的硬编码字典. **该模式下需要在 residues.py 里同步加**. (普通用户用不到.)

---

## 2. CSV 字段格式

文件: `data/amino_acids.csv`

```
code_3,code_1,name,mass_mono,composition
```

| 列 | 含义 | 是否必填 | 例 |
|---|---|---|---|
| `code_3` | 3-letter 残基码 (大写) | ✅ | `Hyp` |
| `code_1` | 1-letter 码 | 可空 | `J` (留空表示无 1-letter 简写) |
| `name` | 全名 | ✅ | `Hydroxyproline` |
| `mass_mono` | 残基单同位素分子量 (Da) | ✅ | `113.04770` |
| `composition` | 残基分子式, `元素:计数;...` | ✅ | `C:5;H:7;N:1;O:2` |

**关键**:

- `mass_mono` 是**肽链残基形式** (脱水后, 即比游离氨基酸少 H₂O = 18.01056 Da). 例: 游离 Gly 是 C₂H₅NO₂ = 75.03203, 残基 Gly = 57.02147.
- `composition` 0 计数省略, 分号分隔.
- `mass_mono` 保留 **5 位小数** (与 `src/tof/constants.py` 的 ATOMIC 原子量表精度一致).
- 1-letter 码不要和现有的 22 个冲突: `A R N D C Q E G H I L K M F P S T W Y V U O`.

---

## 3. 计算 mass_mono 的两种方法

### 方法 A: 已知游离氨基酸分子式

```
mass_residue = mass(free_AA) - WATER_MASS
WATER_MASS = 18.01056
```

### 方法 B: 已知残基分子式 (推荐)

直接用项目自带的 5 位小数原子量表 ([src/tof/constants.py](../src/tof/constants.py)):

```python
from src.tof.constants import ATOMIC
mass = sum(ATOMIC[elem] * count for elem, count in comp.items())
```

`ATOMIC` 是项目常量, 精度与 [data/amino_acids.csv](../data/amino_acids.csv) 完全一致, 不需要查外部源.

---

## 4. 完整示例 — 添加羟脯氨酸 (Hyp)

### 第 1 步: 算残基分子式和分子量

Hydroxyproline (trans-4-Hydroxy-L-proline):
- 游离氨基酸分子式: C₅H₉NO₃
- 肽残基 (脱水后): C₅H₇NO₂

用项目原子量表计算:

```python
>>> from src.tof.constants import ATOMIC
>>> ATOMIC["C"]*5 + ATOMIC["H"]*7 + ATOMIC["N"]*1 + ATOMIC["O"]*2
113.0477
```

→ `mass_mono = 113.04770` (5 位小数, 尾数 0; REPL 显示 `113.0477` 是 float 4 位四舍五入)

### 第 2 步: 写 CSV

打开 `data/amino_acids.csv`, 末尾追加一行 (保留尾部换行):

```csv
Hyp,,Hydroxyproline,113.04770,C:5;H:7;N:1;O:2
```

> 1-letter 码留空 — Hyp 不进 1-letter 词典 (避免冲突, 也无统一简写).  
> 如果想给 1-letter 码 (例如 `J`), 写 `Hyp,J,Hydroxyproline,...`, 但用户必须在 1-letter 输入时使用该码.

### 第 3 步: 启动验证

```
python TOF-Impurity-v4.4.py
```

启动日志里应看到:

```
[isotope_check] AA 'Hyp': 表 113.04770 vs 重算 113.04770, 差 0.00000 Da (阈值 0.001)  ✓
```

- ✅ 看到这行 = 一切正常, 直接用.
- ⚠️ 看到 `偏差过大` 警告 → mass_mono 与 composition 不匹配, 回头检查算错没.

### 第 4 步: GUI 测试

1. 序列输入框: `Hyp-Gly-Pro`
2. m/z / 电荷: 填实测值, 点 "解析"
3. 结果表格里应包含 Hyp-Gly-Pro 的所有候选

---

## 5. 验证脚本 (一次性, 加完跑一下)

存为 `scripts/validate_new_aa.py` (也可直接放临时位置跑):

```python
"""添加新 AA 后, 验证 CSV / composition / mass / peptide DB 一致."""
from src.tof.data import _init_data_layer
from src.tof.residues import (
    AMINO_ACID_RESIDUE, NONSTD_RESIDUE, AA_1TO3, PEPTIDE_DBS,
)
from src.tof.constants import ATOMIC

_init_data_layer()

print(f"标准 AA: {len(AMINO_ACID_RESIDUE)}")
print(f"非标 AA: {len(NONSTD_RESIDUE)}")
print(f"1-letter: {len(AA_1TO3)}")
print(f"2/3/4 肽组合 (合计): {sum(len(d) for d in PEPTIDE_DBS.values())}")

# 把要验证的残基码改成刚加的
new_aa = "Hyp"

all_aa = {**AMINO_ACID_RESIDUE, **NONSTD_RESIDUE}
assert new_aa in all_aa, f"{new_aa} not loaded!"
mass_tab = all_aa[new_aa]
print(f"{new_aa} 加载后的 mass_mono = {mass_tab}")

# 从 CSV 反算一次, 验证一致性
import csv
with open("data/amino_acids.csv") as f:
    for line in f:
        if line.startswith(new_aa + ","):
            comp = line.strip().split(",")[4]
            comp_dict = dict(p.split(":") for p in comp.split(";"))
            mass_calc = sum(ATOMIC[e] * float(c) for e, c in comp_dict.items())
            diff = abs(mass_tab - mass_calc)
            print(f"{new_aa} composition 重算 mass = {mass_calc}")
            print(f"偏差: {diff:.6f} Da  ({'✓' if diff < 0.001 else '✗ 偏差超阈值'})")
            break
    else:
        print(f"✗ CSV 里没找到 {new_aa}")
```

跑法: `python scripts/validate_new_aa.py`

---

## 6. Inline 兜底字典 (一般不用动)

如果项目以 `TOF_DATA_FORCE_INLINE=1` 运行 (跳过 CSV 用硬编码), 还需要同步更新 [src/tof/residues.py](../src/tof/residues.py):

```python
# src/tof/residues.py
NONSTD_RESIDUE = {
    "Aad": 143.05827,
    "Aib": 85.05279,
    "Orn": 114.07935,
    "Pen": 131.04052,
    "Sec": 150.95365,
    "Pyl": 237.14780,
    "AEEA": 145.07393,
    "C20": 324.26661,
    "gGlu": 129.04261,
    "Hyp": 113.04770,    # ← 加这行
}
```

**默认情况 (无 TOF_DATA_FORCE_INLINE) 下无需做此步**, 加载走 CSV.

---

## 7. onedir vs 源码 vs 重打包

**重要**: CSV 在 onedir 输出里就是普通文本, 可以直接编辑. 大多数情况**不需要重打包**.

| 使用方式 | 编辑哪个 CSV? | 需要重打包? |
|---|---|---|
| 源码 (`python TOF-Impurity-v4.4.py`) | 仓库根的 `data/amino_acids.csv` | ❌ |
| onedir (`v4.4.1-onedir/*.exe`) | `v4.4.1-onedir/_internal/data/amino_acids.csv` | ❌ |
| onedir + 自定义位置 (移动了文件夹) | 仍在 `_internal/data/` 下 | ❌ |

> 这是 onedir 的隐藏优势: exe 启动时通过 PyInstaller 的 `_MEIPASS` 指向 `_internal/`, 相对路径 `data/amino_acids.csv` 自动解析到 `_internal/data/amino_acids.csv`. 直接编辑 + 重启 exe 即可, 不经 pyinstaller.

**唯一需要重打包的场景**: 把改完的版本**分发给别人**时 (你改了, 同事没改, 不一致). 命令:

```bash
pyinstaller --onedir --windowed --name TOF-Impurity-v4.4-onedir \
    --add-data "data;data" \
    --hidden-import tkinter --hidden-import tkinter.ttk \
    --exclude-module matplotlib --exclude-module numpy \
    --exclude-module pandas --exclude-module scipy \
    TOF-Impurity-v4.4.py
```

`--add-data "data;data"` 把改后的 CSV 塞进 `_internal/data/`. 重新分发整个 `v4.4.1-onedir/` 文件夹即可.

---

## 8. 常见问题

**Q: 改了 CSV 后必须重启程序吗?**
A: 是的. 字典在 import 时构建, 运行期不监听 CSV 变化.

**Q: 1-letter 码能不能用小写?**
A: 不行. 项目所有 1-letter 输入都先 `upper()` 后再查表, 但 CSV 里**留大写**以保持一致风格.

**Q: 同位素自检警告 mass 偏差过大怎么办?**
A: 90% 是 mass_mono 抄错. 用第 5 节的脚本重算, 取 5 位小数, 替换 CSV 里的旧值.

**Q: 我能加 D 型氨基酸吗?**
A: 残基数据上 D 和 L 质量一样, mass 直接抄 L 的. 如果要在 name 里标注, 加 `D-Hydroxyproline` 这种命名, code_3 用 `Dhp` 等不冲突的码.

**Q: 同位素标记得多少位?**
A: 5 位. 与 [src/tof/constants.py](../src/tof/constants.py) 原子量表精度一致. 多写无害, 但低于 5 位会触发自检警告.

**Q: 添加后 PEPTIDE_DBS 没包含新 AA 的组合?**
A: 不可能. PEPTIDE_DBS 在 `_init_data_layer` 里基于**当前所有残基**全量重建, 不存在缓存. 重启程序即生效.

---

## 9. 速查表 — Step-by-step

```
□ 1. 算新 AA 的分子式 (peptide residue form, 即 -H₂O)
□ 2. 用 ATOMIC 算 mass_mono (5 位小数)
□ 3. 编辑 data/amino_acids.csv, 末尾追加一行
□ 4. (可选) 同步 src/tof/residues.py 的 NONSTD_RESIDUE (仅 FORCE_INLINE)
□ 5. 启动 exe, 看同位素自检 0 警告
□ 6. (可选) 跑 scripts/validate_new_aa.py
□ 7. GUI 里用 3-letter 测一次: Hyp-Gly-Pro
□ 8. (分发时) pyinstaller --onedir 重打包, 替换 v4.4.1-onedir 文件夹
```
