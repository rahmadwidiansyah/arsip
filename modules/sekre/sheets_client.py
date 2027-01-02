"""Klien HTTP untuk template Apps Script API Sekre (Opsi A)."""

from __future__ import annotations

import secrets
import uuid
from typing import Any, Dict, List, Optional

import httpx

from core.paths import BASE_DIR
from core.secrets import SECRET_SEKRE_API_TOKEN, SecretStore, get_secret, set_secret
from core.settings import load_public_settings, save_settings

TEMPLATE_PATH = BASE_DIR / "apps_script" / "sekre_api_template.gs"


class SheetsSyncError(RuntimeError):
    """Gagal terhubung atau menulis ke endpoint Apps Script."""


def get_template_text() -> str:
    """Baca isi template Apps Script siap copy-paste."""
    if not TEMPLATE_PATH.exists():
        raise SheetsSyncError(f"Template Apps Script tidak ditemukan: {TEMPLATE_PATH}")
    return TEMPLATE_PATH.read_text(encoding="utf-8")


def generate_token(length: int = 32) -> str:
    """Buat token acak aman untuk Script Properties SEKRE_API_TOKEN."""
    return secrets.token_urlsafe(length)


def load_config(store: Optional[SecretStore] = None) -> Dict[str, Any]:
    """Muat konfigurasi publik + token rahasia (tanpa mengekspos token ke settings.json)."""
    settings = load_public_settings()
    token = get_secret(SECRET_SEKRE_API_TOKEN, store=store)
    url = str(settings.get("sekre_apps_script_url") or "").strip()
    return {
        "url": url,
        "token": token,
        "has_token": bool(token),
        "configured": bool(url and token),
    }


def save_config(
    url: str,
    token: Optional[str] = None,
    store: Optional[SecretStore] = None,
) -> Dict[str, Any]:
    """Simpan URL ke settings.json dan token ke SecretStore."""
    clean_url = str(url or "").strip()
    if clean_url and not clean_url.lower().startswith(("https://", "http://")):
        raise SheetsSyncError("URL Web App harus diawali https:// atau http://")
    save_settings({"sekre_apps_script_url": clean_url})
    if token is not None:
        clean_token = str(token).strip()
        if clean_token:
            set_secret(SECRET_SEKRE_API_TOKEN, clean_token, store=store)
    return load_config(store=store)


def clear_token(store: Optional[SecretStore] = None) -> None:
    """Hapus token tersimpan dari SecretStore."""
    from core.secrets import delete_secret

    delete_secret(SECRET_SEKRE_API_TOKEN, store=store)


def _post_json(
    url: str,
    token: str,
    body: Dict[str, Any],
    timeout: float = 25.0,
) -> Dict[str, Any]:
    clean_url = str(url or "").strip()
    clean_token = str(token or "").strip()
    if not clean_url:
        raise SheetsSyncError(
            "URL Web App Apps Script belum diisi di Pengaturan Sekre."
        )
    if not clean_url.lower().startswith(("https://", "http://")):
        raise SheetsSyncError("URL Web App harus diawali https:// atau http://")
    if not clean_token:
        raise SheetsSyncError("Token API Apps Script belum diisi di Pengaturan Sekre.")

    payload = {**body, "token": clean_token}
    try:
        with httpx.Client(follow_redirects=True, timeout=timeout) as client:
            resp = client.post(
                clean_url,
                json=payload,
                headers={"Content-Type": "application/json"},
            )
    except httpx.TimeoutException as exc:
        raise SheetsSyncError(
            "Koneksi ke Apps Script timeout. Coba lagi nanti."
        ) from exc
    except httpx.HTTPError as exc:
        raise SheetsSyncError(f"Gagal menghubungi Apps Script: {exc}") from exc

    if resp.status_code >= 400:
        raise SheetsSyncError(
            f"Apps Script menolak permintaan (HTTP {resp.status_code})."
        )
    try:
        data = resp.json()
    except ValueError as exc:
        snippet = (resp.text or "").strip()[:180]
        raise SheetsSyncError(
            "Respons Apps Script bukan JSON valid. Pastikan deploy sebagai Web App 'Anyone'."
            + (f" ({snippet})" if snippet else "")
        ) from exc
    if not isinstance(data, dict):
        raise SheetsSyncError("Respons Apps Script tidak sesuai format.")
    if not data.get("ok"):
        raise SheetsSyncError(
            str(data.get("error") or "Apps Script mengembalikan error.")
        )
    return data


