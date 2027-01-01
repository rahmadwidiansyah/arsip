# Build OCR Arsip untuk Windows (jalankan di Windows, Python 3.12).
# Prasyarat: python -m pip install -r requirements.txt pyinstaller

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller

# Pastikan folder runtime ada
New-Item -ItemType Directory -Force -Path data, cache, output | Out-Null

# Opsional: tanam Client ID/secret Google dari env (tidak dicetak ke log).
python packaging/embed_google_credentials.py

python -m PyInstaller --noconfirm --clean packaging/ocr-arsip.spec

Write-Host "Selesai. Output ada di dist/OCRArsip/"
Write-Host "Catatan: build Windows harus diuji di mesin Windows target."
