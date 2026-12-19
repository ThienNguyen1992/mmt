# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec building both OGKAgent.exe (Windows Service) and OGKAgentTray.exe (User Tray)."""

service_a = Analysis(
    ['agent/service/windows_service.py'],
    pathex=['.'],
    binaries=[],
    datas=[('../openguard-server/data/domain_categories.csv', 'data')],
    hiddenimports=[
        'win32timezone',
        'servicemanager',
        'win32serviceutil',
        'win32service',
        'win32event',
        'win32crypt',
        'win32security',
        'ntsecuritycon',
        'agent.core.network_constants',
        'agent.core.backoff',
        'agent.shared_utils.app_names',
        'agent.shared_utils.policy_history',
        'agent.shared_utils.request_limits',
        'agent.shared_utils.schedule_utils',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
service_pyz = PYZ(service_a.pure)
service_exe = EXE(
    service_pyz,
    service_a.scripts,
    service_a.binaries,
    service_a.datas,
    [],
    name='OGKAgent',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon='agent/tray/icon.ico',
)

tray_a = Analysis(
    ['agent/tray/tray_app.py'],
    pathex=['.'],
    binaries=[],
    datas=[('agent/tray/icon.ico', 'agent/tray')],
    hiddenimports=[
        'pystray._win32',
        'PIL._tkinter_finder',
        'tkinter',
        'tkinter.simpledialog',
        'tkinter.messagebox',
        'agent.core.network_constants',
        'agent.shared_utils.app_names',
        'agent.shared_utils.policy_history',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
tray_pyz = PYZ(tray_a.pure)
tray_exe = EXE(
    tray_pyz,
    tray_a.scripts,
    tray_a.binaries,
    tray_a.datas,
    [],
    name='OGKAgentTray',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon='agent/tray/icon.ico',
)
