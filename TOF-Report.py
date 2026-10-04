#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
TOF-Report: 多肽 MS 报告生成 (Pass 2)
======================================

读取**同目录**下的 peaks_draft.xlsx (用户在 Excel 勾选过确认列),
按 RRT 合并信号, 生成:
  - peaks_final.xlsx  (3 列: RRT, UV%, 杂质解析)
  - peaks_final.md    (周报用, 含汇总块: 主产物纯度/质量偏差/isomer数 等)

同目录还需要 project.ini (用于 isomer 检测的理论质量).

用法:
  双击运行, 或命令行:
    TOF-Report.exe

依赖:
  - peaks_draft.xlsx   (TOF-Parse.exe 生成, 已勾选确认列)
  - project.ini        (序列/theoretical_mass 用于 isomer 检测)
"""
import sys
from pathlib import Path


def _app_dir() -> Path:
    """工作目录:
    - PyInstaller 模式 (frozen): .exe 同级目录
    - 开发模式: 当前工作目录 (用户 cd 到项目目录)
    """
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path.cwd()


def main():
    # 强制 UTF-8 输出
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

    # 把同目录加到 sys.path 以便找到 peak_analyze (开发模式)
    app_dir = _app_dir()
    if str(app_dir) not in sys.path:
        sys.path.insert(0, str(app_dir))

    import peak_analyze

    project_ini = app_dir / "project.ini"
    draft_xlsx = app_dir / "peaks_draft.xlsx"
    final_xlsx = app_dir / "peaks_final.xlsx"
    final_md = app_dir / "peaks_final.md"

    # 检查依赖
    if not project_ini.is_file():
        print("=" * 60, file=sys.stderr)
        print("错误: 找不到 project.ini", file=sys.stderr)
        print(f"  路径: {project_ini}", file=sys.stderr)
        print("=" * 60, file=sys.stderr)
        sys.exit(1)

    if not draft_xlsx.is_file():
        print("=" * 60, file=sys.stderr)
        print("错误: 找不到 peaks_draft.xlsx", file=sys.stderr)
        print(f"  路径: {draft_xlsx}", file=sys.stderr)
        print("  提示: 先双击 TOF-Parse.exe 生成 draft", file=sys.stderr)
        print("=" * 60, file=sys.stderr)
        sys.exit(1)

    print(f"读取: {draft_xlsx.name}")
    print(f"项目配置: {project_ini.name}")

    # 解析
    try:
        cfg = peak_analyze._load_project(app_dir)
        peak_analyze.cmd_finalize_project(app_dir, cfg, draft_xlsx, final_xlsx, final_md)
    except SystemExit:
        raise
    except Exception as e:
        print(f"\n错误: {e}", file=sys.stderr)
        sys.exit(1)

    print()
    print("=" * 60)
    print(f"完成:")
    print(f"  {final_xlsx.name}  (Excel 格式)")
    print(f"  {final_md.name}    (周报用, 含汇总块)")
    print()
    print(f"把 {final_md.name} 内容直接贴进周报即可.")
    print("=" * 60)


if __name__ == "__main__":
    main()
