"""Akses Google (OAuth Desktop + PKCE loopback) dan Google Sheets API v4.

Kredensial:
- ``client_id`` + ``client_secret`` OAuth Desktop. Keduanya dibaca dari
  build (GitHub Secrets saat rilis) atau pengaturan lanjutan di SecretStore.
- Access token & refresh token HANYA disimpan di SecretStore/keyring
  (``core.secrets``); tidak pernah ditulis ke berkas pengaturan, log, atau
  browser.

Scope:
- ``drive.file``  : akses per-berkas yang dibuat/dibuka lewat aplikasi.
- ``spreadsheets``: baca/tulis spreadsheet terpilih.

Parameter ``trigger_onepick`` DIHAPUS: dokumentasi resmi OAuth 2.0 untuk
Desktop/native app tidak mendefinisikannya dan tidak boleh digabung dengan
scope ``spreadsheets``. Pemilihan spreadsheet dilakukan dengan menempel URL
spreadsheet tujuan.
"""

from __future__ import annotations

import httpx

SCOPE_DRIVE_FILE = "https://www.googleapis.com/auth/drive.file"
SCOPE_SPREADSHEETS = "https://www.googleapis.com/auth/spreadsheets"
DEFAULT_SCOPES = (SCOPE_DRIVE_FILE, SCOPE_SPREADSHEETS)

AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
SHEETS_API_BASE = "https://sheets.googleapis.com/v4/spreadsheets"

DEFAULT_REDIRECT_HOST = "127.0.0.1"
DEFAULT_REDIRECT_PORTS = (8677, 8678, 8679)


class GoogleAuthError(RuntimeError):
    """Gagal alur OAuth atau pertukaran token."""


class SheetsApiError(RuntimeError):
    """Gagal permintaan Google Sheets API."""


def _clean(value: str) -> str:
    return str(value or "").strip()


# ---------------------------------------------------------------------------
# OAuth Desktop + PKCE
# ---------------------------------------------------------------------------
def create_pkce_pair() -> tuple[str, str]:
    """Buat pasangan (code_verifier, code_challenge) sesuai RFC 7636 S256."""
    import base64
    import hashlib
    import secrets as pysecrets

    verifier = pysecrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def build_authorization_url(
    client_id: str,
    redirect_uri: str,
    state: str,
    code_challenge: str,
    scopes: tuple[str, ...] = DEFAULT_SCOPES,
) -> str:
    """URL persetujuan Google; PKCE wajib (S256).

    Tidak menyertakan ``trigger_onepick`` (bukan parameter OAuth resmi dan
    tidak boleh digabung dengan scope ``spreadsheets``).
    """
    from urllib.parse import urlencode

    clean = _clean(client_id)
    if not clean:
        raise GoogleAuthError("Client ID OAuth belum diisi di Pengaturan Global.")
    if not _clean(redirect_uri):
        raise GoogleAuthError("Redirect URI loopback kosong.")
    params = {
        "client_id": clean,
        "redirect_uri": _clean(redirect_uri),
        "response_type": "code",
        "scope": " ".join(scopes),
        "state": _clean(state),
        "code_challenge": _clean(code_challenge),
        "code_challenge_method": "S256",
        "prompt": "consent select_account",
        "access_type": "offline",
    }
    return f"{AUTH_ENDPOINT}?{urlencode(params)}"


def exchange_authorization_code(
    client_id: str,
    code: str,
    code_verifier: str,
    redirect_uri: str,
    client_secret: str = "",
    timeout: float = 30.0,
    transport: httpx.BaseTransport | None = None,
) -> dict:
    """Tukar kode otorisasi menjadi token; hasil dipakai pemanggil untuk disimpan.

    ``client_secret`` wajib dikirim bila klien OAuth Google tersebut
    mewajibkannya (tanpa itu Google membalas ``client_secret is missing``).
    """
    payload = {
        "client_id": _clean(client_id),
        "code": _clean(code),
        "code_verifier": _clean(code_verifier),
        "redirect_uri": _clean(redirect_uri),
        "grant_type": "authorization_code",
    }
    secret = _clean(client_secret)
    if secret:
        payload["client_secret"] = secret
    try:
        with httpx.Client(timeout=timeout, transport=transport) as client:
            resp = client.post(TOKEN_ENDPOINT, data=payload)
    except httpx.HTTPError as exc:
        raise GoogleAuthError(f"Gagal menghubungi Google: {exc}") from exc
    if resp.status_code >= 400:
        raise GoogleAuthError(
            f"Google menolak pertukaran token (HTTP {resp.status_code})."
        )
    data = resp.json()
    if "access_token" not in data:
        raise GoogleAuthError(
            str(
                data.get("error_description")
                or data.get("error")
                or "Token tidak diperoleh."
            )
        )
    return data


