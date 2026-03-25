# -*- mode: python ; coding: utf-8 -*-
"""
CodeNexus AI - PyInstaller Spec
Tüm modülleri ve bağımlılıkları içeren temizlenmiş yapılandırma.
"""

import os
import glob

block_cipher = None

# Projedeki tüm Python dosyalarını hidden import olarak ekle
hidden_imports = [
    'app',
    'config',
    'router',
    'engine',
    'file_manager',
    'providers',
    'providers.base_provider',
    'providers.groq_provider',
    'providers.sambanova_provider',
    'fastapi',
    'uvicorn',
    'requests',
    'dotenv',
    'python-dotenv',
    'pydantic',
    'groq',
    'openai',
    'httpx',
]

a = Analysis(
    ['app.py'],
    pathex=['.'],
    binaries=[],
    datas=[
        ('.env', '.'),
        ('templates', 'templates'),
        ('static', 'static'),
    ],
    hiddenimports=hidden_imports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'numpy', 'pandas', 'scipy', 'PyQt5'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='backend',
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
