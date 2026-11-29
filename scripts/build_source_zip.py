"""打包「源码 + 全部解释文档」→ 仓库根的 TOF-Impurity-v<版本>-source.zip.

用法:
    python scripts/build_source_zip.py

版本号自动从 src/tof/__init__.py 的 __version__ 读取, 不用手改.

包内只放源码 / 数据 / 文档 / 测试 — 不含 build/ dist/ releases/ archive/ __pycache__.
自检: 解压后 `python run_all_tests.py` 应与仓库一致 (本机 416/422).
"""
import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# 根目录单文件 (说明文档 + 入口 + 遗留 Excel 工具)
ROOT_FILES = [
    ".gitignore", "LICENSE", "README.md", "INSTALL.txt", "项目文档",
    "REPORT_HEALTH.md", "run_all_tests.py",
    # 遗留 Excel 工具 (TOF-Parse / TOF-Report 链路)
    "TOF-Parse.py", "TOF-Parse.spec", "TOF-Report.py", "TOF-Report.spec",
    "peak_analyze.py", "peaks.csv", "peak_analyze_example.csv",
    # 运行时依赖! peak_analyze.py 用 importlib 动态加载它 (文件名含连字符),
    # 缺失会导致 test_sequence_filtering / test_peak_analyze / test_tof_wrappers 全挂
    "TOF-Impurity-v3.0.py",
    # PyInstaller runtime hook (被 TOF-Parse.spec / TOF-Report.spec 引用)
    "pyi_rth_stdlib.py",
]

# 目录 → 只收这些后缀 (递归)
DIRS = {
    "src": (".py",),
    "data": (".csv", ".db"),
    "scripts": (".py",),
    "tests": (".py",),
    "docs": (".md", ".csv", ".ini"),
    "memory": (".md",),
    "vba_src": (".bas", ".cls", ".frm"),
}

# data/ 里的大文件不进包: unimod.xml (2.5M, 用 build_unimod_db.py 生成 db),
# amino_acids.json / modifications.json (旧格式, 只被 migrate_json_to_csv.py 用)
DATA_SKIP = {"unimod.xml", "amino_acids.json", "modifications.json"}


def version() -> str:
    text = (ROOT / "src" / "tof" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'__version__\s*=\s*"([^"]+)"', text)
    if not m:
        raise SystemExit("src/tof/__init__.py 里找不到 __version__")
    return m.group(1)


def collect(ver: str) -> list[Path]:
    out: list[Path] = []
    for name in ROOT_FILES:
        p = ROOT / name
        if p.is_file():
            out.append(p)
        else:
            print(f"  ! 跳过缺失: {name}")

    # 当前版本的入口脚本 + PyInstaller spec
    for name in (f"TOF-Impurity-v{ver}.py", f"TOF-Impurity-v{ver}-onedir.spec"):
        p = ROOT / name
        if p.is_file():
            out.append(p)
        else:
            print(f"  ! 跳过缺失: {name}")

    for d, exts in DIRS.items():
        base = ROOT / d
        if not base.is_dir():
            print(f"  ! 跳过缺失目录: {d}/")
            continue
        for p in sorted(base.rglob("*")):
            if not p.is_file() or p.suffix not in exts:
                continue
            if "__pycache__" in p.parts or p.suffix == ".pyc":
                continue
            if d == "data" and p.name in DATA_SKIP:
                continue
            out.append(p)
    return out


def main() -> None:
    ver = version()
    files = collect(ver)
    target = ROOT / f"TOF-Impurity-v{ver}-source.zip"
    if target.exists():
        target.unlink()

    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in files:
            z.write(p, p.relative_to(ROOT).as_posix())

    size_mb = target.stat().st_size / 1024 / 1024
    print(f"\n{target.name}  {len(files)} 个文件  {size_mb:.2f} MB")


if __name__ == "__main__":
    main()