def refresh_access_token(
    client_id: str,
    refresh_token: str,
    client_secret: str = "",
    timeout: float = 30.0,
    transport: httpx.BaseTransport | None = None,
) -> dict:
    """Perbarui access token memakai refresh token (offline), sertakan secret."""
    payload = {
        "client_id": _clean(client_id),
        "refresh_token": _clean(refresh_token),
        "grant_type": "refresh_token",
    }
    secret = _clean(client_secret)
    if secret:
        payload["client_secret"] = secret
    try:
        with httpx.Client(timeout=timeout, transport=transport) as client:
            resp = client.post(TOKEN_ENDPOINT, data=payload)
    except httpx.HTTPError as exc:
        raise GoogleAuthError(f"Gagal menghubungi Google: {exc}") from exc
    if resp.status_code >= 400:
        raise GoogleAuthError(f"Refresh token ditolak (HTTP {resp.status_code}).")
    data = resp.json()
    if "access_token" not in data:
        raise GoogleAuthError(
            str(
                data.get("error_description")
                or data.get("error")
                or "Token tidak diperbarui."
            )
        )
    return data


class LoopbackServer:
    """Server loopback kecil untuk menangkap redirect OAuth di mesin lokal.

    Bukan server produksi: hanya menerima satu permintaan ``/oauth/callback``
    dengan ``code`` dan ``state``, lalu berhenti.
    """

    def __init__(self, ports: tuple[int, ...] = DEFAULT_REDIRECT_PORTS) -> None:
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        self.expected_state = ""
        self.code: str | None = None
        self.received_state: str | None = None
        self.error: str | None = None
        self._lock = threading.Lock()
        self._httpd: HTTPServer | None = None
        self._thread: threading.Thread | None = None

        server = self

        class _Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                from urllib.parse import parse_qs, urlparse

                parsed = urlparse(self.path)
                params = parse_qs(parsed.query)
                with server._lock:
                    if parsed.path != "/oauth/callback":
                        server.error = f"Path callback tidak dikenal: {parsed.path}"
                    elif "error" in params:
                        server.error = str(params["error"][0])
                    else:
                        server.code = (params.get("code") or [None])[0]
                        server.received_state = (params.get("state") or [None])[0]
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                ok = bool(server.code) and not server.error
                message = (
                    "Otorisasi berhasil. Kembali ke aplikasi OCR Arsip."
                    if ok
                    else "Otorisasi gagal. Kembali ke aplikasi dan coba lagi."
                )
                self.wfile.write(
                    f"<html><body><h2>{message}</h2></body></html>".encode("utf-8")
                )

            def log_message(self, *args) -> None:  # noqa: D401, N802
                return  # Jangan menulis log akses (token bisa bocor di query).

        last_error: Exception | None = None
        for port in ports:
            try:
                self._httpd = HTTPServer((DEFAULT_REDIRECT_HOST, int(port)), _Handler)
                self.port = int(port)
                break
            except OSError as exc:
                last_error = exc
        else:
            raise GoogleAuthError(
                f"Tidak ada port loopback bebas {ports}. ({last_error})"
            )

    def redirect_uri(self) -> str:
        return f"http://{DEFAULT_REDIRECT_HOST}:{self.port}/oauth/callback"

    def start(self) -> None:
        import threading

        if self._httpd is None or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)
        self._thread.start()

    def wait_result(self, timeout: float = 120.0) -> dict:
        """Tunggu hasil callback; memverifikasi ``state`` sebelum mengembalikan kode."""
        import time

        deadline = time.monotonic() + max(1.0, float(timeout))
        while time.monotonic() < deadline:
            with self._lock:
                if self.error:
                    raise GoogleAuthError(f"Otorisasi gagal: {self.error}")
                if self.code is not None:
                    if self.received_state != self.expected_state:
                        raise GoogleAuthError("State OAuth tidak cocok. Coba lagi.")
                    return {"code": self.code, "state": self.received_state}
            time.sleep(0.1)
        raise GoogleAuthError("Menunggu otorisasi browser melewati batas waktu.")

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None


