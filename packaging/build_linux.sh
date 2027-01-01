#!/usr/bin/env bash
set -euo pipefail
# Build OCR Arsip untuk Linux (Python 3.12).
# Prasyarat: interpreter Python dengan paket requirements.txt (pip atau uv).

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PYTHON="${PYTHON:-.venv/bin/python}"
if [ ! -x "$PYTHON" ]; then
  PYTHON="python3"
fi

# Pakai pip bawaan interpreter; bila tidak ada (mis. venv hasil uv),
# fallback ke `uv pip` dengan interpreter yang sama.
if "$PYTHON" -m pip --version >/dev/null 2>&1; then
  pip_install() {
    "$PYTHON" -m pip install "$@"
  }
elif command -v uv >/dev/null 2>&1; then
  pip_install() {
    uv pip install --python "$PYTHON" "$@"
  }
else
  echo "pip tidak tersedia di $PYTHON dan 'uv' tidak terpasang." >&2
  echo "Jalankan dulu: uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt" >&2
  exit 1
fi

pip_install -r requirements.txt pyinstaller
mkdir -p data cache output

# Opsional: tanam Client ID/secret Google dari env (tidak dicetak ke log).
"$PYTHON" packaging/embed_google_credentials.py

"$PYTHON" -m PyInstaller --noconfirm --clean packaging/ocr-arsip.spec

echo "Selesai. Output ada di dist/OCRArsip/"
