# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for TOF-Impurity v8.3 (onedir, 推荐使用, 启动 ~0.3s).

Build:
    python -m PyInstaller --clean TOF-Impurity-v8.3-onedir.spec

v8.3 主要改动:
  · 自定义组合: -C20-Glu-Glu +6Glu +Ac (不用写分子量)
  · 与 M 比较: 表格/CSV/JSON/报告显示 M±Δ
  · SPPS 侧链连接方式: 先接 / 后接 (默认) / 预装
  · 序列清洗页: 去 α/β/γ、alpha/beta/gamma、位置编号
  · 展开备选 + 可能性分层 (高/中/低) + CSV priority 列
  · 侧链片段缺失 / 重复插入 (+6Glu) / 联合组合
  · 降噪: 2BrZ/ClZ/ClTrt 等罕见条目默认低分
  · AnalysisArgs dataclass + known-token 自定义组合解析
  · 全量 398/404 passed, 6 skipped (xlsm 缺 pywin32), 0 load error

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
    ['TOF-Impurity-v8.3.py'],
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
    name='TOF-Impurity-v8.3-onedir',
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
    name='TOF-Impurity-v8.3-onedir',
)