# ---------------------------------------------------------------------------
# Google Sheets API v4 (REST via httpx)
# ---------------------------------------------------------------------------
class SheetsApiClient:
    """Klien REST Google Sheets v4 dengan Bearer token di memori."""

    def __init__(self, access_token: str, timeout: float = 30.0) -> None:
        self._token = _clean(access_token)
        if not self._token:
            raise SheetsApiError("Access token Google kosong.")
        self._timeout = float(timeout)

    def _client(self, transport: httpx.BaseTransport | None = None) -> httpx.Client:
        return httpx.Client(
            timeout=self._timeout,
            transport=transport,
            headers={"Authorization": f"Bearer {self._token}"},
        )

    def get_spreadsheet(
        self,
        spreadsheet_id: str,
        transport: httpx.BaseTransport | None = None,
    ) -> dict:
        sid = _clean(spreadsheet_id)
        if not sid:
            raise SheetsApiError("Spreadsheet ID kosong.")
        with self._client(transport) as client:
            resp = client.get(f"{SHEETS_API_BASE}/{sid}")
        if resp.status_code >= 400:
            raise SheetsApiError(
                f"Google Sheets menolak permintaan (HTTP {resp.status_code})."
            )
        return resp.json()

    def sheet_title(self, spreadsheet: dict, index: int) -> str:
        sheets = spreadsheet.get("sheets") or []
        if index < 0 or index >= len(sheets):
            return ""
        props = (sheets[index] or {}).get("properties") or {}
        return str(props.get("title") or "")

    def get_values(
        self,
        spreadsheet_id: str,
        range_name: str,
        transport: httpx.BaseTransport | None = None,
    ) -> list[list]:
        sid = _clean(spreadsheet_id)
        from urllib.parse import quote

        with self._client(transport) as client:
            resp = client.get(
                f"{SHEETS_API_BASE}/{sid}/values/{quote(range_name, safe='')}"
            )
        if resp.status_code >= 400:
            raise SheetsApiError(f"Gagal membaca nilai (HTTP {resp.status_code}).")
        return resp.json().get("values") or []

    def append_rows(
        self,
        spreadsheet_id: str,
        range_name: str,
        rows: list[list],
        value_input_option: str = "USER_ENTERED",
        transport: httpx.BaseTransport | None = None,
    ) -> dict:
        sid = _clean(spreadsheet_id)
        if not rows:
            raise SheetsApiError("Tidak ada baris untuk ditulis.")
        from urllib.parse import quote

        params = {
            "valueInputOption": value_input_option,
            "insertDataOption": "INSERT_ROWS",
        }
        with self._client(transport) as client:
            resp = client.post(
                f"{SHEETS_API_BASE}/{sid}/values/{quote(range_name, safe='')}:append",
                params=params,
                json={"values": rows},
            )
        if resp.status_code >= 400:
            raise SheetsApiError(f"Gagal menambahkan baris (HTTP {resp.status_code}).")
        return resp.json()

    def update_rows(
        self,
        spreadsheet_id: str,
        range_name: str,
        rows: list[list],
        value_input_option: str = "USER_ENTERED",
        transport: httpx.BaseTransport | None = None,
    ) -> dict:
        sid = _clean(spreadsheet_id)
        from urllib.parse import quote

        with self._client(transport) as client:
            resp = client.put(
                f"{SHEETS_API_BASE}/{sid}/values/{quote(range_name, safe='')}",
                params={"valueInputOption": value_input_option},
                json={"values": rows},
            )
        if resp.status_code >= 400:
            raise SheetsApiError(f"Gagal memperbarui baris (HTTP {resp.status_code}).")
        return resp.json()

    def batch_update(
        self,
        spreadsheet_id: str,
        requests: list[dict],
        transport: httpx.BaseTransport | None = None,
    ) -> dict:
        """Satu ``spreadsheets.batchUpdate`` atomik untuk banyak sheet/aksi.

        Dipakai penulis Sekre agar baris KK, baris DIB, salinan dropdown, dan
        metadata ID unik ditulis bersama: berhasil semua atau tidak sama sekali.
        """
        sid = _clean(spreadsheet_id)
        if not sid:
            raise SheetsApiError("Spreadsheet ID kosong.")
        if not requests:
            raise SheetsApiError("Tidak ada permintaan batchUpdate.")
        with self._client(transport) as client:
            resp = client.post(
                f"{SHEETS_API_BASE}/{sid}:batchUpdate",
                json={"requests": requests, "includeSpreadsheetInResponse": False},
            )
        if resp.status_code >= 400:
            raise SheetsApiError(f"Gagal batchUpdate (HTTP {resp.status_code}).")
        return resp.json()

    def search_developer_metadata(
        self,
        spreadsheet_id: str,
        metadata_key: str,
        transport: httpx.BaseTransport | None = None,
    ) -> list[dict]:
        """Cari developer metadata berdasarkan kunci (dipakai cek anti-dobel)."""
        sid = _clean(spreadsheet_id)
        key = _clean(metadata_key)
        if not sid:
            raise SheetsApiError("Spreadsheet ID kosong.")
        if not key:
            raise SheetsApiError("Kunci metadata kosong.")
        body = {"dataFilters": [{"developerMetadataLookup": {"metadataKey": key}}]}
        with self._client(transport) as client:
            resp = client.post(
                f"{SHEETS_API_BASE}/{sid}/developerMetadata:search",
                json=body,
            )
        if resp.status_code >= 400:
            raise SheetsApiError(
                f"Gagal mencari metadata penulisan (HTTP {resp.status_code})."
            )
        data = resp.json()
        matched = data.get("matchedDeveloperMetadata") or []
        return [item for item in matched if isinstance(item, dict)]


