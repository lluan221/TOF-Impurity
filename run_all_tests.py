"""Run all v4.0+ tests. 用法: python run_all_tests.py

Bare-function 风格 (无 unittest / pytest 依赖) + unittest 风格混合跑.
通过自动扫描 tests/ 目录, 不再手写模块列表, 避免漏测.

历史教训 (2026-10-02 修 BUG #57): 原 run_all_tests.py 手写 9 个 TEST_MODULES +
2 个 UNITTEST_MODULES, 漏掉 9 个测试模块 (test_dict_parity / test_protection_groups
/ test_sequence_filtering / test_peak_analyze / test_plotting / test_tof_wrappers
/ test_unimod_loader / test_xlsm_e2e / test_xlsm_structure), 声称的 "147/147"
实际只跑了约 73 个. 改为 glob 自动发现.

历史教训 (2026-10-31 修 BUG #67, v6.0): import 失败的模块只打 [SKIP] 就 continue,
既不计入失败也不影响退出码 —— test_xlsm_structure (缺 pywin32) 的 6 个测试
被静默跳过, 汇总仍显示 "292/292 通过". 现在: import 失败 = ERROR + 非零退出;
unittest.SkipTest / @skipUnless = SKIP 单独计数并打印, 不再混进 passed.
"""
import importlib
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

# 把 tests/ 加入 sys.path 让 test_* 模块可被 import
sys.path.insert(0, str(ROOT / "tests"))

# 自动发现所有 test_*.py (排除 __pycache__)
TEST_DIR = Path(__file__).resolve().parent / "tests"
ALL_TEST_MODULES = sorted(
    p.stem for p in TEST_DIR.glob("test_*.py")
    if p.stem != "__init__"
)

# 分离: 含 unittest.TestCase 的走 unittest, 否则走 bare-function
BARE_MODULES = []
UNITTEST_MODULES = []
LOAD_ERRORS = []
for name in ALL_TEST_MODULES:
    try:
        mod = importlib.import_module(name)
    except Exception as e:
        # v6.0 BUG #67: import 失败 = 整个模块的测试没跑, 必须算错误
        print(f"  [ERROR] {name}: import failed {type(e).__name__}: {e}")
        LOAD_ERRORS.append((name, e))
        continue
    # 检查是否定义 unittest.TestCase 子类
    has_unittest = any(
        isinstance(getattr(mod, attr, None), type)
        and issubclass(getattr(mod, attr), unittest.TestCase)
        for attr in dir(mod)
    )
    if has_unittest:
        UNITTEST_MODULES.append(name)
    else:
        BARE_MODULES.append(name)

failed = []
skipped = 0
total = 0

# 跑 bare-function 风格
for name in BARE_MODULES:
    mod = importlib.import_module(name)
    tests = [getattr(mod, fn) for fn in dir(mod)
             if fn.startswith("test_") and callable(getattr(mod, fn))]
    for fn in tests:
        total += 1
        try:
            fn()
            print(f"  [PASS] {name}.{fn.__name__}")
        except unittest.SkipTest as e:
            skipped += 1
            print(f"  [SKIP] {name}.{fn.__name__}: {e}")
        except Exception as e:
            print(f"  [FAIL] {name}.{fn.__name__}: {type(e).__name__}: {e}")
            failed.append((name, fn.__name__, e))

# 跑 unittest 风格
for name in UNITTEST_MODULES:
    mod = importlib.import_module(name)
    suite = unittest.defaultTestLoader.loadTestsFromModule(mod)
    result = unittest.TextTestRunner(verbosity=0, stream=sys.stderr).run(suite)
    for t in result.failures + result.errors:
        failed.append((name, t[0]._testMethodName, t[1]))
    for t in result.skipped:
        skipped += 1
        print(f"  [SKIP] {name}.{t[0]._testMethodName}: {t[1]}")
    total += result.testsRun

passed = total - len(failed) - skipped
print(f"\n{passed}/{total} passed, {skipped} skipped, "
      f"{len(LOAD_ERRORS)} module load error(s) "
      f"({len(BARE_MODULES)} bare-function modules, "
      f"{len(UNITTEST_MODULES)} unittest modules)")
for name, err in LOAD_ERRORS:
    print(f"  [ERROR] {name}: {type(err).__name__}: {err}")
sys.exit(1 if failed or LOAD_ERRORS else 0)
