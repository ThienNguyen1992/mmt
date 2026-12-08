# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['agent/main.py'],
    pathex=['.', '../openguard-shared'],
    binaries=[],
    datas=[
        ('../openguard-server/data/domain_categories.csv', 'data'),
        ('agent/tray/icon.ico', 'agent/tray'),
    ],
    hiddenimports=[
        'pystray._win32',
        'PIL._tkinter_finder',
        'tkinter',
        'tkinter.simpledialog',
        'tkinter.messagebox',
        'shared.network_constants',
        'shared.schedule_utils',
        'shared.backoff',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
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
    name='OGKAgent',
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
)
