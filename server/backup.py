"""Backup dan restore server (PostgreSQL + dokumen) untuk Fase 9.

Strategi: ``pg_dump`` untuk basis data dan arsip tar.gz untuk folder dokumen.
Semua perintah dijalankan tanpa shell (``subprocess.run`` dengan list argumen)
agar tidak ada interpolasi yang bisa disalahgunakan. Kata sandi tidak pernah
ditaruh di argumen perintah; ia dibaca ``pg_dump``/``pg_restore`` dari variabel
lingkungan ``PGPASSWORD`` yang hanya hidup selama proses anak.

BELUM TERVERIFIKASI terhadap PostgreSQL nyata pada uji otomatis (tidak ada
server PostgreSQL di lingkungan uji); uji memakai ``pg_dump``/``pg_restore``
palsu. Uji restore ke PostgreSQL asli adalah tanggung jawab operator.
"""

from __future__ import annotations

import os
import subprocess
import tarfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional
from urllib.parse import urlsplit


class BackupError(RuntimeError):
    """Backup/restore gagal; pesan tidak memuat kata sandi."""


@dataclass(frozen=True)
class DatabaseTarget:
    """Detail koneksi PostgreSQL hasil parsing URL (tanpa kata sandi di repr)."""

    host: str
    port: str
    user: str
    database: str
    password: str

    def __repr__(self) -> str:  # jangan bocorkan kata sandi di log
        return (
            f"DatabaseTarget(host={self.host!r}, port={self.port!r}, "
            f"user={self.user!r}, database={self.database!r})"
        )


def parse_database_url(url: str) -> DatabaseTarget:
    """Urai URL SQLAlchemy/PostgreSQL menjadi bagian koneksi."""
    text = str(url or "").strip()
    if not text:
        raise BackupError("URL database kosong.")
    if text.startswith("postgresql+"):
        text = "postgresql://" + text.split("://", 1)[1]
    parts = urlsplit(text)
    if parts.scheme not in {"postgresql", "postgres"}:
        raise BackupError("Backup server hanya mendukung PostgreSQL.")
    if not parts.hostname:
        raise BackupError("URL database tidak memuat host.")
    return DatabaseTarget(
        host=parts.hostname,
        port=str(parts.port or 5432),
        user=parts.username or "postgres",
        database=(parts.path or "/").lstrip("/") or "postgres",
        password=parts.password or "",
    )


def _env_with_password(target: DatabaseTarget) -> Dict[str, str]:
    env = dict(os.environ)
    if target.password:
        env["PGPASSWORD"] = target.password
    return env


def _run(argv: List[str], *, env: Dict[str, str], what: str) -> None:
    try:
        result = subprocess.run(
            argv, check=False, capture_output=True, text=True, env=env
        )
    except FileNotFoundError as exc:
        raise BackupError(f"Alat '{argv[0]}' tidak ditemukan di server.") from exc
    if result.returncode != 0:
        # stderr bisa memuat detail; kata sandi tidak pernah ada di argv.
        detail = (result.stderr or "").strip().splitlines()
        raise BackupError(
            f"{what} gagal (kode {result.returncode}): "
            f"{detail[-1] if detail else 'tanpa detail'}"
        )


def dump_database(
    url: str,
    dest: Path,
    *,
    runner: Optional[Callable[[List[str]], int]] = None,
) -> Path:
    """Dump database ke berkas ``dest`` (format custom pg_dump)."""
    target = parse_database_url(url)
    dest.parent.mkdir(parents=True, exist_ok=True)
    argv = [
        "pg_dump",
        "--format=custom",
        "--no-owner",
        "--no-privileges",
        "--host",
        target.host,
        "--port",
        target.port,
        "--username",
        target.user,
        "--file",
        str(dest),
        target.database,
    ]
    if runner is not None:
        code = runner(argv)
        if code != 0:
            raise BackupError(f"pg_dump gagal (kode {code}).")
        return dest
    _run(argv, env=_env_with_password(target), what="pg_dump")
    return dest


def restore_database(
    url: str,
    source: Path,
    *,
    runner: Optional[Callable[[List[str]], int]] = None,
) -> None:
    """Pulihkan database dari dump custom pg_dump."""
    if not source.exists():
        raise BackupError(f"Berkas dump tidak ditemukan: {source.name}")
    target = parse_database_url(url)
    argv = [
        "pg_restore",
        "--clean",
        "--if-exists",
        "--no-owner",
        "--no-privileges",
        "--host",
        target.host,
        "--port",
        target.port,
        "--username",
        target.user,
        "--dbname",
        target.database,
        str(source),
    ]
    if runner is not None:
        code = runner(argv)
        if code != 0:
            raise BackupError(f"pg_restore gagal (kode {code}).")
        return
    _run(argv, env=_env_with_password(target), what="pg_restore")


