#!/usr/bin/env bash
set -euo pipefail
# Bangun paket .deb OCR Arsip (amd64/arm64) dari hasil PyInstaller di dist/OCRArsip.
# Prasyarat: nfpm tersedia di PATH, dist/OCRArsip sudah dibangun di host target.
# Pemakaian: packaging/build_deb.sh VERSION ARCH [OUTDIR]

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="${1:?Pemakaian: build_deb.sh VERSION ARCH [OUTDIR]}"
ARCH="${2:?Arsitektur .deb wajib diisi (amd64 atau arm64)}"
OUTDIR="${3:-$ROOT/releases}"
PACKDIR="${PACKDIR:-$ROOT/dist/OCRArsip}"

case "$ARCH" in
  amd64|arm64) ;;
  *)
    echo "GAGAL: arsitektur '$ARCH' tidak didukung (hanya amd64/arm64; tanpa build 32-bit)." >&2
    exit 1
    ;;
esac

if [ ! -x "$PACKDIR/OCRArsip" ]; then
  echo "GAGAL: $PACKDIR/OCRArsip tidak ditemukan; jalankan PyInstaller dulu." >&2
  exit 1
fi

if ! command -v nfpm >/dev/null 2>&1; then
  echo "GAGAL: nfpm tidak ditemukan di PATH." >&2
  exit 1
fi

mkdir -p "$OUTDIR"
CONFIG_DIR="$(mktemp -d)"
trap 'rm -rf "$CONFIG_DIR"' EXIT
sed \
  -e "s|__VERSION__|${VERSION}|g" \
  -e "s|__ARCH__|${ARCH}|g" \
  -e "s|__ROOT__|${ROOT}|g" \
  -e "s|__PACKDIR__|${PACKDIR}|g" \
  "$ROOT/packaging/nfpm.yaml.template" > "$CONFIG_DIR/nfpm.yaml"

OUT="$(realpath -m "$OUTDIR/ocr-arsip_${VERSION}_${ARCH}.deb")"
nfpm pkg --config "$CONFIG_DIR/nfpm.yaml" --packager deb --target "$OUT"
ls -lh "$OUT"
