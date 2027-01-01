# Packaging & Backup (Fase 6)

## Packaging (desktop)

Target runtime: Python 3.12. Build harus dilakukan di OS target.

### Windows
```powershell
powershell -ExecutionPolicy Bypass -File packaging/build_windows.ps1
```
Output: `dist/OCRArsip/`

Set env opsional sebelum build agar fitur Google Sheets API langsung aktif:
`GOOGLE_CLIENT_ID` + `GOOGLE_CLIENT_SECRET` (di CI dari GitHub Secrets).
Skrip `packaging/embed_google_credentials.py` menulis
`core/engine/_google_build_config.py` (diabaikan `.gitignore`, tidak di-commit,
nilai tidak dicetak ke log). Tanpa keduanya, fitur Google nonaktif.

### Linux
```bash
./packaging/build_linux.sh
```
Output: `dist/OCRArsip/`

### Linux `.deb` (nfpm)

Setelah PyInstaller menghasilkan `dist/OCRArsip/`, bangun paket di host Linux dengan arsitektur yang sama:

```bash
./packaging/build_deb.sh <versi> amd64 releases   # x86_64
./packaging/build_deb.sh <versi> arm64 releases   # ARM64 (eksperimental)
```

- Paket memasang aplikasi ke `/opt/ocr-arsip`, symlink `/usr/bin/ocr-arsip`, desktop entry, ikon, dan penanda `/usr/share/ocr-arsip/install-method`.
- Hanya arsitektur `amd64` dan `arm64`; tidak ada build 32-bit.
- CI menguji `.deb` dengan memasang paket via `apt-get install` di runner arsitektur masing-masing lalu menjalankan `--smoke`.
- Pembaruan `.deb` tidak memakai Velopack: cek GitHub Releases, unduh sesuai arsitektur, verifikasi `SHA256SUMS` (SHA-256), lalu pasang via `pkexec` + `apt-get install` (dependensi ikut terpasang; fallback `dpkg -i` bila `apt-get` tidak tersedia).
- Rilis publik saat ini hanya memuat `.deb` `amd64`; build ARM64 tetap eksperimental dan tidak diunggah.

### Aset rilis dan pembaruan

Rilis publik memuat installer Windows x64, AppImage Linux x64, paket `.deb`
Linux x64, dan `SHA256SUMS`. Installer Velopack (`vpk`) dibangun di CI, tetapi
paket internalnya (`.nupkg`, `RELEASES`, dan manifest channel) sengaja tidak
diunggah. Pembaruan Windows mengunduh installer versi terbaru lalu menjalankannya
secara senyap; AppImage mengganti berkas yang sedang digunakan secara atomik
dan membuka versi baru. Karena feed Velopack lama bergantung pada aset internal
tersebut, aplikasi kini memeriksa GitHub Releases dan memakai installer/AppImage
publik sebagai jalur pembaruan. Instalasi dari versi lama yang masih memakai feed
Velopack perlu dipasang manual sekali dari halaman rilis terbaru; setelahnya
pembaruan beralih ke mekanisme aset publik.

### ARM64 eksperimental

- Target Windows ARM64 (`windows-11-arm`, channel `win-arm64`) dan Linux ARM64 (`ubuntu-22.04-arm`, channel `linux-arm64`) bersifat eksperimental/opsional dan **belum diuji di perangkat asli**.
- Kegagalan build ARM dicatat di ringkasan workflow; artefak ARM yang gagal tidak diunggah. Kegagalan x64 menggagalkan rilis.
- Di Windows ARM64, `pyclipper` dikompilasi dari source (`pip install --no-binary=pyclipper pyclipper`).

Catatan:
- Build Windows **belum diverifikasi di lingkungan Linux ini**; jalankan smoke test di Windows target.
- Smoke test `--smoke` memeriksa OCR, worker proses terpisah, lalu membuat dan menutup jendela utama.
- Folder runtime (`data/`, `cache/`, `output/`, `config/`) harus dapat ditulis oleh user.
- Kunci API di keyring OS tidak ikut dalam bundle; vault lokal (`data/secrets.vault` + `data/secret.key`) ikut jika dibackup.

## Backup / Restore

Backup menyimpan data permanen lokal (zip):
- `config/settings.json`
- `config/master_reference.xlsx` (jika ada)
- `skills/arsip_tvri_extractor.md`
- `data/ocr_arsip.db` (snapshot konsisten SQLite)
- `data/secrets.vault` dan `data/secret.key` (jika ada) — **sensitif**

Perintah:
```bash
.venv/bin/python -m core.backup backup --output /tmp/ocr-arsip-backup.zip
.venv/bin/python -m core.backup restore /tmp/ocr-arsip-backup.zip
```

Peringatan:
- File backup bersifat sensitif karena bisa berisi vault rahasia dan data arsip.
- Restore menimpa file target yang ada. Tutup aplikasi sebelum restore.
- Backup tidak termasuk cache PDF (`cache/`) dan output sementara kecuali ditambahkan manual.

## Audit akhir (ringkas)
- Jalankan test otomatis: `OCR_ARSIP_DISABLE_KEYRING=1 QT_QPA_PLATFORM=offscreen .venv/bin/python -m unittest discover -s tests -v`
- Smoke test manual desktop: buka app, cek Pengaturan, buat job TU, proses PDF, review, simpan, ekspor TSV/XLSX, backup/restore.
- Pastikan `config/master_reference.xlsx` kantor asli dipasang sebelum operasi produksi.
- Jangan commit rahasia, PDF sampel, Excel kantor, `referensi/`, atau backup.