def make_backup(
    url: str,
    documents_dir: Path,
    out_dir: Path,
    *,
    now: Optional[datetime] = None,
    runner: Optional[Callable[[List[str]], int]] = None,
) -> Dict[str, object]:
    """Buat backup lengkap: dump database + arsip dokumen."""
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%dT%H%M%SZ")
    out_dir.mkdir(parents=True, exist_ok=True)
    db_path = out_dir / f"ocr-arsip-db-{stamp}.dump"
    docs_path = out_dir / f"ocr-arsip-docs-{stamp}.tar.gz"

    dump_database(url, db_path, runner=runner)

    docs = Path(documents_dir)
    if docs.exists():
        with tarfile.open(docs_path, "w:gz") as archive:
            archive.add(docs, arcname="documents")
    else:
        # Arsip kosong tetap dibuat agar daftar berkas konsisten.
        with tarfile.open(docs_path, "w:gz"):
            pass

    return {
        "stamp": stamp,
        "database": str(db_path),
        "documents": str(docs_path),
        "database_bytes": db_path.stat().st_size,
        "documents_bytes": docs_path.stat().st_size,
    }


def restore_backup(
    url: str,
    backup: Dict[str, object] | str,
    restore_documents_to: Path,
    *,
    runner: Optional[Callable[[List[str]], int]] = None,
) -> Dict[str, object]:
    """Pulihkan database dan dokumen dari hasil :func:`make_backup`."""
    if isinstance(backup, str):
        stamp = Path(backup).name
        backup_dir = Path(backup)
        db_path = backup_dir / f"ocr-arsip-db-{stamp}.dump"
        docs_path = backup_dir / f"ocr-arsip-docs-{stamp}.tar.gz"
    else:
        db_path = Path(str(backup.get("database") or ""))
        docs_path = Path(str(backup.get("documents") or ""))

    restore_database(url, db_path, runner=runner)

    target = Path(restore_documents_to)
    target.mkdir(parents=True, exist_ok=True)
    restored = 0
    if docs_path.exists():
        with tarfile.open(docs_path, "r:gz") as archive:
            members = archive.getmembers()
            for member in members:
                # Tolak entri absolut/keluar folder (path traversal).
                if member.name.startswith("/") or ".." in Path(member.name).parts:
                    raise BackupError("Arsip dokumen memuat jalur tidak aman.")
            # Pemeriksaan manual di atas + filter bawaan Python agar metadata
            # (izin/owner/jalur) tidak ikut diekstrak sembarangan.
            archive.extractall(target, members=members, filter="data")
            restored = len([m for m in members if m.isfile()])
    return {
        "database": str(db_path),
        "documents": str(docs_path),
        "restored_files": restored,
    }


def prune_backups(out_dir: Path, *, keep: int = 7) -> List[str]:
    """Hapus backup lama, sisakan ``keep`` set terbaru (berdasarkan stamp)."""
    if keep < 1:
        raise BackupError("keep minimal 1.")
    dumps = sorted(Path(out_dir).glob("ocr-arsip-db-*.dump"))
    stamps = [p.name.removeprefix("ocr-arsip-db-").removesuffix(".dump") for p in dumps]
    removed: List[str] = []
    for stamp in stamps[: max(0, len(stamps) - keep)]:
        for pattern in (
            f"ocr-arsip-db-{stamp}.dump",
            f"ocr-arsip-docs-{stamp}.tar.gz",
        ):
            path = Path(out_dir) / pattern
            if path.exists():
                path.unlink()
                removed.append(pattern)
    return removed


def _cli(argv: Optional[List[str]] = None) -> int:
    import argparse
    import json
    import sys

    parser = argparse.ArgumentParser(
        prog="python -m server.backup", description="Backup/restore server OCR Arsip."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    dump = sub.add_parser("backup", help="Backup database + dokumen.")
    dump.add_argument("--out", required=True, help="Folder tujuan backup.")

    restore = sub.add_parser("restore", help="Pulihkan database + dokumen.")
    restore.add_argument(
        "--stamp", required=True, help="Stamp backup (mis. 20260101T020000Z)."
    )
    restore.add_argument("--dir", required=True, help="Folder backup.")
    restore.add_argument("--docs", required=True, help="Folder dokumen tujuan.")

    prune = sub.add_parser("prune", help="Hapus backup lama.")
    prune.add_argument("--dir", required=True)
    prune.add_argument("--keep", type=int, default=7)

    args = parser.parse_args(argv)

    from . import config, storage

    try:
        url = config.database_url()
    except Exception as exc:  # noqa: BLE001
        print(f"GAGAL: {exc}", file=sys.stderr)
        return 1

    try:
        if args.command == "backup":
            result = make_backup(url, storage.server_documents_dir(), Path(args.out))
        elif args.command == "restore":
            result = restore_backup(
                url,
                str(Path(args.dir) / args.stamp),
                Path(args.docs),
            )
        else:
            removed = prune_backups(Path(args.dir), keep=args.keep)
            result = {"removed": removed}
    except BackupError as exc:
        print(f"GAGAL: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(_cli())


__all__ = [
    "BackupError",
    "DatabaseTarget",
    "dump_database",
    "make_backup",
    "parse_database_url",
    "prune_backups",
    "restore_backup",
    "restore_database",
]
