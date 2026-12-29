#!/usr/bin/env bash
set -euo pipefail
# Build OCR Arsip untuk Linux (Python 3.12).
# Prasyarat: .venv/bin/pip install -r requirements.txt pyinstaller

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-.venv/bin/python}"
if [ ! -x "$PYTHON" ]; then
  PYTHON="python3"
fi

"$PYTHON" -m pip install --upgrade pip
"$PYTHON" -m pip install -r requirements.txt pyinstaller
mkdir -p data cache output

"$PYTHON" -m PyInstaller --noconfirm --clean packaging/ocr-arsip.spec

echo "Selesai. Output ada di dist/OCRArsip/"
