# TOF-Impurity 代码审查 Checklist

> 每次新功能提交前, 自审两遍: 第一遍对着这份清单, 第二遍找实现特有的 bug.

---

## A. 输入边界 (必查)

| 项 | 问自己 |
|---|---|
| **None / 空串 / 空 list / 空 dict** | 函数入口能否处理? 返回值是 None 还是 raise? |
| **0 / 负数 / 极值** | 分母、容差、索引能传 0 吗? 范围上下界检查了吗? |
| **单字符 / 超长字符串** | 用户输入 "a" / 1MB 字符串会怎样? |
| **只有 header 没数据** | CSV / TSV 等结构化输入空数据时怎么处理? |
| **数据行多于 header 列** | `csv.DictReader` 对 extra cells 怎么处理? |
| **header 行带 BOM** | Excel 导出常带 UTF-8 BOM (`\xef\xbb\xbf`), `strip()` 不去 BOM |
| **CRLF vs LF vs CR** | Windows / Unix / Mac 三种换行符兼容性 |
| **大小写 / 全角空格** | 用户输入 "GAG" vs "gag" vs "Gag" vs "GAG " (尾空格) |

## B. 文件 I/O 边界

| 项 | 问自己 |
|---|---|
| **文件不存在** | 抛 FileNotFoundError? 用户友好提示? |
| **文件被占用 / 无读权限** | IOError 怎么处理? |
| **编码错误** | UTF-8 BOM (`utf-8-sig`) vs 纯 UTF-8 vs GBK |
| **大文件** | 100MB 文件会不会 OOM? 需要流式处理吗? |
| **并发修改** | 读过程中文件被改 / 删 |
| **路径含空格 / 中文** | `os.path.join` 还是 `pathlib`? |

## C. 数据流 / 类型

| 项 | 问自己 |
|---|---|
| **类型转换静默失败** | `int(float("2.5"))` 静默截断成 2. 改两步解析 + `.is_integer()` |
| **`or` 短路吃 0 / 空串** | `0.0 or default` 返回 default. 改 `None` 显式判断 |
| **Optional 返回 None** | 调用方真的判 None 了吗? |
| **可选字段默认值** | 新增 dataclass 字段时, 旧代码构造时是否兼容? |
| **dict.get vs dict[key]** | get 返 None, [] 抛 KeyError. 防御性代码用 get |

## D. GUI 状态机 (Tkinter 特别)

| 项 | 问自己 |
|---|---|
| **trace_add 副作用** | `set("")` 触发回调 → 改 `_all_rows` → 又触发? |
| **事件冒泡冲突** | `<Button-1>` 绑整列会和 Treeview 默认选中冲突. 改指定列 |
| **widget 销毁顺序** | Toplevel.destroy 不杀父窗口. wait_window 后变量闭包还能访问吗? |
| **modal 对话框** | `grab_set()` + `wait_window()` 是标配. 别忘了 transient |
| **状态栏残留** | 清空筛选 / 清空历史后状态栏文案是否同步? |
| **快捷键冲突** | Ctrl+C 同时被 Entry 和 Treeview 监听? 用 bind_all 时尤其 |

## E. 兼容性 / 回归

| 项 | 问自己 |
|---|---|
| **新参数默认 None** | 加新参数不破坏旧调用 (API 兼容性) |
| **CSV 列名新增** | 老用户 CSV 没这列会怎样? 给合理默认值 |
| **CLI vs GUI 行为分歧** | GUI 改了行为, CLI 同步改了吗? |
| **run_all_tests.py 包含新测试?** | unittest 风格 + bare-function 风格都要包含 |

## F. 错误传播

| 项 | 问自己 |
|---|---|
| **错误信息有上下文** | `raise ValueError("charge")` 比 `raise ValueError("bad")` 好. 带原值: `f"got {v!r}"` |
| **失败汇总不让 GUI 崩** | CSV 批量导入 100 行, 1 行失败不能崩. try/except + failures 列表 |
| **静默 fallback 危险** | `except: pass` 是 anti-pattern. 至少打 log |
| **状态栏用 error 标志** | `_set_status(msg, error=True)` 红字, 用户能看到 |

---

## 实战模板 (新功能动手前先填这个)