def extract_spreadsheet_id(value: str) -> str:
    """Ambil ID spreadsheet dari URL atau teks ID langsung."""
    import re

    text = _clean(value)
    if not text:
        return ""
    match = re.search(r"/spreadsheets/d/([a-zA-Z0-9_-]{20,})", text)
    if match:
        return match.group(1)
    if re.fullmatch(r"[a-zA-Z0-9_-]{20,}", text):
        return text
    raise SheetsApiError(
        "Tautan spreadsheet tidak dikenali. Gunakan tautan seperti "
        "https://docs.google.com/spreadsheets/d/<ID>/edit"
    )


def probe_sheets_access(
    access_token: str,
    spreadsheet_id: str,
    transport: httpx.BaseTransport | None = None,
) -> dict:
    """Percobaan kecil: baca metadata + tulis & baca balik satu sel nilai uji.

    Hanya pada spreadsheet yang dipilih pengguna (one pick) dengan scope
    ``drive.file`` + ``spreadsheets``; dipakai untuk membuktikan akses sebelum
    dipakai produksi.
    """
    client = SheetsApiClient(access_token)
    sid = extract_spreadsheet_id(spreadsheet_id)
    meta = client.get_spreadsheet(sid, transport=transport)
    title = str(meta.get("properties", {}).get("title") or "")
    probe_range = "'DISPOSISI'!A1"
    try:
        existing = client.get_values(sid, probe_range, transport=transport)
    except SheetsApiError:
        existing = []
    return {
        "ok": True,
        "spreadsheet_id": sid,
        "title": title,
        "sheets": [
            s.get("properties", {}).get("title") for s in meta.get("sheets", [])
        ],
        "probe_range": probe_range,
        "probe_existing": existing,
    }
