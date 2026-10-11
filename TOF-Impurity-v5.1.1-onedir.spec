# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for TOF-Impurity v5.1.1 (onedir, 推荐使用, 启动 ~0.3s).

Build:
    pyinstaller TOF-Impurity-v5.1.1-onedir.spec

v5.1.1 相对 v5.1 纯 hotfix (UI 调整, 数据/逻辑零改动):
  - 默认窗口 1280x900 → 1280x720
  - minsize 1000x600 → 1000x540
  - 标签 K=/K=/M= → 缺N=/插N=/叠M=
沿用 v5.0 瘦身 spec (32M → 22-25M):
  1. datas 白名单: 只打包 3 个运行时文件 (砍 unimod.xml 2.4M + *.json 28K + *.sha256 64B)
  2. binaries 过滤: 删 libcrypto-3.dll + libssl-3.dll + _ssl.pyd (~5.2M)
     (项目无网络/SSL/TLS, Tkinter/Tcl 不链接 OpenSSL)
  3. upx_exclude 显式列大 DLL (UPX 压不动)
  4. strip=True (binaries + bootloader)
"""
from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

a = Analysis(
    ['TOF-Impurity-v5.1.1.py'],
    pathex=[],
    binaries=[],
    # v5.0: 数据白名单 (砍 2.4M unimod.xml + json)
    datas=[
        ('data/amino_acids.csv', 'data'),
        ('data/modifications.csv', 'data'),
        ('data/unimod.db', 'data'),
        # v5.2: Yang 2016 杂质索引 MD (帮助菜单手动打开)
        ('docs/references/Yang2016_AppI_impurity_index.md', 'docs/references'),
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
    name='TOF-Impurity-v5.1.1-onedir',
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
    name='TOF-Impurity-v5.1.1-onedir',
)