```markdown
## 新功能: <一句话>

### 输入边界
- [ ] None / 空串:
- [ ] 0 / 负数:
- [ ] 极值:
- [ ] 单字符 / 超长:
- [ ] Unicode / 全角:
- [ ] BOM:

### 文件 I/O
- [ ] 文件不存在:
- [ ] 编码:
- [ ] 路径:

### GUI 状态机 (Tkinter)
- [ ] trace_add 副作用:
- [ ] 事件冒泡:
- [ ] modal:
- [ ] 状态栏:
- [ ] 按钮 re-entrancy: 慢操作 (≥0.5s) 期间重复点击, 会塞多条到历史. 加 `_busy` 标志 + try/finally 守护

### 兼容性
- [ ] CLI 同步:
- [ ] run_all_tests.py 含新测试:
- [ ] API 新参数默认 None:

### 错误传播
- [ ] 错误信息带原值:
- [ ] 失败汇总不崩:
```

---

## 历史教训 (从 v4.5~v7.0 自审 48 个 bug 提炼)

1. **`csv.DictReader` + None key** (#4) — header 比数据少 cell 时, 多余 cells 的 key 是 None
2. **Excel BOM** (#10) — `strip()` 不去 `\xef\xbb\xbf`, 列名失效
3. **`int(float("2.5"))` 截断** (#9) — 静默, 用户无感知
4. **`0.0 or default`** (#2) — 0/空串被当 falsy, 默认值偷偷覆盖
5. **Tk `<Button-1>` 整列绑** (#5) — 和 Treeview 默认选中冲突
6. **`trace_add` 链式触发** (#3) — set → 回调 → set → 回调... 需要显式状态保护
7. **状态栏文案残留** (#3, #7) — 清空操作后, 状态栏还是旧文案
8. **单结果/多结果行为不一致** (#8) — 同一菜单项, 单结果该用 `export_to_csv`, 多结果用 `export_to_csv_multi`
9. **Dialog 关闭顺序** (#6) — 清空历史没重置筛选变量, 下次用旧 filter 干扰新结果
10. **run_all_tests.py 没覆盖 unittest** — 测试看上去 55 过, 实际新测试根本没跑
11. **`bind_all("<Control-c>")`** (#11) — 拦截所有 widget 的 Ctrl+C, Entry 复制失效. Treeview 用 `tree.bind` 局部绑
12. **`if result.tolerance_ppm` 吃 0.0** (#15) — 跟 #2 同类. 改 `is not None`
13. **日期硬编码** (#27) — 关于对话框写死 `2026-09-14`, 改 `datetime.now().strftime('%Y-%m-%d')`
14. **CSV 列数不足 IndexError** (#29) — `row[0], row[1], row[2], row[3], row[4]` 直接解包, 列数不足时崩. 加 `if len(row) < 5` 友好错误
15. **集成路径未测** (#30, Round 6 教训) — 单测覆盖函数, 但 `_on_import_csv` 走 `filedialog → 参数对话框 → batch → 通知` 全流程没集成测. 写 `tests/test_v4_5_integration.py`, 用 mock 避免 `wait_window` 阻塞
16. **`__all__` 撒谎** (#37) — `"cli"` 在 `__all__` 但没 import. `from tof import cli` ImportError. 改 `from . import cli as cli`
17. **CLI 版本号硬编码** (#38) — CLI 头部写死 "v4.2". 改 `f"v{__version__}"` (局部 import 避免循环)
18. **modifications.csv 列数 < 9 IndexError** (#44) — 同 #29 同类, 用户加新修饰常见. 加 `if len(row) < 9` 友好错误
19. **`_DATA_LAYER_SOURCE` 缺失** (#46) — CSV 加载失败时分支没设值. 改 fallback 时显式赋值
20. **`except Exception` 吞系统异常** (#47, #49) — `KeyboardInterrupt`/`SystemExit`/`MemoryError` 也会被吃掉, 用户按 Ctrl+C 不退出. 窄化到 `(ValueError, KeyError, IndexError)`, 系统异常显式 `raise`
21. **try 块裸异常宽吃** (#48) — `try: sys.stdout.reconfigure() except Exception: pass` 把任何意外都吃掉. 改 `except AttributeError`
22. **GUI 按钮无 re-entrancy 守护** (#50) — 慢操作 (Unimod 0.5s+) 期间重复点击, 会塞多条 `AnalysisResult` 到 history 但 Treeview 只显示最后一条 → 幽灵记录. 加 `_busy` 标志 + try/finally, 状态栏提示忽略
23. **API 边界值未校验** (#51) — analyze() 不拒绝负 mz/theo/tol/ppm, CLI 静默接受 `-5` ppm (fallback 到 Da). 公共 API 入口加显式 `ValueError`. `ppm=0` 保留兼容 (等同 None, 回落 Da-only)
24. **弹窗校验缺失** (#52) — 导入参数对话框只校验容差 > 0, 不校验 ppm < 0. 用户填 `-5`, 弹窗关, 整批跑完才在汇总弹错. 弹窗内同步校验
25. **排序状态不同步** (#55) — `_sort_by` 只改 treeview, 不改 `_all_rows`/`_filtered_rows`. 下次 `_apply_filter` 重填 treeview 时按原始顺序, 用户点的列排序丢失. 排序状态统一存 `_sort_state`, `_apply_filter` 读它应用. 清空历史也要清 `_sort_state`
26. **测试入口手写模块清单, 漏测** (#57) — `run_all_tests.py` 手写 9+2 个模块, 实际仓库 19 个测试模块, 漏 9 个. 项目文档 声称 "147/147 通过" 是假数字. 改用 `glob("test_*.py")` 自动发现
27. **文档示例脱离代码** (#56) — `docs/ADD_NEW_AA.md` Hyp 示例算 `113.04766`, 实际 ATOMIC 5 位算出 `113.0477`. 用户按文档抄触发 isotope 警告. 文档示例必须与代码同步, 必要时跑 `validate_new_aa.py` 验证
28. **pack 顺序挤掉状态栏** (#58, v5.3) — 把主体从 `Panedwindow` 换成 `Notebook` (多一层标签栏 → 请求高度变大) 后, 根布局里最后 pack 的 `side=BOTTOM` 状态栏被挤成 0 高度 (`winfo_ismapped()` = 0, 界面看不到). pack 在请求高度超界时不给最后那个 widget 留位置. 根布局固定三行时改用 **grid** (标题 / 主体 / 状态栏), grid 优先保证每行的请求高度. 改布局后必须实测 `winfo_height()` + `winfo_ismapped()`, 不能只看代码顺序
29. **保护基状态跨页复制** (#59, v5.4) — SPPS 页把序列"填入杂质解析页"时, 原样带上了 `Fmoc-` 前缀. 但 `Fmoc-` 是**保护基** (最终产物里会脱掉, SPPS 裸肽列不含它), 而杂质解析页的 `N_TERM_PREFIXES` 把它当**真实修饰** (+222.0678) → 填过去的理论质量比 SPPS 裸肽列多 222. 跨页面搬序列时, **保护态要重新推导**, 不能照抄文本. 每条序列前缀都要问一句"它是保护基还是最终修饰"
30. **同一事实两处可编辑 → 必须定唯一真源** (#60, v5.4) — 侧链保护基既能在序列文本里写 (`Lys(Dde)`), 又能在表格下拉框里选. 两处都能改, 迟早不一致. 解法: 选**文本为唯一真源**, 表格下拉改动后**写回文本**再重算 (而不是在内存里另存一份 override), 这样"下拉优先"天然成立, 导出/复制/再解析全都跟着文本走. 代价是文本会被规范化 (1-letter → 3-letter), 换来的是不会分叉
31. **下拉候选给"通用清单"** (#61, v5.4) — 保护基下拉原本所有残基共用一份清单, 结果 Phe/Leu/Val 这类**侧链没有反应性官能团**的残基也弹下拉 (给 Phe 加 Boc 毫无意义, 纯属添乱), 而且胺类清单里混进了 StBu/Acm/Mob (那是**巯基**保护基). 候选必须**由残基的化学官能团推导**: 胺 / 咪唑 N / 吲哚 N / 胍基 / 巯基 / 羟基 / 羧基 / 酰胺各一份清单, 官能团不匹配的候选不进 (别把 OtBu 塞进胺类). 无官能团 → 返回空 → **不弹下拉**, 只在状态栏提示. v5.4 把这张表搬到 `data/modifications.csv` 的 `side_chain_prot` 行 `applies_to` 列 (唯一真源, 改 CSV 即生效, 不用重打包)
32. **自动加保护基前先问"官能团还空着吗"** (#62, v5.4) — `Lys(AEEA-gGlu)` 的 ε-NH2 已被接枝基团占用, 再自动套 Boc 就是重复保护, 质量多算 100.04. 自动保护逻辑必须先看**侧链是否已被占用**, 占用即跳过
33. **"清空"必须能在唯一真源里表达** (#63, v6.0) — 文本是唯一真源时, "显式不保护"和"没写保护基"必须区分. 清空下拉若只把 token 删掉, 自动保护基下次重算会把它加回来. 用 0 质量哨兵 `Free` (不进保护基表) 表达, 任何删除/清空操作都要先问: **这个状态在真源里有表示吗?**
34. **跨视图搬序列要逐项分类** (#64, v6.0) — 搬序列不是整串复制: 侧链残基是最终产物的一部分 (保留), 保护基是中间态 (剥掉), 端基要重新推导. 用统一格式化函数 (支持 `prefix` / `start` / `prot_map`), 不要手拼 `main_chain[idx:]` — 手拼必漏侧链
35. **视图缓存 ≠ 当前真源** (#65, v6.0) — 下拉/表格基于上次计算的 `parse`; 文本改过后按旧下标写回会落到**另一个残基**上. 打开编辑器 / 写回前: 若文本 != 生成结果时的文本, 先重算; 再校验目标位置的残基身份 (`expected_aa`), 不要只查下标越界
36. **"不能加"的规则要覆盖所有入口** (#66, v6.0) — 自动保护基路径已检查侧链占用, 下拉候选却没检查 → 用户仍能手选双保护. 校验放在候选生成 / 写入的公共入口, 不能只放在自动路径
37. **测试入口的跳过必须可见且影响退出码** (#67, v6.0) — `import` 失败 ≠ skip: 必须 ERROR + 非零退出. 真 skip (环境依赖) 用 `@skipUnless` 并单独计数打印. 汇总的 "X/X passed" 必须能解释每个没跑的测试; 否则 "全过" 是假数字 (同 #26)
38. **固定尺寸对话框按请求高度开** (#68, v6.0) — 内容增多后写死 `geometry("360x260")` 会把底部按钮裁到屏幕外. 先建控件 → `update_idletasks()` → `winfo_reqwidth/reqheight` 定尺寸再居中; 改布局后实测按钮底边 ≤ 窗口底边 (同 #28 的实测原则)
39. **无条件执行的候选区 = 隐藏的第二个搜索开关** (#74, v6.1) — `analyze()` 的 2/3/4 肽段候选从 v4.2 起就没接任何勾选框, v4.9 加了 K / 三个 checkbox 后它照跑, 于是"缺失 1 个 AA"也冒出四肽. 加搜索开关时, 要反查**所有**无条件生成候选的代码块并逐个接门; 只接新写的那一段 = 用户看到的永远是旧行为. 测试也要断言"未勾选时**不出现**", 只断言"出现的内容合法"会静默放过
40. **同一现象别只修用户写的那一种** (#71/#73, v6.1) — 用户写 `-HN2`, 修法不是把 `-HN2` 塞进后缀表 (会鼓励错误写法), 而是给出明确提示; 用户说"看不出丢了 Fmoc-Lys(ivDde)", 修法不是加一个专用候选, 而是按他的模型 (保护基 = 副产物) 把保护基丢失做成负质量条目, 让既有组合引擎自然命中. 修之前先问: 这是**一种写法**的问题, 还是**模型缺了一块**的问题?
41. **质量表不能靠"抄来的数"** (#75~#78, v6.2) — 保护基表里混进了平均原子量 (Formylation 28.0101) 和少算片段的错值 (Pmc 少 72 Da), 光看小数位发现不了. 规则: (a) 每项必须有 `composition`, 用 `取代基 − H` 反推并与 `ATOMIC` 对齐, 让 `[isotope]` 自检兜底; (b) 有歧义的基团用**厂商保护氨基酸的分子式**仲裁 (Fmoc-Cys(Npys)-OH = C23H19N3O6S2 → Npys 153.98369); (c) 同一质量散落在 inline / CSV / 文档 / 测试四处, 改一处就要全改, 并在测试里钉住新值; (d) 精度与同类数据一致 (残基 5 位 → 修饰也 5 位). 新增保护基先问三件事: 分子式、净质量 (记得减 H)、`applies_to` (它能保护哪些残基)
42. **"个数"参数是精确值还是上限?** (#80, v6.2) — `aa_loss_count`(K) / `aa_insertion_count`(I) 按精确个数枚举 (只枚举 C(n,K)), 而 `byproduct_max_count`(M) 是"最多 M 个" (枚举 1..M). 并排的框语义不同, 用户把 K 调到 2 时, 单残基缺失这个**正确答案直接消失**. 规则: 同一界面上相邻的"个数"参数必须统一为**上限**语义 (K = 最多缺失数, 枚举 1..K); 若某种模式必须精确 (如截断长度), 在界面上写明. 改语义时同步 GUI 的候选数估算公式 (`Σ C(n,k)` 而不是 `C(n,K)`)
43. **同一个事实写两遍, 迟早分叉** (#82, v7.0) — 保护基 ↔ 残基映射同时写在 `保护基残留.applies_to` 和 `side_chain_prot.applies_to`, 实测 21 处不一致; 还有 5 个 token 只有一边有条目. 规则: 多对多映射只能有一个真源, 其它地方在加载期**派生**, 并加启动自检. 派生不只补缺, 还要**覆盖**旧值 — 否则 CSV 里的过时手写值会继续生效
44. **"无条件生成"的候选区 = 隐藏的搜索开关** (v6.1 #74 的续集, v7.0 #81) — 删掉 v4.9 主路径的 2/3/4 肽后, legacy `combo_mode="off"` 仍返回 246,909 个候选. 规则: 删功能时反查所有调用路径 (CLI / GUI / 批量导入 / legacy API), 用 `grep` 找生成器而不是只看当前页面. 判断标准: "关掉所有开关后候选数是否接近只含 inline 修饰"
45. **按"种类"枚举会绕过个数约束** (#86, v7.0) — subset 缺失用残基**种类**做组合, 序列只有 1 个 Gly 也能生成 `-Gly,Gly`; 正确做法是按**位置**枚举 (`combinations(enumerate(seq))`), 天然尊重重复个数. 同组成来自不同位置时再按 `(name, mass)` 去重
46. **批量/CLI/GUI 三条路径都要吃同一份参数** (#85, v7.0) — 批量导入对话框勾了 7 个参数, `ImportRow` 却静默忽略, 每次都跑 legacy `combo_mode`; 复杂序列还被 `resolve_sequence` 压成主链, 保护基上下文丢失. 规则: 参数从 UI 到 `analyze()` 的链路要逐字段验证 (最好写一条端到端测试); 跨页面/跨入口搬序列时保留完整文本, 不要只传 `main_chain`
47. **排序键要覆盖所有命名格式** (#87, v7.0) — `_candidate_component_count` 只数 `" + "`, 把 `-Lys -Fmoc -ivDde` (空格连接) 和 `-Ala, Lys` (逗号连接) 都误算成 1 个组分, 正确答案可能被近似的 3 组分候选挤到后面. 规则: 多维名称先定义统一 tokenizer, 分隔符 (` + ` / ` -` / `, `) 全算; 加一条 `assert cc("-Lys -Fmoc -ivDde") == 3` 钉住
48. **"有空位" ≠ "两个基团不抢同一个位点"** (#88, v7.0) — 每个保护基单独做 applies_to 过滤时都"合法", 但 GAG 只有一个自由 N 端, `+Boc +Fmoc` 仍然会生成. 多保护基组合要做**位点分配** (小型回溯/二分图匹配), 单 AA 组合要先把缺失残基的位点扣掉再判断. 描述里同时标出锚点 (如 `Boc residue（Lys2）`), 让用户能核对对应关系
49. **加列/加字段会挪动硬编码下标** (v8.2) — 结果表新增「与 M 比较」列后, 旧测试仍按 `values[3]` 取 delta_m, 实际取到 `"M44.0095"`; SPPS 新增侧链步骤后, UI 引用了一个未加进 dataclass 的 `main_steps_done`. 规则: (a) 读 Treeview 用列 id/常量, 不要用位置下标; (b) 加列后 grep 所有 `values[N]` / `split("\t")[N]`; (c) UI 引用的每个 `SppsCycle` 字段必须先在 dataclass 声明, 或从已有字段 (`fragment_start == 0`) 推导.

50. **清空状态前先失效缓存/最近结果** (v8.3) — 清空历史后, `_clear_filter()` 的 trace 仍从 `_last_result` 重建表格, 树里又出现 26 行. 规则: 清空/重置操作先设 `_last_result = None`, 再触发 trace; 任何 "清空" 都要问: 依赖的缓存是否还指向上一次结果?
51. **加列/加行会撑大窗口** (v8.3) — 新增「可能性/组」列和过滤行后 `winfo_reqwidth` 1551 > 屏幕 1536. 规则: 加列/控件后跑 `test_window_fits_requested_content`; 优先缩列宽/缩短提示, 不要让 Treeview 请求宽度反向撑大窗口.
52. **count 前缀会和数字开头的 token 冲突** (v8.3) — `+2BrZ` 被拆成 `2 × BrZ` (未知 token). 规则: 解析前先用完整 `count+token` 查表, 命中则视为单个 token; 数字开头 token 的计数显示用 `2*2BrZ`.

53. **同名 dict 不要在两处 new** (v8.3) — `plausibility.py` 自己 new 了一个空的 `MODIFICATION_PRIORITY`, 而 CSV 填充的是 `modifications.MODIFICATION_PRIORITY`; 用户改 priority 不生效, 但被 OVERRIDES 的 2BrZ/Ac 值掩盖, 测试也没发现. 规则: 数据层填充的 dict 只能有一个对象, 其它模块 `from ... import` 同一个; 加测试断言 `A is B`.
54. **新参数要逐条过 GUI/批量/CLI** (v8.3, #46 复发) — 主面板加了 `aa_insertion_mode` / 侧链 / 联合组合, 批量导入弹窗仍把 I 限制在 5, 且没传这三个参数; 批量路径静默退回旧行为. 规则: 加参数后 grep `analyze(` + `SearchControls.params` + `batch_analyze` + 弹窗 `result.append`, 每个入口都要睁眼确认.
55. **测试 `_reload()` 会产生 stale module 引用** (v8.3) — `test_dict_parity` 删除并重导 `tof.*`, 之后 v8.3 测试仍用 import 时拿到的旧函数/旧 dict, 导致全量跑失败但单文件跑通过. 规则: 与可变全局状态交互的测试在函数内 import, 或统一用 `_init_data_layer()` 重置而不是 reload 整个包.

56. **normalized 输出必须可回读** (v8.3) — `+2BrZ*2` 显示成 `+2*2BrZ`, 但旧正则以字母开头, 回读直接 ValueError. 规则: 生成展示文本的函数必须有 `parse(format(x))` 往返测试; 输入语言要覆盖展示语言.
57. **批量行内列不能被弹窗默认吞掉** (v8.3) — CSV 有 `combo_mode` 列, 但批量弹窗总传 v4.9 flags, `combo_mode` 被静默忽略. 规则: 行内显式列优先于弹窗默认; 加一条行内 override 测试.
58. **文档承诺的 fallback 必须实现** (v8.3) — `_enum_truncation_losses` doc 写 "None → fallback subset", 代码却 return [] → 纯质量 + truncation 零候选. 规则: doc/异常文案里的 fallback 要能在代码里指到具体分支.
59. **联合生成器不能偷偷缩窄参数** (v8.3) — cross 模式只取单缺失 + 截断 K≤2, 用户设 K=2 的非连续缺失仍找不到. 若必须限制, 在 UI/文档写明上限, 并让普通路径覆盖更高 K.
60. **state 同步要覆盖 guard 的每个 key** (v8.3) — `_sync_state_from_last` 更新了 mass/flags 却没更新 sequence, fast-path guard 拿旧序列比较. 规则: guard 用到的每个字段, 同步函数都要显式赋值/清空.
61. **组分数 tokenizer 要覆盖所有命名格式** (v8.3, #47 复发) — `-C20-Glu-Glu +6Glu + Ac` 被算成 2 而不是 3. 新命名格式必须加一条 `assert cc(name) == N` 钉住.
62. **可排序的"组"列要按数字排** (v8.3) — 字符串排序 `1, 10, 2`; `1-备` 位置也错. 规则: 带数字标签的展示列在 `_sort_key` 里单独解析数字部分.
63. **展开预算/估算/默认过滤都要考虑"隐藏"** (v8.3) — 备选先吃 200 行预算会挤掉后面组的最佳行; 改序列不触发候选数估算会让长序列同步阻塞; 默认"高+中"隐藏 Unimod/低分匹配且不提示. 规则: 展开先保证每组最佳行; 估算 trace 所有输入; 过滤隐藏匹配时状态栏给出"切全部"提示.
64. **没有 composition 的质量行 = 审计黑洞** (v8.3.1) — `Carbon dioxide adduct` 44.0095 是 CO2 平均分子量, 因该行 composition 为空, `_isotope_self_check` 直接跳过, 一直没暴露; `-NHCH3` 的 composition 少 1 个 H 也因 c_term 段不在自检范围而漏检. 规则: 每条质量行必须有 composition (含 end 基/侧链保护基), 自检覆盖所有 section; 无 composition 的 adduct 要人工用 ATOMIC 反推一次并补上; 质量表里凡是"整数附近"的 adduct 先怀疑平均原子量.

65. **组合枚举别每个组合构造 dict** (v9.0) — 每个缺失/插入组合都 `_residue_comp` + dict 求和, n=50 建库 16s. 规则: 预计算每个位置的标量 mass/carbon, 组合里只做加法; 需要 composition 的条目只保留代表性样本.
66. **同质量不同成因必须合并** (v9.0) — `-Ser` (缺失 N 端 Ser) 与上一 cycle 的 Fmoc 截短是同一分子, 标量质量还会差 0.0001. 规则: 去重键用 0.001 Da + form; 合并 causes/sites, plausibility 取 max.
67. **顶点不是固定 M+1** (v9.0) — 7 肽顶点 M, 20 肽 M+1, 40 肽 M+2, 而且大肽顶点很平 (20 肽 M/M+1/M+2 只差几个百分点). 规则: 用元素组成碳数 Binomial 众数; 匹配留 ±1 邻峰窗口; 输出 `isotope_rank`.
68. **新增页签会改 tab 计数断言** (v9.0) — `test_spps` / `test_v8_2` 的 `len(tabs)==3` 直接挂. 规则: 页签断言用 "包含", 不写精确数量.
69. **`python -m pkg.mod` 别在 `__init__` 提前 import** (v9.0) — `__init__` 导入 reverse 后, `python -m tof.reverse` 触发 runpy 警告, 且可能执行两次. 规则: 可执行模块不要在包 `__init__` 里提前导入; 需要公共 API 时另设导出层.
70. **表头/无表头峰表不能混在同一段文本** (v9.0) — 有表头时 2 列行会按表头报 "缺少 mz 列"; 这是正确行为, 但测试要拆成两次调用. 规则: 解析器语义在 docstring 写死 (有表头 = 全部按列名; 无表头 = 1/2/4+ 列), 不要为 "混合格式" 加隐式回退.
71. **改质量表会漂移 golden 计数** (v9.0) — v8.3.1 把 +44 从平均 44.0095 改成单同位素 43.98983 后, golden K2/M2 候选 365→356、匹配 266→257; 因为当时没跑全量, 一直没发现. 规则: 改任何 mass 都要跑 `test_golden`, 同时更新期望值并在 changelog 写明原因; 全量验收前不要只跑定向测试.
72. **模板要能被找到/生成, 不能只藏在内置 docs** (v9.0) — exe 把模板放 `_internal/docs` 后, 用户点「载入项目」找不到; 而且模板的 peaks.csv 只有表头, 直接选它像"没有模板". 规则: 模板入口放在用户能到的位置 (exe 顶层) + 页面给「生成模板」「载入示例」两个按钮; 空模板要明确提示下一步.

写完一个功能, 对照这份清单打勾, 至少能干掉上面 63 类问题的 80%.

### 沉淀到 项目文档

修复一个 bug 后:
1. 在 `docs/v4_5_CHANGELOG.md` 加新行
2. 在本文件"历史教训"区加一条 (从 [项目文档](../项目文档) 跳过来)
3. 形成闭环: 下次同类问题用 checklist 一次写到位
