# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for TOF-Impurity v6.3 (onedir, 推荐使用, 启动 ~0.3s).

Build:
    pyinstaller TOF-Impurity-v6.3-onedir.spec

v6.3 相对 v6.2 的改动:
  · 新增 6 条杂质: 伪脯未完全脱除 (+40) + 5 条 EDT 清除剂加合物
    (+76 Ser/Thr, +92 Cys, +92 Trp, +148 Cys-tBu, +172 Trp-EDT-TFA)
  · 新增类别「清除剂加合物」; 修饰库 123 → 129
  · datas 加 docs/references/EDT_pseudoproline_impurities.md (帮助菜单)
  · 帮助菜单加「EDT / 伪脯杂质机理...」入口

v6.2 改动:
  · 37 个侧链保护基质量按分子式重算 (5 位小数), 修正 9 个错值
  · 新增 17 个保护基, 修饰库 89 → 123
  · 修正 CSV 描述含逗号未加引号 → 整表加载失败
  · 关于对话框加滚动条

v6.1 改动:
  · '-HN2' 提示改 '-NH2'; N 端 NH2-/H2N- 合法
  · Dde / ivDde 质量修正; 保护基丢失按副产物叠加建模
  · v4.9 不再无条件生成 2/3/4 肽候选

沿用 v6.0:
  · SPPS 保护基可清空 (Free 哨兵), 自动保护基不再覆盖
  · 填入杂质解析页保留侧链残基, 只剥保护基
  · 文本改动后先重算, 保护基不再写到错残基
  · 侧链已占用 → 不给保护基候选
  · 批量导入参数对话框按内容高度打开 (按钮不再被裁)
  · data 层 applies_to 空格容错 / forced inline 完整还原

沿用 v5.4:
  · 三种质量列: 裸肽 / 带Fmoc / 带Fmoc+侧链保护基
  · 表格「保护基」列下拉编辑 + 一键填入杂质解析页

沿用 v5.3:
  · 新模块 src/tof/spps.py + 「SPPS 逐 cycle」页签
  · 根布局 pack → grid (状态栏不再被 Notebook 挤没)

沿用 v5.2 内容:
  · 杂质库 63 → 69 (+6, NIST 单同位素校验全部通过)
  · ATOMIC 表扩 F 元素 (TFA covalent modification)
  · GUI 帮助菜单加 Yang 2016 杂质索引入口
  · datas 加 docs/references/Yang2016_AppI_impurity_index.md

沿用 v5.0 瘦身 spec (32M → 22-25M):
  1. datas 白名单: 只打包运行时文件 (砍 unimod.xml 2.4M + *.json 28K + *.sha256 64B)
  2. binaries 过滤: 删 libcrypto-3.dll + libssl-3.dll + _ssl.pyd (~5.2M)
     (项目无网络/SSL/TLS, Tkinter/Tcl 不链接 OpenSSL)
  3. upx_exclude 显式列大 DLL (UPX 压不动)
  4. strip=True (binaries + bootloader)
"""
from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

a = Analysis(
    ['TOF-Impurity-v6.3.py'],
    pathex=[],
    binaries=[],
    # v5.0: 数据白名单 (砍 2.4M unimod.xml + json)
    datas=[
        ('data/amino_acids.csv', 'data'),
        ('data/modifications.csv', 'data'),
        ('data/unimod.db', 'data'),
        # 帮助菜单手动打开的速查文档
        ('docs/references/Yang2016_AppI_impurity_index.md', 'docs/references'),
        ('docs/references/EDT_pseudoproline_impurities.md', 'docs/references'),
    ],
    hiddenimports=['tkinter', 'tkinter.ttk', 'tkinter.filedialog',
                   'tkinter.messagebox', 'tkinter.scrolledtext'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['matplotlib', 'numpy', 'pandas', 'scipy', 'PyQt5', 'PyQt6',
              'wx', 'gtk', 'IPython', 'notebook', 'pytest',
              # v5.0: 项目无网络/HTTPS, 可安全排除
              'ssl', '_ssl',
              # v5.0: 用不到的 stdlib
              'lib2to3', 'unittest', 'pydoc_data', 'doctest'],
    noarchive=False,
    optimize=0,
)

# v5.0: 手动从 a.binaries 删除 libcrypto-3.dll / libssl-3.dll / _ssl.pyd
# PyInstaller excludes=['ssl','_ssl'] 不一定把 DLL 也剔除, 这里显式兜底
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
    name='TOF-Impurity-v6.3-onedir',
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,  # v5.0: 删符号表 (再省 ~100-300K)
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
    strip=True,  # v5.0: strip COLLECT 阶段
    upx=True,
    upx_exclude=[
        # UPX 压不动且增加启动时间, 显式跳过
        'python314.dll',
        'tcl86t.dll',
        'tk86t.dll',
        'sqlite3.dll',
        'VCRUNTIME140.dll',
    ],
    name='TOF-Impurity-v6.3-onedir',
)
