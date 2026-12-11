# -*- mode: python ; coding: utf-8 -*-
import os
import platform

from PyInstaller.utils.hooks import collect_data_files

match platform.system():
    case 'Windows':
        exe_name, coll_name = 'BookOrbit RPC', 'BookOrbit RPC'
        app_icon = 'images/icons/icon.ico'
    case 'Darwin':
        exe_name, coll_name = 'bookorbit-rpc', 'bookorbit-rpc'
        app_icon = 'images/icons/icon.icns'
    case _:
        exe_name, coll_name = 'bookorbit-rpc', 'BookOrbit RPC'
        app_icon = None

a = Analysis(
    ['src/bookorbit_rpc/__main__.py'],
    pathex=['src'],
    binaries=[],
    datas=[
        ('bookorbit_rpc.ini', '.'),
        ('images/assets', 'images/assets'),
        ('images/icons', 'images/icons'),
        *collect_data_files('certifi'),
        *collect_data_files('language_data'),
    ],
    hiddenimports=[],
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
    [],
    exclude_binaries=True,
    name=exe_name,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=os.getenv('MACOS_ARCH'),
    codesign_identity=None,
    entitlements_file=None,
    icon=app_icon,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name=coll_name,
)

if platform.system() == 'Darwin':
    app = BUNDLE(
        coll,
        name='BookOrbit RPC.app',
        icon='images/icons/icon.icns',
        bundle_identifier='com.bookorbitrpc.desktop',
        info_plist={
            'CFBundleName': 'BookOrbit RPC',
            'CFBundleDisplayName': 'BookOrbit RPC',
            'NSAppleEventsUsageDescription': (
                'BookOrbit RPC requires permission for '
                '"System Events" to run at startup.'
            ),
        },
    )