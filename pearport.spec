# -*- mode: python ; coding: utf-8 -*-
"""PearPort — PyInstaller spec file for Windows executable build."""

import os
import sys
import glob
import importlib

# Read version from source
sys.path.insert(0, os.path.abspath('.'))
from src import __version__

# Locate pytun_pmd3 package directory (contains wintun.dll loaded via ctypes)
pytun_spec = importlib.util.find_spec('pytun_pmd3')
pytun_datas = []
if pytun_spec and pytun_spec.submodule_search_locations:
    pytun_path = pytun_spec.submodule_search_locations[0]
    pytun_datas = [(pytun_path, 'pytun_pmd3')]

# Locate pymobiledevice3 package directory
pmd3_spec = importlib.util.find_spec('pymobiledevice3')
if pmd3_spec is None or pmd3_spec.submodule_search_locations is None:
    raise RuntimeError(
        'pymobiledevice3 not found. Install it first: pip install pymobiledevice3==8.2.4'
    )
pmd3_path = pmd3_spec.submodule_search_locations[0]

# Locate construct package (pymobiledevice3 dependency with data files)
construct_spec = importlib.util.find_spec('construct')
construct_datas = []
if construct_spec and construct_spec.submodule_search_locations:
    construct_path = construct_spec.submodule_search_locations[0]
    construct_datas = [(construct_path, 'construct')]

# Locate certifi CA bundle
certifi_datas = []
try:
    import certifi
    certifi_datas = [(os.path.dirname(certifi.__file__), 'certifi')]
except ImportError:
    pass

# Collect ALL dist-info metadata so importlib.metadata works at runtime.
# Linux venvs can split packages across lib and lib64, or symlink one to the other.
_dist_infos = {}
for p in sys.path:
    if 'site-packages' in p:
        for dist_info in glob.glob(os.path.join(p, '*.dist-info')):
            _dist_infos.setdefault(os.path.basename(dist_info), dist_info)
_metadata_datas = [(path, name) for name, path in _dist_infos.items()]

# CARTO API key for the Standard map. Not in git, so each builder adds their own.
carto_datas = [('carto_key.txt', '.')] if os.path.exists('carto_key.txt') else []

a = Analysis(
    ['run.py'],
    pathex=[os.path.abspath('.')],
    binaries=[],
    datas=[
        # App static files and templates
        ('src/templates', 'src/templates'),
        ('src/static', 'src/static'),
        # pymobiledevice3 — entire package (has certs, data files, resources)
        (pmd3_path, 'pymobiledevice3'),
    ] + pytun_datas + construct_datas + certifi_datas + carto_datas + _metadata_datas,
    hiddenimports=[
        # pymobiledevice3 core
        'pymobiledevice3',
        'pymobiledevice3.common',
        'pymobiledevice3.lockdown',
        'pymobiledevice3.lockdown_service_provider',
        'pymobiledevice3.usbmux',
        'pymobiledevice3.bonjour',
        'pymobiledevice3.pair_records',
        'pymobiledevice3.osu.os_utils',
        # DVT / location simulation
        'pymobiledevice3.services.dvt.dvt_secure_socket_proxy',
        'pymobiledevice3.services.dvt.instruments.location_simulation',
        'pymobiledevice3.services.amfi',
        # Remote / tunnel
        'pymobiledevice3.remote.remote_service_discovery',
        'pymobiledevice3.remote.tunnel_service',
        'pymobiledevice3.remote.utils',
        # CLI tools (WeTest drivers on Windows)
        'pymobiledevice3.cli.remote',
        'pymobiledevice3.cli.mounter',
        # Flask async support
        'asgiref',
        'asgiref.sync',
        # Common transitive deps that PyInstaller may miss
        'construct',
        'construct.core',
        'construct.lib',
        'cryptography',
        'ifaddr',
        'click',
        'packaging',
        'packaging.version',
        'packaging.requirements',
        # pymobiledevice3 CLI deps
        'inquirer3',
        'readchar',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        'tkinter',
        'matplotlib',
        'numpy',
        'scipy',
        'PIL',
        'pytest',
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PearPort',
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
    icon='src/static/img/favicon.ico' if os.path.exists('src/static/img/favicon.ico') else None,
    uac_admin=False,  # pyuac handles elevation — no double-prompt
)