def test_connection(
    url: Optional[str] = None,
    token: Optional[str] = None,
    timeout: float = 20.0,
) -> Dict[str, Any]:
    cfg = load_config()
    target_url = cfg["url"] if url is None else str(url).strip()
    target_token = (
        cfg["token"] if token is None else (str(token).strip() or cfg["token"])
    )
    return _post_json(
        target_url,
        target_token,
        {"action": "status", "requestId": f"status-{uuid.uuid4().hex[:16]}"},
        timeout=timeout,
    )


def bundle_to_api_payload(bundle: Dict[str, Any]) -> Dict[str, Any]:
    """Konversi bundle hasil normalisasi / DB menjadi payload JSON ``save``."""
    tingkat = str(
        bundle.get("tingkat_kk") or bundle.get("tingkat_perkembangan") or "Asli"
    ).strip()
    common = {
        "agenda_number": bundle.get("agenda_number"),
        "no_berkas": bundle.get("no_berkas"),
        "kode_klasifikasi": bundle.get("kode_klasifikasi", ""),
        "tanggal_agenda": bundle.get("tanggal_agenda", ""),
        "tanggal_surat": bundle.get("tanggal_surat", ""),
        "asal_surat": bundle.get("asal_surat", ""),
        "nomor_surat": bundle.get("nomor_surat", ""),
        "hal": bundle.get("hal", ""),
        "lampiran": bundle.get("lampiran", "-") or "-",
        "jenis_surat": bundle.get("jenis_surat", ""),
        "sifat": bundle.get("sifat", "Biasa"),
        "kategori": bundle.get("kategori", "Intern"),
        "format_year": bundle.get("format_year", 2026),
        "year_fields": bundle.get("year_fields") or {},
        "extra_data": bundle.get("extra_data") or {},
        "tingkat_perkembangan": tingkat,
        "nomor_surat_tugas": bundle.get("nomor_surat_tugas", ""),
        "digitalisasi": bool(bundle.get("digitalisasi")),
        "link_display": bundle.get("link_display", ""),
        "link_url": bundle.get("link_url", ""),
        "bentuk_surat": bundle.get("bentuk_surat", "Pdf"),
        "unit_pengolah": bundle.get("unit_pengolah", "Tata Usaha"),
        "lokasi_simpan": bundle.get("lokasi_simpan", "Drive Kesekretariatan"),
        "rak": bundle.get("rak", ""),
        "box": bundle.get("box", ""),
        "folder": bundle.get("folder", ""),
        "keterangan": bundle.get("keterangan", ""),
        "penerima": bundle.get("penerima", ""),
        "tipe_dokumen": bundle.get("tipe_dokumen", "Disposisi"),
        "tipe_dokumen_lainnya": bundle.get("tipe_dokumen_lainnya", ""),
    }
    items: List[Dict[str, Any]] = []
    for idx, it in enumerate(bundle.get("items") or []):
        if not isinstance(it, dict):
            continue
        items.append(
            {
                "no_item": int(it.get("no_item") or (idx + 1)),
                "uraian": str(it.get("uraian") or "").strip(),
                "tanggal_surat": str(
                    it.get("tanggal_surat") or common["tanggal_surat"]
                ).strip(),
                "tingkat": str(it.get("tingkat") or tingkat).strip(),
                "jumlah": max(1, int(it.get("jumlah") or 1)),
                "extra_data": it.get("extra_data") or {},
            }
        )
    return {"common": common, "items": items}


def send_bundle(
    bundle: Dict[str, Any],
    request_id: str,
    url: Optional[str] = None,
    token: Optional[str] = None,
    timeout: float = 30.0,
) -> Dict[str, Any]:
    """Kirim satu bundle ke endpoint Apps Script dengan ``requestId`` idempotent."""
    cfg = load_config()
    target_url = cfg["url"] if url is None else str(url).strip()
    target_token = (
        cfg["token"] if token is None else (str(token).strip() or cfg["token"])
    )
    api_payload = bundle_to_api_payload(bundle)
    if not api_payload["items"]:
        raise SheetsSyncError("Bundle tidak memiliki item untuk dikirim.")
    return _post_json(
        target_url,
        target_token,
        {
            "action": "save",
            "requestId": str(request_id),
            "payload": api_payload,
        },
        timeout=timeout,
    )
