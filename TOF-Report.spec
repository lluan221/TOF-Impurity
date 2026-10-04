# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for TOF-Report.exe
#
# 用法:
#   pyinstaller TOF-Report.spec
#
# 输出:
#   dist/TOF-Report.exe

a = Analysis(
    ['TOF-Report.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('TOF-Impurity-v3.0.py', '.'),
        ('data/amino_acids.json', 'data'),
        ('data/modifications.json', 'data'),
        ('data/unimod.db', 'data'),
    ],
    hiddenimports=[
        'openpyxl',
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
    name='TOF-Report',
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
