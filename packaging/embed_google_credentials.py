#!/usr/bin/env python3
"""Tanam kredensial OAuth Google saat build dari GitHub Secrets.

Sumber: variabel lingkungan ``GOOGLE_CLIENT_ID`` dan ``GOOGLE_CLIENT_SECRET``
(diisi dari GitHub Secrets saat rilis). Skrip menulis modul Python
``core/engine/_google_build_config.py`` yang diabaikan ``.gitignore`` dan tidak
pernah mencetak nilai kredensial ke log.

Jika kedua variabel kosong, modul tetap dibuat dengan nilai kosong sehingga
fitur Google nonaktif (jalur Apps Script tetap tersedia).
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT / "core" / "engine" / "_google_build_config.py"


def render_google_build_config(client_id: str = "", client_secret: str = "") -> str:
    """Isi modul build dalam bentuk literal Python yang aman."""
    clean_id = str(client_id or "").strip()
    clean_secret = str(client_secret or "").strip()
    return (
        "# Dibuat otomatis oleh packaging/embed_google_credentials.py saat build.\n"
        "# JANGAN di-commit. Nilai berasal dari GitHub Secrets\n"
        "# (GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET); berkas diabaikan .gitignore.\n"
        f"GOOGLE_CLIENT_ID = {json.dumps(clean_id)}\n"
        f"GOOGLE_CLIENT_SECRET = {json.dumps(clean_secret)}\n"
    )


def write_google_build_config(
    output: Path | str = DEFAULT_OUTPUT,
    client_id: str = "",
    client_secret: str = "",
) -> Path:
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        render_google_build_config(client_id, client_secret),
        encoding="utf-8",
    )
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT),
        help="Lokasi modul build (bawaan core/engine/_google_build_config.py)",
    )
    args = parser.parse_args()
    client_id = os.environ.get("GOOGLE_CLIENT_ID", "")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    target = write_google_build_config(args.output, client_id, client_secret)
    status = (
        f"GOOGLE_CLIENT_ID={'terisi' if client_id.strip() else 'kosong'}, "
        f"GOOGLE_CLIENT_SECRET={'terisi' if client_secret.strip() else 'kosong'}"
    )
    print(f"Konfigurasi build Google OAuth ditulis ke {target} ({status}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
