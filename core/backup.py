"""Backup/restore data permanen OCR Arsip (lokal, file sensitif)."""

from __future__ import annotations

import json
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from .paths import (
    DATABASE_PATH,
    MASTER_XLSX_FILE,
    SECRET_KEY_PATH,
    SECRET_VAULT_PATH,
    SETTINGS_FILE,
    SKILL_FILE,
    resolve_runtime_root,
)

BACKUP_MANIFEST = "backup-manifest.json"


def _default_include_paths() -> List[Path]:
    """Daftar file permanen default, relatif terhadap root runtime saat ini."""
    root = resolve_runtime_root()
    return [
        root / "config" / SETTINGS_FILE.name,
        root / "config" / MASTER_XLSX_FILE.name,
        root / "skills" / SKILL_FILE.name,
        root / "data" / DATABASE_PATH.name,
        root / "data" / SECRET_VAULT_PATH.name,
        root / "data" / SECRET_KEY_PATH.name,
        root / "documents",
    ]


def _safe_rel(path: Path, root: Path) -> str:
    try:
        return str(path.resolve().relative_to(root.resolve())).replace("\\", "/")
    except Exception:
        return path.name


def _backup_sqlite(db_path: Path, dest_path: Path) -> None:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    # backup API gives a consistent snapshot even if WAL is active
    src = sqlite3.connect(str(db_path))
    try:
        dst = sqlite3.connect(str(dest_path))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def create_backup_archive(
    destination: Optional[Path] = None,
    include_paths: Optional[List[Path]] = None,
) -> Path:
    """Buat arsip zip berisi data permanen. Arsip dapat berisi rahasia lokal."""
    ts = datetime.now().strftime("%Y%m%d-%H%M%S")
    runtime_root = resolve_runtime_root()
    default_db = runtime_root / "data" / DATABASE_PATH.name
    dest = (
        Path(destination)
        if destination
        else (runtime_root / "data" / "backups" / f"ocr-arsip-backup-{ts}.zip")
    )
    dest.parent.mkdir(parents=True, exist_ok=True)

    items = include_paths if include_paths is not None else _default_include_paths()
    manifest: Dict[str, object] = {
        "app": "ocr-arsip",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "files": [],
    }

    with tempfile.TemporaryDirectory() as td:
        staging = Path(td)
        files_root = staging / "files"
        for item in items:
            src = Path(item)
            if not src.exists():
                continue
            if src.is_dir():
                files = [p for p in sorted(src.rglob("*")) if p.is_file()]
            elif src.is_file():
                files = [src]
            else:
                continue
            for src_file in files:
                rel = _safe_rel(src_file, runtime_root)
                out = files_root / rel
                out.parent.mkdir(parents=True, exist_ok=True)
                if src_file.resolve() == default_db.resolve():
                    _backup_sqlite(src_file, out)
                else:
                    shutil.copy2(src_file, out)
                manifest["files"].append({"path": rel, "bytes": out.stat().st_size})

        (staging / BACKUP_MANIFEST).write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        with zipfile.ZipFile(dest, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for path in sorted(staging.rglob("*")):
                if path.is_file():
                    zf.write(path, path.relative_to(staging).as_posix())

    return dest


def restore_backup_archive(
    archive_path: Path, target_root: Optional[Path] = None
) -> Dict[str, object]:
    """Pulihkan arsip backup ke root runtime. Menimpa file target yang ada."""
    archive = Path(archive_path)
    root = Path(target_root) if target_root else resolve_runtime_root()
    if not archive.exists():
        raise FileNotFoundError(f"File backup tidak ditemukan: {archive}")

    restored: List[str] = []
    with tempfile.TemporaryDirectory() as td:
        staging = Path(td)
        with zipfile.ZipFile(archive, "r") as zf:
            zf.extractall(staging)
        manifest_path = staging / BACKUP_MANIFEST
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            entries = manifest.get("files") or []
            rels = [str(e.get("path") or "") for e in entries if isinstance(e, dict)]
        else:
            # fallback: semua file di bawah files/
            files_root = staging / "files"
            rels = (
                [
                    p.relative_to(files_root).as_posix()
                    for p in files_root.rglob("*")
                    if p.is_file()
                ]
                if files_root.exists()
                else []
            )

        files_root = staging / "files"
        for rel in rels:
            rel = rel.strip().lstrip("/")
            if not rel or ".." in Path(rel).parts:
                continue
            src = files_root / rel
            if not src.exists():
                continue
            dest = (root / rel).resolve()
            if root.resolve() not in dest.parents and dest != root.resolve():
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            restored.append(rel)

    return {"ok": True, "restored_files": restored, "count": len(restored)}


def _cli(argv: list[str]) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        description="Backup/restore data permanen OCR Arsip"
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("backup", help="Buat arsip backup zip")
    b.add_argument("--output", default="", help="Path file zip tujuan")
    r = sub.add_parser("restore", help="Pulihkan arsip backup zip")
    r.add_argument("archive", help="Path file zip backup")
    args = parser.parse_args(argv)

    if args.cmd == "backup":
        dest = Path(args.output) if args.output else None
        path = create_backup_archive(destination=dest)
        print(path)
        return 0
    result = restore_backup_archive(Path(args.archive))
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli(__import__("sys").argv[1:]))
