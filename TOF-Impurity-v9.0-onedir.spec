# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for TOF-Impurity v9.0 (onedir, 推荐使用, 启动 ~0.3s).

Build:
    python -m PyInstaller --clean TOF-Impurity-v9.0-onedir.spec

v9.0 主要改动:
  · FIO 反向比对: 完整序列 + FIO cycle + 峰表 → Fmoc 中间体杂质库 → 多峰匹配
  · 新页签「FIO 反向比对」; docs/fio_template/ 输入模板随包
  · 包络顶点: 按碳数 Binomial 众数, 匹配 apex ± 邻峰

v8.3.1 主要改动:
  · +44 杂质归因 Boc 脱保护不完全 (氨基甲酸酯) = 43.98983 (单同位素 CO2)
  · 精确质量审计: 铵加合物 +NH3 (17.02656); -NHCH3 composition 修正;
    缺失 composition 的 adduct 补齐; 同位素自检覆盖端基/侧链保护基段
  · 序列清洗页结果可编辑, 手工修正后直接导入杂质解析

沿用 v8.3:
  · 自定义组合: -C20-Glu-Glu +6Glu +Ac (不用写分子量)
  · 与 M 比较: 表格/CSV/JSON/报告显示 M±Δ
  · SPPS 侧链连接方式: 先接 / 后接 (默认) / 预装
  · 序列清洗页: 去 α/β/γ、alpha/beta/gamma、位置编号
  · 展开备选 + 可能性分层 (高/中/低) + CSV priority 列
  · 侧链片段缺失 / 重复插入 (+6Glu) / 联合组合
  · 降噪: 2BrZ/ClZ/ClTrt 等罕见条目默认低分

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
    ['TOF-Impurity-v9.0.py'],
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
        # v9.0 FIO 反向比对输入模板 (project.ini + peaks.csv + 示例)
        ('docs/fio_template', 'docs/fio_template'),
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
    name='TOF-Impurity-v9.0-onedir',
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
    name='TOF-Impurity-v9.0-onedir',
)
