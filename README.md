# OCR Arsip

Aplikasi desktop lokal (PySide6) untuk membantu pengarsipan dokumen TVRI. Aplikasi mengekstrak teks PDF (text layer / RapidOCR untuk halaman scan), menjalankan ekstraksi AI, lalu menyiapkan hasil arsip per modul.

<p>
  <a href="https://github.com/rahmadwidiansyah/arsip/releases/latest" aria-label="Download OCR Arsip terbaru untuk Windows" title="Buka rilis OCR Arsip terbaru">
    <strong>⬇ Download untuk Windows</strong>
  </a>
  &nbsp;&nbsp;
  <a href="https://github.com/rahmadwidiansyah/arsip/releases/latest" aria-label="Download OCR Arsip terbaru untuk Linux" title="Buka rilis OCR Arsip terbaru">
    <strong>⬇ Download untuk Linux</strong>
  </a>
</p>

Kedua tombol membuka halaman rilis terbaru; pilih installer Windows `.exe`
atau paket Linux yang sesuai di bagian **Assets**.
Jika aplikasi lama tidak menampilkan pembaruan setelah perpindahan dari feed
Velopack, pasang versi terbaru secara manual sekali dari halaman tersebut.
Setelah itu, pemeriksaan dan pemasangan pembaruan memakai aset publik terbaru.

## Status fitur

- **Desktop (Fase 1–6)** — jalur utama yang dipakai operator. Google OAuth/Sheets API langsung dibangun dengan transport palsu dan **BELUM TERVERIFIKASI** dengan kredensial Google nyata; template Apps Script legacy tetap dipertahankan sebagai fallback.
- **Server (Fase 7–9)** — **eksperimental, belum siap dipakai** di produksi. Fase 7–9 berstatus **sebagian**: fondasi, antrean Sekre, service account, deploy, backup/restore, dan panduan sudah ada di repo, tetapi banyak bagian belum ada atau baru diuji dengan mock.

Yang **belum ada / belum terverifikasi** pada server (Fase 7–9):

- uji nyata **PostgreSQL** (semua test server memakai SQLite opt-in);
- uji nyata **Google service account / Google Sheets** (masih `httpx.MockTransport`);
- uji nyata **`pg_dump`/`pg_restore`** (runner palsu) dan restore di server;
- uji nyata **systemd, nginx, HTTPS/Certbot** di PC kantor (baru artefak + isi yang diperiksa);
- **OCR/AI worker server nyata** (pipeline desktop diimpor; worker diuji dengan pipeline dipalsukan, belum ada uji ekstraksi PDF nyata di server);
- **UI server lengkap**: halaman baru sebatas login, beranda, daftar/detail Sekre; belum ada HTMX/PDF.js interaktif, belum ada modul TU/Humas, dan endpoint `/uploads` generik baru memvalidasi PDF (belum menyimpan ke antrean);
- manajemen pengguna/divisi lewat UI (baru lewat CLI/perintah terbatas), notifikasi, dan fitur operasional lain di luar alur Sekre dasar.

## Menjalankan (desktop)

