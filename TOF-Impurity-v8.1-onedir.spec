# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for TOF-Impurity v8.1 (onedir, 推荐使用, 启动 ~0.3s).

Build:
    python -m PyInstaller --clean TOF-Impurity-v8.1-onedir.spec

v8.1 相对 v8.0 的改动:
  · 候选分组 + 置信层 + 显示上限
  · 高负载后台分析 / 窗口几何持久化
  · CSV 唯一运行时真源 + schema 校验 (DataLayerError)
  · 删除废弃 API / 旧名称
  · 统一序列模型 model/sequence.py (parse_sequence 唯一入口)
  · spps / input_resolver / analyze 共用 SequenceModel
  · 核心搜索拆分 (src/tof/search/) + GUI 模块化 (src/tof/ui/)
  · K=2/M=2 subset ~1.4s → ~35–50ms; golden/benchmark 安全网
  · 删除 2/3/4 肽字典搜索 (与 K/I 数字设置重复; legacy off 候选 24.7 万 → 174)
  · 保护基 ↔ 残基映射统一到 data/modifications.csv 的 side_chain_prot
    (自动派生正向 X residue / 负质量 X 丢失; 修饰库 129 → 133)
  · 保护基候选按序列实际保护态过滤 + 标出锚点残基 + 多保护基位点互斥
  · 候选按 (name, mass_delta) 去重; subset 缺失按位置枚举
  · 批量导入参数真正传给 analyze; 复杂序列保留完整保护基文本
  · GUI: 窗口按屏幕自适应; 缺失模式下拉 + 默认只看匹配
  · 新增 docs/REFACTOR_BACKLOG.md (P1 已做 / P2 / P3)

沿用 v6.3:
  · 伪脯未完全脱除 (+40) + 5 条 EDT 清除剂加合物
  · 帮助菜单「EDT / 伪脯杂质机理...」速查
  · datas 白名单只打包运行时文件 + 两份 help md

沿用 v5.0 瘦身策略:
  1. datas 白名单: 只打包运行时文件 (砍 unimod.xml 2.4M + *.json 28K + *.sha256 64B)
  2. binaries 过滤: 删 libcrypto-3.dll + libssl-3.dll + _ssl.pyd (~5.2M)
  3. upx_exclude 显式列大 DLL (UPX 压不动)
  4. strip=True (binaries + bootloader)
"""
from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

a = Analysis(
    ['TOF-Impurity-v8.1.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('data/amino_acids.csv', 'data'),
        ('data/modifications.csv', 'data'),
        ('data/unimod.db', 'data'),
        # 帮助菜单手动打开的速查文档
        ('docs/references/Yang2016_AppI_impurity_index.md', 'docs/references'),
        ('docs/references/EDT_pseudoproline_impurities.md', 'docs/references'),
        # 批量导入模板 (UTF-8 BOM, Excel 可直接打开)
        ('docs/batch_import_template.csv', 'docs'),
    ],
    hiddenimports=['tkinter', 'tkinter.ttk', 'tkinter.filedialog',
                   'tkinter.messagebox', 'tkinter.scrolledtext'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['matplotlib', 'numpy', 'pandas', 'scipy', 'PyQt5', 'PyQt6',
              'wx', 'gtk', 'IPython', 'notebook', 'pytest',
              # 项目无网络/HTTPS, 可安全排除
              'ssl', '_ssl',
              # 用不到的 stdlib
              'lib2to3', 'unittest', 'pydoc_data', 'doctest'],
    noarchive=False,
    optimize=0,
)

# 显式兜底删除 OpenSSL 相关二进制
a.binaries = [b for b in a.binaries
              if not (b[0].startswith('libcrypto') or
                      b[0].startswith('libssl') or
                      b[0] == '_ssl.pyd')]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='TOF-Impurity-v8.1-onedir',
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=True,
    upx=True,
    upx_exclude=[
        'python314.dll',
        'tcl86t.dll',
        'tk86t.dll',
        'sqlite3.dll',
        'VCRUNTIME140.dll',
    ],
    name='TOF-Impurity-v8.1-onedir',
)
