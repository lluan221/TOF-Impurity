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

## 历史教训 (从 v4.5 自审 25 个 bug 提炼)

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

写完一个功能, 对照这份清单打勾, 至少能干掉上面 19 类问题的 80%.

### 沉淀到 项目文档

修复一个 bug 后:
1. 在 `docs/v4_5_CHANGELOG.md` 加新行
2. 在本文件"历史教训"区加一条 (从 [项目文档](../项目文档) 跳过来)
3. 形成闭环: 下次同类问题用 checklist 一次写到位