Prasyarat: Python 3.12.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-desktop.txt
python main.py
```

`main.py` adalah titik masuk tipis yang memanggil `desktop.app.main()`. Modul `desktop/app.py` yang menyiapkan `QApplication`, ikon, tema, menjalankan bootstrap (database, migrasi rahasia lama, pemulihan job yatim), membuat `MainWindow`, lalu memulai worker proses-terpisah secara otomatis.

Struktur paket:

- `desktop/` — orkestrasi startup: `app.py` (entry) dan `smoke.py` (smoke test CI).
- `ui/` — seluruh widget dan halaman PySide6 (`main_window.py`, `theme.py`, `pages/`, `widgets/`).
- `core/` — database, settings, secrets, dokumen, worker, dan `core/engine/` (OCR, LLM, pipeline, Sheets).
- `modules/` — logika per modul (TU, Sekre, Humas) dan `job_service.py`.
- `server/` — aplikasi web Fase 7–9 (eksperimental).

Mode smoke test untuk CI: `python main.py --smoke` (OCR, worker, dan jendela utama diuji lalu keluar tanpa cek pembaruan).

## Modul

- **Beranda** — ringkasan 3 modul dan 5 tugas terakhir.
- **TU** — workspace 5 tab: Dashboard, Tugas (input link Google Drive atau PDF lokal/batch), Review/Preview (PDF viewer + form), Baris Tersimpan, Pengaturan TU.
- **Sekre** — workspace 4 tab: Tugas (dialog `＋ Tugas baru` + antrean), Review (PDF viewer + form disposisi), Data (KK & DIB Sekre), Pengaturan Sekre. Penulisan Google Sheets langsung memakai satu `batchUpdate` atomik untuk KK+DIB dengan ID unik anti-dobel/retry, menolak nomor agenda duplikat, dan menyalin dropdown/format dari baris contoh (masih **BELUM TERVERIFIKASI** ke Google nyata).
- **Humas** — placeholder.
- **Pengaturan (global)** — tab Akun & Model, Routing AI, Notifikasi Telegram, Tampilan/OCR & Data (tema terang/gelap, status RapidOCR, backup/restore).

Wizard pengaturan awal muncul saat belum ada akun AI aktif.

## Data & konfigurasi

- `config/settings.json` — pengaturan non-rahasia (sumber utama; `.env` lama tidak menimpa).
- `config/master_reference.xlsx` — workbook master referensi (JRA/Indeks 2). Aplikasi memberi peringatan bila belum ada.
- `data/ocr_arsip.db` — database SQLite (data permanen + tabel job sementara).
- `cache/` — cache PDF sementara; `output/` — hasil ekspor.

Rahasia (API key, token Telegram, kunci akun AI) disimpan lewat `SecretStore` (keyring sistem bila tersedia, fallback vault terenkripsi Fernet di `data/`). Nilai rahasia tidak ditulis ke `config/settings.json`.

Pada build terpaket/frozen (atau `OCR_ARSIP_USE_PLATFORMDIRS=1`), data runtime dipindah ke folder data user (`platformdirs`), dan default `config/` + `skills/` disalin dari bundle saat pertama jalan.

## Backup / restore

- UI: **Pengaturan > Tampilan, OCR & Data** (buat arsip backup / pulihkan arsip `.zip`).
- CLI:

```bash
python -m core.backup backup --output /path/ocr-arsip-backup.zip
python -m core.backup restore /path/ocr-arsip-backup.zip
```

Arsip backup memuat data permanen (settings, master, skill, DB, vault rahasia). Simpan file backup di lokasi aman.

## Instalasi paket rilis

Unduh artefak versi terbaru dari halaman
[GitHub Releases](https://github.com/rahmadwidiansyah/arsip/releases/latest).
Installer Windows bernama `OCRArsip-<versi>-win-x64-Setup.exe`; Linux x64
menyediakan `OCRArsip-<versi>-linux-x64.AppImage` dan
`ocr-arsip_<versi>_amd64.deb`.

### Linux (.deb)

Tersedia paket Debian untuk arsitektur `amd64` (x86_64):

```bash
sudo apt install ./ocr-arsip_<versi>_amd64.deb
```

Pembaruan aplikasi `.deb` tidak memakai Velopack: aplikasi memeriksa GitHub Releases, mengunduh `.deb` sesuai arsitektur, memverifikasi checksum SHA-256 (`SHA256SUMS`), lalu memasangnya melalui `pkexec` dengan `apt-get install` agar dependensi ikut terpasang (fallback `dpkg -i` bila `apt-get` tidak tersedia).

Pembaruan Windows mengunduh dan menjalankan installer versi terbaru. AppImage
Linux mengganti berkas yang sedang digunakan secara atomik, lalu membuka versi
baru; keduanya hanya memakai installer/AppImage publik, bukan paket internal
Velopack.

### Catatan ARM64 (eksperimental)

Build **Windows ARM64** (`win-arm64`) dan **Linux ARM64** (`linux-arm64`, `.deb arm64`) bersifat eksperimental dan opsional; keduanya **belum diuji di perangkat asli** dan tidak disertakan dalam aset rilis publik. Rilis publik mendukung jalur x64 (`win-x64`, `linux-x64`, `.deb amd64`). Pada Windows ARM64, `pyclipper` dikompilasi dari source.

## Build paket

PyInstaller (jalankan di OS target):

```bash
# Linux
./packaging/build_linux.sh

# Windows (PowerShell)
./packaging/build_windows.ps1
```

Client ID + Client secret OAuth Google dapat ditanam saat build dari
variabel lingkungan `GOOGLE_CLIENT_ID` dan `GOOGLE_CLIENT_SECRET` (di CI dari
GitHub Secrets). Skrip build menulis `core/engine/_google_build_config.py`
yang diabaikan `.gitignore` dan tidak pernah mencetak nilai ke log. Bila
keduanya kosong, fitur Google Sheets API langsung nonaktif dan jalur Apps
Script tetap dipakai.

Ikon aplikasi bersumber dari `ui/assets/app-icon.png`; turunan
`packaging/ocr-arsip.ico` (exe Windows) dan `packaging/ocr-arsip.png` (paket
`.deb`) dibuat dari berkas yang sama.

Skrip Linux memakai `pip` dari interpreter (`.venv/bin/python` secara default) dan otomatis fallback ke `uv pip` bila pip tidak tersedia di venv. Output ada di `dist/OCRArsip/`.

Paket `.deb` (nfpm) dapat dibangun setelah PyInstaller di host Linux dengan arsitektur yang sama:

```bash
./packaging/build_deb.sh <versi> amd64 releases   # atau arm64
```

Arsip sistem dan alur kerja terdahulu tersedia di
[`docs/DOKUMENTASI-ALUR-DAN-SISTEM.md`](docs/DOKUMENTASI-ALUR-DAN-SISTEM.md).
