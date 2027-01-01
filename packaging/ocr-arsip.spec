# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec untuk OCR Arsip (desktop).
#
# Build di OS target (Windows untuk installer .exe, Linux untuk AppImage).
# Output --onedir (COLLECT) WAJIB: Velopack mem-paket dan meng-update sebuah
# folder, tidak kompatibel dengan --onefile.
#
# Data termuat:
# - pyproject.toml (sumber tunggal versi, dibaca core/version.py setelah dibekukan)
# - skills/, ui/assets/
# - data RapidOCR (model .onnx + YAML) dan pustaka native onnxruntime
#
# Jangan masukkan: referensi/, workbook kantor, PDF sampel, .env, atau token.
# core/engine/_google_build_config.py dibuat saat build oleh
# packaging/embed_google_credentials.py (diabaikan .gitignore) dan ikut
# dianalisis PyInstaller karena diimpor google_credentials.py.

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_dynamic_libs

block_cipher = None
project_root = Path(SPECPATH).resolve().parent

# RapidOCR membawa data model (.onnx + YAML) dan submodule yang diimpor
# dinamis; onnxruntime membawa pustaka native di onnxruntime/capi. Tanpa ini
# smoke test build beku gagal memuat mesin OCR.
rapidocr_datas, rapidocr_binaries, rapidocr_hiddenimports = collect_all('rapidocr')
onnxruntime_binaries = collect_dynamic_libs('onnxruntime')


a = Analysis(
    [str(project_root / 'main.py')],
    pathex=[str(project_root)],
    binaries=rapidocr_binaries + onnxruntime_binaries,
    datas=[
        (str(project_root / 'pyproject.toml'), '.'),
        (str(project_root / 'skills'), 'skills'),
        (str(project_root / 'ui' / 'assets'), 'ui/assets'),
        # PyInstaller: tujuan adalah nama folder; berkas disalin dengan nama
        # aslinya. Menulis 'design/tokens.json' membuat folder bernama
        # tokens.json, bukan berkas.
        (str(project_root / 'design' / 'tokens.json'), 'design'),
    ] + rapidocr_datas,
    hiddenimports=[
        'sqlalchemy.sql.default_comparator',
        'rapidocr_onnxruntime',
        'onnxruntime',
        'keyring.backends',
        'platformdirs',
        'velopack',
        'core.version',
    ] + rapidocr_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['fastapi', 'uvicorn', 'pydantic'],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='OCRArsip',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    icon=str(project_root / 'packaging' / 'ocr-arsip.ico'),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='OCRArsip',
)
