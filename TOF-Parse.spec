# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for TOF-Parse.exe
#
# 用法:
#   pyinstaller TOF-Parse.spec
#
# 输出:
#   dist/TOF-Parse.exe

a = Analysis(
    ['TOF-Parse.py'],
    pathex=[],
    binaries=[],
    datas=[
        # TOF-Impurity-v3.0.py 作为数据文件打包, peak_analyze 通过
        # importlib.util.spec_from_file_location 动态加载 (在 _MEIPASS 里找)
        ('TOF-Impurity-v3.0.py', '.'),
        # 字典数据
        ('data/amino_acids.json', 'data'),
        ('data/modifications.json', 'data'),
        # Unimod 库 (~550 KB, 1560+ 修饰, 默认打进 exe 直接可用)
        ('data/unimod.db', 'data'),
    ],
    hiddenimports=[
        'openpyxl',
        # TOF-Impurity-v3.0.py 用的 stdlib (动态加载, 不在分析图里)
        'json', 'csv', 're', 'sqlite3', 'itertools',
        'pathlib', 'datetime', 'dataclasses', 'typing',
        'os', 'time', 'sys',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=['pyi_rth_stdlib.py'],
    excludes=['matplotlib', 'numpy', 'pandas', 'scipy', 'PyQt5', 'PyQt6', 'tkinter'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='TOF-Parse',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
